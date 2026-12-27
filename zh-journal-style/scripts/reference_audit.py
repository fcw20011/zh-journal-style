"""Check bibliographic fields against named records, separately from citation support."""

from collections import Counter
import html
import json
import re
import time
import unicodedata
from urllib.parse import quote
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError

from audit_common import load_json, problem, report, sequence, string, text

DOI = re.compile(r"10\.\d{4,9}/[-._;()/:a-zA-Z0-9+]+", re.I)
LABELS = ("题名", "作者", "年份", "刊名", "卷", "期", "页码", "DOI")
SERVICES = {
    "crossref": "https://api.crossref.org/works/",
    "openalex": "https://api.openalex.org/works/https://doi.org/",
}


def _doi(value):
    return re.sub(
        r"^(?:https?://(?:dx\.)?doi\.org/|doi\s*:\s*)", "", str(value or "").strip(), flags=re.I
    ).lower()


def _parts(body, sep=","):
    """Split at top level only, preserving braced title text and protected commas."""
    start = level = 0
    quoted = escaped = False
    for i, c in enumerate(body):
        if escaped:
            escaped = False
        elif c == "\\":
            escaped = True
        elif c == "{":
            level += 1
        elif c == "}":
            level -= 1
        elif c == '"' and level == 0:
            quoted = not quoted
        elif c == sep and not quoted and level == 0:
            yield body[start:i].strip()
            start = i + 1
    if level or quoted:
        raise ValueError("BibTeX 括号或引号不闭合")
    if body[start:].strip():
        yield body[start:].strip()


def _records(raw):
    # Do not expand @string, concatenate macros, or execute any TeX.
    pattern = re.compile(r"(?m)^[ \t]*@(\w+)\s*([{(])")
    start = 0
    while m := pattern.search(raw, start):
        braces = 1 if m[2] == "{" else 0
        escaped = quoted = False
        for i in range(m.end(), len(raw)):
            c = raw[i]
            if escaped:
                escaped = False
                continue
            if c == "\\":
                escaped = True
                continue
            if c == '"' and braces == (1 if m[2] == "{" else 0):
                quoted = not quoted
            if c == "{":
                braces += 1
            if c == "}":
                braces -= 1
            if braces == 0 and not quoted and (c == "}" if m[2] == "{" else c == ")"):
                break
        else:
            raise ValueError("BibTeX 条目未结束，起始行 " + str(raw.count("\n", 0, m.start()) + 1))
        start = i + 1
        if m[1].lower() in ("string", "preamble", "comment"):
            continue
        values = list(_parts(raw[m.end() : i]))
        if not values or not values[0]:
            raise ValueError("BibTeX 缺少引用键")
        key = values[0]
        row = {}
        problems = []
        for part in values[1:]:
            if not part:
                continue
            field, eq, value = part.partition("=")
            field = field.strip().lower()
            value = value.strip()
            if not eq or not field or not value or field in row:
                problems.append("字段缺失或重复 " + field[:40])
                continue
            blocks = list(_parts(value, "#"))
            if len(blocks) != 1:
                problems.append("没有展开拼接字段 " + field)
                continue
            if value[0] in ('"', "{"):
                value = value[1:-1]
            elif not value.isdigit():
                problems.append("没有展开宏 " + field)
                continue
            row[field] = " ".join(value.split())
        yield key, row, problems


def _one(v):
    if isinstance(v, list):
        v = v[0] if v else ""
    if v is not None and (isinstance(v, bool) or not isinstance(v, (str, int, float))):
        raise ValueError("书目标量格式错误")
    return str(v or "").strip()


def _year(obj):
    for k in ("issued", "published-print", "published", "published-online"):
        dat = obj.get(k)
        if isinstance(dat, dict) and dat.get("date-parts"):
            parts = dat["date-parts"]
            if not isinstance(parts, list) or not isinstance(parts[0], list):
                raise ValueError("书目年份 date-parts 格式错误")
            if parts[0]:
                return _one(parts[0][0])
    return _one(obj.get("year") or obj.get("publication_year"))


def _authors(author):
    if isinstance(author, str):
        return [s.strip() for s in re.split(r"\s+and\s+", author, flags=re.I) if s.strip()]
    names = []
    for a in sequence(author or [], "作者", True):
        if isinstance(a, dict):
            if "author" in a:
                a = a.get("author") or {}
            if not isinstance(a, dict):
                raise ValueError("作者字段格式有误")
            name = (
                a.get("literal")
                or a.get("display_name")
                or a.get("name")
                or " ".join(str(a.get(k) or "") for k in ("given", "family")).strip()
            )
        else:
            name = a
        if name:
            names.append(string(name))
    return names


