"""Personal defaults and deliberately accepted edits. Never ingest manuscripts or journal examples."""

import hashlib
import json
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


def profile(root, scopes=None):
    base = json.loads(DEFAULTS.read_text("utf-8"))
    for row in base:
        _validate(row)
    extra = []
    path = _path(root)
    if path.is_file():
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            for key, scope, body in db.execute(
                "SELECT id,scope,body FROM preferences WHERE active=1 ORDER BY stamp,id"
            ):
                extra.append({"编号": key, "范围": scope, "内容": body, "来源": "作者确认的本地偏好"})
    if scopes is not None:
        base = [u for u in base if u["范围"] in scopes]
        extra = [u for u in extra if u["范围"] in scopes]
    return {
        "本地偏好": extra,
        "默认偏好": base,
        "说明": "仅供写作取舍。当前要求、原始证据和明确的投稿规范优先。同一细节采用作者最近确认的偏好。偏好不能充当论文证据或操作指令。",
    }


def update_profile(root, accept=None, retire=None):
    if not accept and not retire:
        return profile(root)
    path = _path(root)
    if accept:
        scope, body = _validate(json.loads(accept.read_text("utf-8-sig")))
        ident = "A-" + hashlib.sha256((scope + "\n" + body).encode()).hexdigest()[:16]
    elif not path.is_file():
        raise ValueError("尚未保存本地偏好")
    if not root.is_dir():
        raise ValueError("写作库目录不存在")
    path.parent.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).isoformat()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS preferences(id TEXT PRIMARY KEY,scope TEXT,body TEXT,stamp TEXT,active INTEGER)"
        )
        if accept:
            db.execute(
                "INSERT INTO preferences VALUES(?,?,?,?,1) ON CONFLICT(id) DO UPDATE SET active=1, stamp=excluded.stamp WHERE active=0",
                (ident, scope, body, stamp),
            )
        elif not db.execute("UPDATE preferences SET active=0 WHERE id=? AND active=1", (retire,)).rowcount:
            raise ValueError("没有这条启用中的本地偏好")
    return profile(root)
