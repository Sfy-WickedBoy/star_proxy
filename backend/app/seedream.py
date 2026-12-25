"""Domestic Ark Seedream image options and per-output price tiers."""
import re
from collections import Counter

from .errors import ApiError

V55 = "doubao-seedream-5.5"
FLASH = "doubao-seedream-5.0-flash"
PRO = "doubao-seedream-5.0-pro"
MODELS = {V55, FLASH, PRO}
VERSION = "2026-12-25"
SOURCE = "https://docs.volcengine.com/docs/ark/model-pricing?lang=zh"
LAYER_FIELDS = {"layer_decomposition", "layer_decomposition_options"}
PRICES = {
    V55: {"input": "0.05", "output:le2610000": "0.13", "output:mid4630000": "0.23",
          "output:gt4630000": "0.52"},
    FLASH: {"": "0.12"},
    PRO: {"input:after_first": "0.02", "output:le2610000": "0.30", "output:gt2610000": "0.60",
          "output:layer_le2610000": "0.15", "output:layer_gt2610000": "0.30"},
}


def max_outputs(payload):
    if not payload.get("layer_decomposition"):
        return 1
    if payload.get("model") != V55:
        return 17
    options = payload.get("layer_decomposition_options", {})
    count = options.get("max_images", 30) if isinstance(options, dict) else None
    return count if type(count) is int and 2 <= count <= 100 else 100


def validate(alias, payload, image):
    def require(ok):
        if not ok:
            raise ApiError("图片参数与当前型号或拆分模式不兼容", 422, "image_parameter_unsupported")

    layers = payload.get("layer_decomposition", False)
    require(type(layers) is bool)
    refs = len(image) if isinstance(image, list) else int(image is not None)
    if layers:
        require(refs == 1 and payload.get("n", 1) == 1 and "background" not in payload)
        require(payload.get("size", "auto") in ("auto", "1K", "1.5K", "2K"))
        require(payload.get("output_format", "png") == "png")
        require(not {"optimize_prompt_options", "tools"}.intersection(payload))
    if "layer_decomposition_options" in payload:
        options = payload["layer_decomposition_options"]
        require(layers and alias == V55 and isinstance(options, dict)
                and not set(options) - {"text_recognition", "max_images"})
        count = options.get("max_images", 30)
        require(type(count) is int and 2 <= count <= 100)
        require(type(options.get("text_recognition", False)) is bool)
    background = payload.get("background", "auto" if alias == V55 else "opaque")
    require(alias == V55 or background != "auto")
    require(background in ("auto", "opaque", "transparent"))
    if background == "transparent":
        require(payload.get("output_format", "png") == "png" and (alias == V55 or refs == 1))


def buckets(alias, layers, outputs, count):
    """Use actual output dimensions, including the base and each distinct layer."""
    if not isinstance(outputs, list) or not count or len(outputs) != count:
        return None
    result = Counter()
    for item in outputs:
        if not isinstance(item, dict) or item.get("error"):
            return None
        size = re.fullmatch(r"(\d{1,5})x(\d{1,5})", str(item.get("size", "")))
        pixels = int(size[1]) * int(size[2]) if size else 0
        if not pixels:
            return None
        if alias == V55:
            tier = "le2610000" if pixels <= 2610000 else "mid4630000" if pixels <= 4630000 else "gt4630000"
        else:
            tier = "le2610000" if pixels <= 2610000 else "gt2610000"
            if layers:
                tier = "layer_" + tier
        result["output:" + tier] += 1
    return result


def _box(box):
    return {
        k: v for k, v in box.items() if k in ("absolute", "normalized")
        and isinstance(v, list) and len(v) == 4 and all(type(n) is int for n in v)
    }


def _ocr_line(line):
    output = {}
    for field in ("bounding_box", "unrotated_bounding_box"):
        if isinstance(line.get(field), dict):
            output[field] = _box(line[field])
    if type(line.get("rotation_angle")) in (int, float):
        output["rotation_angle"] = line["rotation_angle"]
    runs = []
    if isinstance(line.get("runs"), list):
        for run in line["runs"]:
            if not isinstance(run, dict) or not isinstance(run.get("text"), str):
                continue
            style = run.get("style")
            allowed = {"bold", "italic", "underline", "strikethrough", "shadow", "translucent",
                       "similar_font_family", "font_size", "letter_spacing", "foreground_color"}
            item = {"text": run["text"]}
            if isinstance(style, dict):
                item["style"] = {k: v for k, v in style.items()
                                 if k in allowed and type(v) in (str, int, float, bool)}
            runs.append(item)
    output["runs"] = runs
    return output


def layer_fields(row):
    z = row.get("z_index")
    if type(z) is not int or not 0 <= z < 100:
        return {}
    result = {"z_index": z}
    for key in ("name", "description", "size"):
        if isinstance(row.get(key), str):
            result[key] = row[key]
    box = row.get("bounding_box")
    if isinstance(box, dict):
        result["bounding_box"] = _box(box)
    ocr = row.get("text_recognition")
    if isinstance(ocr, dict) and isinstance(ocr.get("text"), str):
        result["text_recognition"] = {"text": ocr["text"]}
        if isinstance(ocr.get("lines"), list):
            result["text_recognition"]["lines"] = [_ocr_line(line) for line in ocr["lines"] if isinstance(line, dict)]
    return result
