"""Small shared contracts for verifiable reports. References in inputs are data, never file instructions."""

import hashlib
import json
import math
import re


def digest(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def stamp(path):
    return {"文件": path.name, "SHA256": digest(path)}


def text(path):
    return path.read_text(encoding="utf-8-sig")


def _object(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("JSON 重复字段 " + k)
        result[k] = v
    return result


def _bad_number(value):
    raise ValueError("非有限数字 " + value)


def load_json(path, kind=dict):
    try:
        data = json.loads(text(path), object_pairs_hook=_object, parse_constant=_bad_number)
    except RecursionError as exc:
        raise ValueError("JSON 嵌套过深") from exc
    if not isinstance(data, kind):
        raise ValueError(f"请核对 {path.name} 的 JSON 顶层结构")
    return data


def fields(obj, required=(), optional=()):
    if not isinstance(obj, dict):
        raise ValueError("记录应为 JSON 对象")
    missing = set(required) - obj.keys()
    extra = obj.keys() - set(required) - set(optional)
    if missing or extra:
        raise ValueError("请核对字段，缺少 " + str(sorted(missing)) + "，多出 " + str(sorted(extra)))


def string(value, name="内容"):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(name + "须为非空字符串")
    return value.strip()


def sequence(data, name="条目", empty=False):
    if not isinstance(data, list) or (not data and not empty):
        raise ValueError(name + "须为" + ("" if empty else "非空") + "数组")
    return data


def positive(value, name):
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ValueError(name + "须为正有限数")
    return value


def by_id(rows, allow_empty=False):
    result = {}
    for obj in sequence(rows, empty=allow_empty):
        if not isinstance(obj, dict):
            raise ValueError("每项须为对象")
        key = string(obj.get("编号"), "编号")
        if key in result or key != obj["编号"]:
            raise ValueError("编号重复或含首尾空格 " + key)
        result[key] = obj
    return result


def problem(code, pos, msg, level="待核"):
    return {"检查": code, "位置": pos, "级别": level, "说明": msg}


def report(kind, inputs, problems, scope, draft=None, **payload):
    return {
        "核查版": 6,
        "类型": kind,
        "输入": [stamp(p) for p in inputs if p is not None],
        **({"稿件SHA256": digest(draft)} if draft is not None else {}),
        "范围": scope,
        **payload,
        "待核项": problems,
        "待核数": len(problems),
    }


def excerpt(lines, row, quote):
    if type(row) is not int or not 1 <= row <= len(lines):
        return "行号超出范围"
    if not string(quote, "原句") or lines[row - 1].count(quote) != 1:
        return "原句在指定行缺失或不唯一"
    return None


def xml_document(raw):
    # XML is never rendered, expanded or fetched from embedded references.
    import xml.etree.ElementTree as ET

    if len(raw) > 32 * 1024 * 1024 or b"\0" in raw:
        raise ValueError("XML 过大或非 UTF-8 文本")
    doc = raw.decode("utf-8-sig")
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)", doc, re.I):
        raise ValueError("不解析 DTD 或 XML 实体声明")
    try:
        return ET.fromstring(doc)
    except ET.ParseError as exc:
        raise ValueError("无法解析 XML，" + str(exc)) from exc
