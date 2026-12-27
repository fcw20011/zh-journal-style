"""Offline, synthetic walk-through. No manuscript, network, local corpus or preexisting output required."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

EX = Path(__file__).resolve().parent
BASE = EX.parents[1]
ENTRY = BASE / "zh-journal-style/scripts/journal.py"


def save(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(data, out, ensure_ascii=False, indent=2)
        out.write("\n")


def exercise(out):
    def run(name, *args):
        command = [sys.executable, "-B", "-X", "utf8", ENTRY, "--root", out, *args]
        child = subprocess.run(
            command,
            capture_output=True,
            cwd=EX,
            encoding="utf-8",
            errors="replace",
            env={**os.environ, "PYTHONUTF8": "1"},
        )
        if child.returncode:
            raise ValueError(f"{name} 未通过\n" + child.stderr)
        result = json.loads(child.stdout)
        save(out / name, result)
        return result

    route = run("模块.json", "guide", "实验怎么取舍，复算误差线并检查图中文字", "--check")
    for image in ("示意", "改图"):
        run(image + ".json", "figcheck", image + ".svg", "--width-mm", "83", "--min-pt", "8")
    stats = run("复算.json", "stats", "记录.csv", "--plan", "统计.json", "--draft", "示例稿.md")
    argument = run(
        "对应.json", "argument", "示例稿.md", "--map", "论证.json", "--stats", out / "复算.json"
    )
    refs = run(
        "书目.json", "refcheck", "书目.bib", "--source", "元数据甲.json", "--source", "元数据乙.json"
    )
    freeze = run("清单.json", "review-pack", "示例稿.md")
    for author, line, note, basis, acceptance in [
        ("甲", "L11", "图注的 n 对应什么单位？", "同一会话有多条观测。", "核对独立单位与误差线。"),
        ("乙", "L14", "这组对照是否做了显著性检验？", "仅有三个配对会话。", "说明推断边界。"),
    ]:
        save(
            out / (author + ".json"),
            {
                **freeze["空白报告"],
                "审读标识": author,
                "范围": "合成练习",
                "意见": [
                    {"编号": "1", "位置": line, "问题": note, "依据": basis, "验收条件": acceptance}
                ],
            },
        )
    packed = run(
        "意见.json",
        "review-pack",
        "示例稿.md",
        "--report",
        out / "甲.json",
        "--report",
        out / "乙.json",
    )
    response = run(
        "答复核对.json",
        "response",
        "示例稿.md",
        "修订稿.md",
        "--issues",
        out / "意见.json",
        "--replies",
        "回复.json",
    )
    check = run(
        "交付.json",
        "submit",
        "修订稿.md",
        "--report",
        out / "答复核对.json",
        "--input",
        "示例稿.md",
        "--input",
        out / "意见.json",
        "--input",
        "回复.json",
        "--figure",
        "改图.svg",
        "--require",
        "图",
        "--require",
        "正文PDF",
    )
    return {
        "模块检查": route["检查"],
        "有效会话数": stats["分组结果"][0]["独立单位数"],
        "排除行": stats["排除行"],
        "核稿通过": sum(r["匹配"] for r in stats["核稿"]),
        "已绑定差值": [x["差值"] + x["单位"] for x in argument["论证"][0]["已绑定差值"]],
        "书目待核": [x["检查"] for x in refs["待核项"]],
        "合成意见数": packed["待核数"],
        "提供回复数": response["已提供回复数"],
        "待人工复核数": response["仍待复核数"],
        "交付待核": [x["检查"] for x in check["待核项"]],
    }


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="journal-v6-") as name:
        print(json.dumps(exercise(Path(name)), ensure_ascii=False, indent=2))