def _normalize(obj):
    if not isinstance(obj, dict):
        raise ValueError("每条书目来源须为对象")
    loc = obj.get("primary_location") or {}
    venue = loc.get("source") or {} if isinstance(loc, dict) else {}
    info = obj.get("biblio") or {}
    if not isinstance(info, dict) or not isinstance(venue, dict):
        raise ValueError("来源期刊信息有误")
    pages = "-".join(str(info[k]) for k in ("first_page", "last_page") if info.get(k))
    return {
        "题名": _one(obj.get("题名") or obj.get("title") or obj.get("display_name")),
        "作者": _authors(obj.get("作者") or obj.get("author") or obj.get("authorships")),
        "年份": _one(obj.get("年份")) or _year(obj),
        "刊名": _one(
            obj.get("刊名")
            or obj.get("journal")
            or obj.get("booktitle")
            or obj.get("container-title")
            or venue.get("display_name")
        ),
        "卷": _one(obj.get("卷") or obj.get("volume") or info.get("volume")),
        "期": _one(obj.get("期") or obj.get("issue") or obj.get("number") or info.get("issue")),
        "页码": _one(obj.get("页码") or obj.get("page") or obj.get("pages") or pages),
        "DOI": _doi(obj.get("doi") or obj.get("DOI")),
    }


def _source(data, label=None):
    if isinstance(data, dict) and "记录" in data:
        label = string(data.get("来源"), "来源")
        data = sequence(data["记录"], "记录")
    if isinstance(data, dict) and "message" in data:
        data = data["message"]
        label = "crossref"
        if isinstance(data, dict) and "items" in data:
            data = data["items"]
    if isinstance(data, dict) and "results" in data:
        data = data["results"]
        label = "openalex"
    for item in sequence(data if isinstance(data, list) else [data], "书目信息"):
        norm = _normalize(item)
        issuer = label or (
            "openalex"
            if "authorships" in item
            else "crossref"
            if item.get("source") == "Crossref"
            else "本地元数据"
        )
        yield (
            issuer.strip().casefold(),
            str(item.get("键", item.get("id", ""))),
            norm,
            item.get("is_retracted") is True,
        )


def _clean(s):
    raw = unicodedata.normalize("NFKC", html.unescape(str(s))).casefold()
    raw = re.sub(r"<[^>]+>|[{}]", "", raw)
    return re.sub(r"\s+", "", raw).replace("--", "-").replace("–", "-").replace("—", "-")


def _compare(name, value):
    if name == "作者":
        result = []
        for raw in value:
            parts = raw.split(",")
            if len(parts) == 2:
                raw = parts[1] + " " + parts[0]
            result.append(_clean(raw).replace(".", ""))
        return result
    return _clean(value) if name != "DOI" else value


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(service, doi):
    """Only the DOI is sent, never fields, local path, credentials or manuscript."""
    if (
        service not in SERVICES
        or not DOI.fullmatch(doi)
        or any(p in ("", ".", "..") for p in doi.split("/"))
    ):
        raise ValueError("不支持的服务或 DOI 格式")
    url = SERVICES[service] + quote(doi, safe="/")
    req = Request(url, headers={"Accept": "application/json", "User-Agent": "zh-journal-style/6.0"})
    with build_opener(_NoRedirect()).open(req, timeout=12) as response:
        payload = response.read(4 * 1024 * 1024 + 1)
    if len(payload) > 4 * 1024 * 1024:
        raise ValueError("书目返回过大")
    items = list(_source(json.loads(payload.decode("utf-8-sig")), service))
    if len(items) != 1 or items[0][0] != service or items[0][2]["DOI"] != doi:
        raise ValueError("返回的 DOI 或来源不符")
    return items[0]


def _pull(entries, online, pool, issues):
    if not online:
        return
    for service in dict.fromkeys(online):
        dois = dict.fromkeys(rec["DOI"] for _, rec in entries if DOI.fullmatch(rec["DOI"]))
        for i, doi in enumerate(dois):
            if i:
                time.sleep(1)
            try:
                pool.append(fetch(service, doi))
            except HTTPError as err:
                issues.append(problem("来源不可用", doi, f"{service} HTTP {err.code}，未取得记录。"))
                if err.code in (401, 403, 429):
                    issues.append(
                        problem("暂停查询", service, "该来源其余请求已停止，待检查访问条件。")
                    )
                    break
            except (OSError, ValueError, TypeError, IndexError, RecursionError) as err:
                issues.append(
                    problem(
                        "来源不可用", doi, service + " " + type(err).__name__ + "，未取得可用记录。"
                    )
                )


