import { useState } from "react";
import { ArrowDownRegular, ArrowUpRegular } from "@mingcute/react/core-regular";
import { ArrowDownUp, ChevronRight } from "./icons";
import { CopyButton } from "./copy-button";
import { cellText, type Bill, type BillItem, type Column, type Sort, type TableSettings } from "./bill-options";
import { BillDialog } from "./bill-settings";

const copyable = new Set(["keyId", "id", "requestId", "taskId", "statementNumber"]);
const widths: Record<string, number> = {
  occurred: 174, settledAt: 184, usageSettledAt: 184, state: 108, status: 100, kind: 108, month: 116, day: 140, currency: 90,
  usage: 194, breakdown: 320, amountYuan: 136, originalYuan: 144, projectName: 122, keyName: 108, requestId: 182,
  records: 106, model: 172, modelName: 188, unitPrice: 156, pricingMetric: 194, unit: 118,
};

function shortUsage(row: BillItem) {
  const tokens = [row.input_tokens != null && row.input_tokens + " 入", row.output_tokens != null && row.output_tokens + " 出"]
    .filter(Boolean).join(" / ");
  return [
    tokens ? "Token " + tokens : row.total_tokens != null && row.total_tokens + " Token",
    row.generated_images != null && row.generated_images + " 张图",
    row.video_seconds != null && "视频 " + row.video_seconds + " 秒",
    row.audio_seconds != null && "音频 " + row.audio_seconds + " 秒",
    row.input_characters != null && row.input_characters + " 字符",
  ].filter(Boolean).join(" · ");
}

function Value({ row, id }: { row: BillItem; id: string }) {
  const text = cellText(row, id);
  if (text === "—") return <span className="billAbsent">—</span>;
  if (id === "usage") return <span title={text}>{shortUsage(row) || text}</span>;
  if (id === "occurred") return <span className="billDate" title={text}>
    <span>{text.slice(0, 5)}</span>{text.slice(5, 10)} <span>{text.slice(11)}</span>
  </span>;
  if (id === "status") return <span className="billStatus" data-status={row.status}>{text}</span>;
  if (copyable.has(id)) return <span className="billIdentifier">
    <span title={text}>{text.length > 14 ? <>
      <span className="billIdShort">{text.slice(0, 6)}…{text.slice(-6)}</span>
      <span className="billIdFull">{text}</span>
    </> : text}</span><CopyButton iconOnly label={"复制 " + text} value={text} />
  </span>;
  if (id === "amountYuan" || id === "componentAmount") return <b className="billCost" data-negative={text.startsWith("-")}>{text}</b>;
  return <span title={text}>{text}</span>;
}

function RowDetails({ item, columns, close }: { item: BillItem; columns: Column[]; close: () => void }) {
  const sections = [...new Set(["计费信息", ...columns.map(c => c.group)])];
  return <BillDialog title="账单明细" variant="billRowDetails" close={close}>
    <div className="billFormBody">
      <div className="billDetailHead"><div>金额（元）<strong><Value row={item} id="amountYuan" /></strong></div>
        {item.status && <Value row={item} id="status" />}</div>
      {sections.map(group => {
        if (group === "计费信息" && item.lines?.length) {
          return <section key={group} className="billFieldGroup"><h3>计费项明细</h3>
            <div className="billLineTable"><table><thead><tr>
              <th>计费项</th><th>规格</th><th>计费数量</th><th>单价（元）</th>
              {item.originalYuan != null && <th>原价（元）</th>}<th>金额（元）</th>
            </tr></thead><tbody>{item.lines.map((line, i) => <tr key={i}>
              <td>{line.pricingMetric}</td><td>{line.dimension || "—"}</td><td>{line.quantity} {line.unit}</td>
              <td>{line.unitPrice == null ? "—" : line.unitPrice + " / " + line.unitSize + " " + (line.unit || "")}</td>
              {item.originalYuan != null && <td>{line.originalYuan ?? "—"}</td>}
              <td>{line.componentAmount ?? "—"}</td>
            </tr>)}</tbody></table></div>
            {item.discountRate != null && item.discountYuan != null && <p className="billHint">折扣率 {String(item.discountRate)}，优惠金额 {String(item.discountYuan)} 元</p>}
          </section>;
        }
        const list = columns.filter(c => c.group === group && !["status", "amountYuan", "usage"].includes(c.id) &&
          cellText(item, c.id) !== "—");
        return list.length > 0 && <section key={group} className="billFieldGroup">
          <h3>{group}</h3><dl>{list.map(c => <div key={c.id}><dt>{c.label}</dt><dd><Value row={item} id={c.id} /></dd></div>)}</dl>
        </section>;
      })}
    </div>
    <footer><button type="button" className="button" onClick={close}>关闭</button></footer>
  </BillDialog>;
}

export function BillTable({ data, settings, columns, sort, onSort }: {
  data: Bill; settings: TableSettings; columns: Column[]; sort: Sort; onSort: (sort: Sort) => void;
}) {
  const [detail, setDetail] = useState<BillItem>();
  const sizes = columns.map((c, i) => (widths[c.id] ?? (copyable.has(c.id) ? 206 : c.numeric ? 152 : 144)) +
    (i === 0 ? 26 : 0));
  return <>
    <div className="billScroll" data-header={settings.header} data-first={settings.first}
      data-last={settings.last} data-wrap={settings.wrap} tabIndex={0} role="region" aria-label="账单表格">
      <table aria-label="逐笔账单" style={{ minWidth: sizes.reduce((a, b) => a + b, 0) }}>
        <colgroup>{columns.map((column, i) => <col key={column.id} style={{ width: sizes[i] }} />)}</colgroup>
        <thead><tr>{columns.map(column => {
          const active = column.id === sort.sortBy;
          const Icon = !active ? ArrowDownUp : sort.order === "desc" ? ArrowDownRegular : ArrowUpRegular;
          return <th key={column.id} scope="col" data-number={column.numeric} data-field={column.id}
            aria-sort={!active ? undefined : sort.order === "desc" ? "descending" : "ascending"}>
            {column.sortable ? <button type="button" aria-label={"按" + column.label + "排序"}
              onClick={() => onSort({ sortBy: column.id, order: active && sort.order === "desc" ? "asc" : "desc" })}>
              {column.label}<Icon size={14} /></button> : column.label}
          </th>;
        })}</tr></thead>
        <tbody>{data.items.map((row, i) => <tr key={String(row.id ?? i)} onClick={event => {
          if (!(event.target as HTMLElement).closest("button") && !window.getSelection()?.toString()) setDetail(row);
        }}>
          {columns.map((c, index) => <td key={c.id} data-number={c.numeric} data-field={c.id}>
            <div className="billCell">{index === 0 && <button type="button" className="billInspect"
              onClick={() => setDetail(row)} aria-label={"查看第 " + (i + 1) + " 行明细"} title="查看明细">
              <ChevronRight size={16} /></button>}
              <Value row={row} id={c.id} />
            </div>
          </td>)}
        </tr>)}</tbody>
      </table>
    </div>
    {detail && <RowDetails item={detail} columns={data.columns} close={() => setDetail(undefined)} />}
  </>;
}
