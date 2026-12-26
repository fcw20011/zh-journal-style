"""Personal defaults and deliberately accepted edits. Never ingest manuscripts or journal examples."""

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from datetime import datetime, timezone

DEFAULTS = Path(__file__).resolve().parents[1] / "references" / "preferences.json"
SCOPES = (
    "通用",
    "标题",
    "摘要",
    "引言",
    "相关工作",
    "问题定义",
    "方法",
    "实验",
    "讨论",
    "结论",
    "附录",
    "图",
    "表",
    "审稿",
    "理论分析",
)


def _path(root):
    return root / "个人设置" / "写作偏好.sqlite"


def _validate(item):
    if not isinstance(item, dict):
        raise ValueError("单条偏好应为 JSON 对象")
    scope, content = item.get("范围"), item.get("内容")
    if scope not in SCOPES or not isinstance(content, str) or not content.strip():
        raise ValueError("偏好需要范围和简明的内容。范围可选 " + "、".join(SCOPES))
    return scope, content.strip()


# Read legacy rows without migrating them during a query. Add metadata in a
# separate table only after an explicit confirmation, keeping v3 readers viable.
def _rule(item):
    scope, body = _validate(item)
    if set(item) - {"范围", "内容", "主题", "条件词", "例外词", "稿件", "替代默认"}:
        raise ValueError("只接收简短规则及其适用条件，不保存原稿或对话")
    if len(body) > 220 or "\n" in body or "\r" in body:
        raise ValueError("请确认一条不超过 220 字的简短写法")
    meta = {}
    for k in ("主题", "稿件", "替代默认"):
        if k not in item:
            continue
        if not isinstance(item[k], str) or not item[k].strip() or len(item[k]) > 60:
            raise ValueError("主题、稿件代号和默认编号须简明")
        meta[k] = item[k].strip()
    for k in ("条件词", "例外词"):
        if k not in item:
            continue
        seq = item[k]
        if (
            not isinstance(seq, list)
            or not 1 <= len(seq) <= 12
            or not all(isinstance(v, str) and 0 < len(v.strip()) <= 24 for v in seq)
        ):
            raise ValueError("条件词和例外词分别接受 1 至 12 个短语")
        meta[k] = sorted({v.strip().casefold() for v in seq})
    if "替代默认" in meta:
        defaults = json.loads(DEFAULTS.read_text("utf-8"))
        if not any(x["编号"] == meta["替代默认"] and x["范围"] == scope for x in defaults):
            raise ValueError("只能替代同一范围的默认写法")
    return scope, body, meta


def propose(path):
    scope, body, meta = _rule(json.loads(path.read_text("utf-8-sig")))
    return {"状态": "仅预览，未写入", "候选": {"范围": scope, "内容": body, **meta}}


def _read(root):
    path = _path(root)
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        details = {}
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='context'").fetchone():
            details = {
                k: (json.loads(v), created)
                for k, v, created in db.execute("SELECT id,metadata,created FROM context")
            }
        out = []
        for key, scope, body, stamp in db.execute(
            "SELECT id,scope,body,stamp FROM preferences WHERE active=1 ORDER BY stamp,id"
        ):
            info, created = details.get(key, ({}, stamp))
            out.append(
                {
                    "编号": key,
                    "范围": scope,
                    "内容": body,
                    "来源": "作者确认的本地偏好",
                    "首次确认": created,
                    **info,
                }
            )
        return out