def _matches(key, item, pool):
    for source, uid, target, ret in pool:
        if (
            uid
            and uid == key
            or item["DOI"]
            and target["DOI"] == item["DOI"]
            or item["题名"]
            and _clean(item["题名"]) == _clean(target["题名"])
        ):
            yield source, target, ret


def _check(key, item, pool, issues):
    records = list(_matches(key, item, pool))
    sources = sorted({s for s, _, _ in records})
    if not sources:
        issues.append(
            problem("没有匹配来源", key, "按键、DOI 或规范化题名未取得书目。缺少来源不能判假。")
        )
    elif len(sources) == 1:
        issues.append(problem("单来源", key, "仅有一个具名来源，不计为多源核实。"))
    if any(flag for _, _, flag in records):
        issues.append(problem("撤回线索", key, "来源含撤回标记，请回查出版方公告。"))
    seen = {}
    for s, target, _ in records:
        if s in seen and target != seen[s]:
            issues.append(problem("同源歧义", key, s + " 给出多条不同记录，需确认版本。"))
        seen[s] = target
    detail = {}
    for name in LABELS:
        raw = [(s, t[name]) for s, t, _ in records if t[name]]
        values = [_compare(name, x) for _, x in raw]
        if not item[name]:
            result = "稿件未列"
            if name in ("题名", "作者", "年份"):
                issues.append(problem("缺少基本字段", key, name))
        elif not raw:
            result = "来源未列"
            if sources:
                issues.append(problem("来源缺字段", key, name))
        elif any(v != _compare(name, item[name]) for v in values):
            result = "有差异"
            issues.append(problem("字段差异", key, name + " 与来源有差异，核对版本和著录形式。"))
        else:
            result = "多源相符" if len({s for s, x in raw}) >= 2 else "单源相符"
        if len({str(v) for v in values}) > 1:
            issues.append(problem("来源间差异", key, name + " 在返回记录中不一致。"))
        detail[name] = {
            "原值": item[name],
            "来源": [{"名称": s, "值": v} for s, v in raw],
            "状态": result,
        }
    return {
        "键": key,
        "来源": sources,
        "逐字段": detail,
        "引文支持": "未核，请阅读被引原文的相应位置。",
    }


def verify(bib, sources=(), draft=None, online=(), keys=()):
    issues, entries, pool = [], [], []
    rows = list(_records(text(bib)))
    counts = Counter(k for k, _, _ in rows)
    if not rows:
        raise ValueError("未读到常规 BibTeX 条目")
    if set(keys) - counts.keys():
        raise ValueError("指定文献键不存在 " + str(sorted(set(keys) - counts.keys())))
    for k, row, notes in rows:
        if keys and k not in keys:
            continue
        if counts[k] > 1:
            issues.append(problem("重复键", k, "BibTeX 同键多条，不自动合并。"))
        for note in notes:
            issues.append(problem("未展开", k, note))
        norm = _normalize(row)
        if online and not norm["DOI"]:
            issues.append(problem("未联网", k, "没有 DOI，未发送题名或全文。"))
        if norm["DOI"] and not DOI.fullmatch(norm["DOI"]):
            issues.append(problem("DOI 格式", k, "请人工核实 DOI 及转义，未按该值联网。"))
        entries.append((k, norm))
    for p in sources:
        pool.extend(_source(load_json(p, (dict, list))))
    _pull(entries, online, pool, issues)
    result = [_check(k, n, pool, issues) for k, n in entries]
    quoted = []
    if draft:
        from evidence import evidence

        for ref in evidence(draft)["文献"]:
            key = ref["键"]
            if keys and key not in keys:
                continue
            quoted.append({"键": key, "行": ref["引用行"], "匹配数": counts.get(key, 0)})
            if not counts.get(key):
                issues.append(problem("缺少条目", key, "未找到该文内键。数字型引用需另核编号映射。"))
    return report(
        "书目",
        [bib, *sources, draft],
        issues,
        "常规 BibTeX 与指定记录逐字段对照。不同名称的来源可能共享底层数据，"
        "相符不证明真实性、未撤稿、原文支持引述或体例合规。未自动改稿。",
        draft,
        记录=result,
        文内引用=quoted,
        在线来源=list(dict.fromkeys(online)),
    )
