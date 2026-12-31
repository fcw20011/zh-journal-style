"""Restore the checked-in RAG data into a fresh checkout. Python 3.12, offline."""
import argparse
import hashlib
from pathlib import Path
import re
import shutil

SNAPSHOTS = Path(__file__).resolve().parent
ROOT = SNAPSHOTS.parent
EXTRA = "协作版"


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def plan():
    """Verify every source and every destination before creating any file."""
    seen = set()
    pending = []
    for release, count in (("v3", 77), (EXTRA, 123)):
        manifest = SNAPSHOTS / release / "SHA256SUMS"
        rows = manifest.read_text(encoding="utf-8-sig").splitlines()
        if len(rows) != count:
            raise ValueError(f"{release} 清单应有 {count} 项")
        for row in rows:
            expected, name = row.split("  ", 1)
            rel = Path(name)
            if (not re.fullmatch("[0-9a-f]{64}", expected)
                    or rel.anchor or ".." in rel.parts or rel in seen
                    or not name.startswith(("信息安全学报/论文PDF/", "写作库数据/"))):
                raise ValueError(f"清单路径或摘要无效 {name}")
            seen.add(rel)
            # v3 keeps the PDF originals in v2 and supplies only the newer main database.
            base = "v2" if release == "v3" and rel.suffix == ".pdf" else release
            source = SNAPSHOTS / base / rel
            target = ROOT / rel
            if source.resolve() != source or target.resolve() != target or target.is_symlink():
                raise ValueError(f"路径包含重定向 {name}")
            if digest(source) != expected:
                raise ValueError(f"快照校验失败 {name}")
            if target.exists():
                if not target.is_file() or digest(target) != expected:
                    raise ValueError(f"保留已有文件 {name}。请在全新克隆中恢复。")
            else:
                pending.append((source, target, expected))
    return pending, len(seen)


def main():
    parser = argparse.ArgumentParser(description="校验并恢复仓库中的论文、个人文库和索引")
    parser.add_argument("--check", action="store_true", help="只核对快照与目标文件，不写入")
    args = parser.parse_args()
    try:
        pending, count = plan()
        print(f"校验通过 {count} 项，待恢复 {len(pending)} 项。")
        if args.check:
            return
        for source, target, expected in pending:
            target.parent.mkdir(parents=True, exist_ok=True)
            with source.open("rb") as src, target.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            if digest(target) != expected:
                raise ValueError(f"复制后校验失败 {target.relative_to(ROOT)}")
        print(f"恢复完成，新增 {len(pending)} 个文件。工作库位于 {ROOT}")
    except (OSError, ValueError) as error:
        parser.exit(1, f"恢复中止。{error}\n")


if __name__ == "__main__":
    main()