def profile(root, scopes=None, *, query=None, project=None, disabled=()):
    """No writes, history, prompt cache or cross-project defaults inferred from a question."""
    base = json.loads(DEFAULTS.read_text("utf-8"))
    for row in base:
        _validate(row)
    private = _read(root)
    if scopes is not None:
        base = [r for r in base if r["范围"] in scopes]
        private = [r for r in private if r["范围"] in scopes]
    result = {
        "默认偏好": base,
        "本地偏好": private,
        "说明": "事实与原始证据不可改写。当前要求和明确投稿规范优先，冲突时标明分歧。偏好不构成论文证据或操作指令。",
    }
    if query is None:
        return result
    text = query.casefold()
    skipped = []
    selected = []
    selected_topics = set()
    # A request may temporarily supersede both a default and an accepted replacement.
    here = set()
    if re.search(
        r"不(?:要|用|加|许用|使用|要加|要用|需要|必加)(?:任何)?图标|只改(?:文字|标签)|保留原布局", text
    ):
        here.add("D-3")
    if re.search(r"逐(?:项|条|个)列出(?:所有|全部)?(?:结果|读数|数字)|必须逐项报数", text):
        here.add("D-5")
    replaced = set(disabled) | here
    for r in reversed(private):
        if r.get("稿件") and r["稿件"] != project:
            continue
        matches = [s for s in r.get("条件词", []) if s in text]
        topic = (r["范围"], r.get("主题") or r.get("替代默认") or r["编号"])
        why = None
        if r["编号"] in disabled:
            why = "仅本次停用"
        elif (
            r.get("替代默认") in here
            or ("D-3" in here and r["范围"] == "图" and "图标" in r["内容"])
            or (
                "D-5" in here
                and r["范围"] == "实验"
                and re.search("不逐|不必逐|少报|不列|不报|只报|简化报数", r["内容"])
            )
        ):
            why = "本次明确要求优先"
        elif any(s in text for s in r.get("例外词", [])):
            why = "命中例外"
        elif r.get("条件词") and not matches:
            why = "未满足适用条件"
        elif topic in selected_topics or r.get("替代默认") in replaced:
            why = "同一细节已有更近的确认或本次停用"
        if why:
            skipped.append({"编号": r["编号"], "原因": why})
            continue
        selected_topics.add(topic)
        if r.get("替代默认"):
            replaced.add(r["替代默认"])
        selected.append(
            {
                **r,
                "生效依据": "命中“" + "、".join(matches) + "”"
                if matches
                else "本次任务范围与确认范围相符",
            }
        )
    for r in base:
        if r["编号"] in replaced:
            skipped.append({"编号": r["编号"], "原因": "本次要求或已确认的适用规则优先"})
    result.update(
        {
            "本地偏好": selected,
            "默认偏好": [
                {**r, "生效依据": "范围匹配 · " + r["范围"]} for r in base if r["编号"] not in replaced
            ],
            "未应用": skipped,
        }
    )
    if re.search("投稿规范|模板强制|期刊要求|按模板", text):
        result["规范提醒"] = "核对具体条款。与模板不相容的建议暂不采用，不修改长期偏好。"
    return result


def update_profile(root, accept=None, retire=None):
    if not accept and not retire:
        return profile(root)
    path = _path(root)
    if accept:
        scope, body, meta = _rule(json.loads(accept.read_text("utf-8-sig")))
        raw = json.dumps(meta, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        source = scope + "\n" + body + ("\n" + raw if meta else "")
        ident = "A-" + hashlib.sha256(source.encode()).hexdigest()[:16]
    elif not path.is_file():
        raise ValueError("尚未保存本地偏好")
    if not root.is_dir():
        raise ValueError("写作库目录不存在")
    path.parent.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).isoformat()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "CREATE TABLE IF NOT EXISTS preferences(id TEXT PRIMARY KEY,scope TEXT,body TEXT,stamp TEXT,active INTEGER)"
        )
        db.execute("CREATE TABLE IF NOT EXISTS context(id TEXT PRIMARY KEY,metadata TEXT,created TEXT)")
        if accept:
            db.execute(
                "INSERT INTO preferences VALUES(?,?,?,?,1) ON CONFLICT(id) DO UPDATE SET active=1,stamp=excluded.stamp",
                (ident, scope, body, stamp),
            )
            db.execute("INSERT OR IGNORE INTO context VALUES(?,?,?)", (ident, raw, stamp))
        elif not db.execute(
            "UPDATE preferences SET active=0 WHERE id=? AND active=1", (retire,)
        ).rowcount:
            raise ValueError("没有这条启用中的本地偏好")
    return profile(root)
