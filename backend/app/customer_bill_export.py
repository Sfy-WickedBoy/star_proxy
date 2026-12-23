"""Customer-facing reconciliation files, generated within the authorized read snapshot."""
import csv
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal
from io import TextIOWrapper
from shutil import copyfileobj
from tempfile import SpooledTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from .billing import SHANGHAI, _csv_field, micros_to_yuan

# Currency values have already been formatted from integer micros by the bill reader.
MONEY = {"amountYuan", "originalYuan", "discountYuan", "reservedYuan", "componentAmount", "unitPrice"}
KEYS = ("month", "projectName", "state", "statementNumber", "keyName", "keyId", "model", "kind")
LINE_FIELDS = (*KEYS, "id", "occurred", "requestId", "taskId", "status", "pricingMetric", "dimension",
               "quantity", "unit", "unitSize", "unitPrice", "originalYuan", "discountRate", "discountYuan",
               "componentAmount", "currency")


FILTER_NAMES = {
    "startDate": "开始日期", "endDate": "结束日期", "keyId": "Key ID", "model": "模型",
    "modality": "模型类型", "status": "计费状态", "state": "账单状态", "kind": "费用类型",
    "metric": "计费项", "dimension": "计费规格", "reference": "查询编号", "referenceType": "编号类型",
    "hasTask": "有任务 ID", "discounted": "享受折扣", "amountType": "金额类型",
    "minAmount": "最低金额（元）", "maxAmount": "最高金额（元）",
    "measure": "用量指标", "minUsage": "最低用量", "maxUsage": "最高用量",
}


def _value(value, name=""):
    if name == "breakdown":
        value = " | ".join(value or [])
    if name in MONEY and name != "unitPrice":
        return value
    return _csv_field(value) if isinstance(value, str) else value


@contextmanager
def _csv(target):
    # Excel on Windows detects UTF-8 from the BOM. The underlying binary stream
    # remains open until it is either archived or consumed by the HTTP response.
    stream = TextIOWrapper(target, encoding="utf-8-sig", newline="")
    try:
        yield csv.writer(stream)
    finally:
        stream.detach()


def _write(writer, fields, item, statuses):
    writer.writerow([_value(statuses[item[key]] if key == "status" else item.get(key), key) for key in fields])


def _add(totals, key, item):
    result = totals[key]
    result["records"] += 1
    result["pending"] += item["status"] == "pending"
    for field in ("originalYuan", "discountYuan", "amountYuan"):
        value = item[field]
        if value is not None:
            result[field] = result.get(field, 0) + int(Decimal(value) * 1_000_000)


def _bundle(output, items, filters, fields, labels, statuses):
    enterprise = bool(filters.projectName)
    keys = [field for field in KEYS if field in fields]
    amounts = [field for field in ("originalYuan", "discountYuan", "amountYuan") if field in fields]
    lines = [field for field in LINE_FIELDS if field in fields]
    totals = defaultdict(lambda: {"records": 0, "pending": 0})
    # One pass over the matching calls. Even a large export spills to disk
    # instead of buffering all calls or holding the database open for the client.
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive, SpooledTemporaryFile(max_size=2**20) as parts:
        with archive.open("逐笔账单.csv", "w", force_zip64=True) as file, _csv(file) as detail, _csv(parts) as split:
            detail.writerow([labels[k] for k in fields])
            split.writerow([labels[k] for k in lines])
            for item in items:
                _write(detail, fields, item, statuses)
                _add(totals, tuple(item.get(k) for k in keys), item)
                if item["lines"]:
                    for line in item["lines"]:
                        _write(split, lines, {**item, **line}, statuses)
                else:
                    # No inferred unit prices. Include manual adjustments and
                    # unsplit historical charges once, without duplicating the total.
                    _write(split, lines, {**item, "pricingMetric": "人工调整" if item["status"] == "adjustment"
                                          else "未拆分", "componentAmount": item["amountYuan"]}, statuses)
        parts.seek(0)
        with archive.open("计费项明细.csv", "w", force_zip64=True) as file:
            copyfileobj(parts, file)
        with archive.open("分账汇总.csv", "w") as file, _csv(file) as summary:
            summary.writerow([labels[k] for k in [*keys, "records", "pending", *amounts, "currency"]])
            for key, values in totals.items():
                summary.writerow([*(_value(v) for v in key), values["records"], values["pending"],
                                  *(micros_to_yuan(values[f]) if f in values else None for f in amounts), "CNY"])
        excluded = {"format", "month", "page", "pageSize", "projectName", "order", "sortBy", "groupBy", "column"}
        conditions = filters.model_dump(exclude=excluded, exclude_defaults=True)
        scope = "按条件筛选" if conditions else "整期"
        records = sum(v["records"] for v in totals.values())
        pending = sum(v["pending"] for v in totals.values())
        amounts = [v["amountYuan"] for v in totals.values() if "amountYuan" in v]
        amount = micros_to_yuan(sum(amounts)) + " 元" if amounts else "暂无"
        info = [f"{filters.month} · {scope} · {'企业项目' if enterprise else '个人钱包'}",
                f"导出时间 {datetime.now(SHANGHAI):%Y-%m-%d %H:%M:%S}（北京时间），人民币元，保留六位小数。",
                f"本次导出共 {records} 笔，其中 {pending} 笔待核对，已知金额合计 {amount}。",
                "逐笔账单每次调用或调整一行。分账汇总按项目、Key、模型及费用类型合计。",
                "预估账单可能变化，以确认账单为准。金额保留六位小数，折扣率为折后计价比例。",
                "逐笔账单中的多个计费项以竖线分隔。单价按计价单位数量报价，按计费项四舍五入至微元。",
                "计费项明细以明细 ID 关联逐笔账单。计费项金额合计对应逐笔金额，请勿跨文件重复加总。",
                "未拆分表示没有可验证的分项金额。空白为未知或不适用，明确零元显示为 0.000000。",
                "待核对不计入已知金额合计。跨月补记按原调用时间列示，只计入归属账期一次。",
                "计费项和规格条件筛选整笔调用，保留命中调用下的所有计费项。"]
        if filters.projectName:
            info.append("项目范围 " + "、".join(filters.projectName))
        if conditions:
            info.append("本包仅含以下筛选条件命中的记录。")
            for field, value in conditions.items():
                rendered = ", ".join(value) if isinstance(value, list) else str(value)
                info.append(f"{FILTER_NAMES[field]}（{field}） = {rendered.replace(chr(13), ' ').replace(chr(10), ' ')}")
        archive.writestr("对账说明.txt", "\r\n".join(info).encode("utf-8-sig"))


def export_bill(items, filters, fields, labels, statuses):
    output = SpooledTemporaryFile(max_size=2**20)
    try:
        if filters.format == "zip":
            _bundle(output, items, filters, fields, labels, statuses)
            mime = "application/zip"
        else:
            with _csv(output) as writer:
                writer.writerow([labels[k] for k in fields])
                for item in items:
                    _write(writer, fields, item, statuses)
            mime = "text/csv"
        output.seek(0)
        filename = f"bill-{filters.month}.{filters.format}"
        return StreamingResponse(iter(lambda: output.read(65536), b""), media_type=mime,
                                 headers={"Content-Disposition": f'attachment; filename="{filename}"'},
                                 background=BackgroundTask(output.close))
    except BaseException:
        output.close()
        raise
