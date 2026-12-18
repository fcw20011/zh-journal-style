"""Read-only audit of one draft paragraph and its local comparison tables."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

out = Path(__file__).resolve().parents[1]/"信息安全学报/分析结果/研究型论文库/改写对照"
parser = argparse.ArgumentParser()
parser.add_argument("manuscript", type=Path, help="含 main.tex 和 evidence 的目录")
base = parser.parse_args().manuscript
# 稿件对应的预期数据保存在本机，不随测试代码分发。
baseline = json.loads((out / "原稿数据核对.json").read_text(encoding="utf8"))
files = {}


def read(name):
    p = base/name
    raw = p.read_bytes()
    files[name] = hashlib.sha256(raw).hexdigest()
    return raw.decode("utf-8-sig")


def rows(name):
    return list(csv.DictReader(read(name).splitlines()))


source = read("main.tex").splitlines()
assert source[272] == (out/"A-原稿.txt").read_text(encoding="utf8").strip()
coverage = rows("evidence/coverage.csv")
test = rows("evidence/compact_frame_128/compact128_per_file.csv")
static = json.loads(read("evidence/compact_frame_128/summary_compact128.json"))
moving = json.loads(read("evidence/blind_sync_128/summary_blind_sync.json"))["self_check"]
assert len(coverage) == len(set(r["file_id"] for r in coverage)) == 200
assert static["frame_bits"] == 128 and static["check_bits"] == 40
recovered = baseline["改用序号后正确恢复帧"]
assert set(recovered) == {"fixed64", "adaptive"}
assert moving["clean_frames_recovered"] == recovered
assert all(n == moving["clean_frames_expected"] for n in recovered.values())
report = {}
for name in ("development", "holdout"):
    reference = baseline[name]
    expected = (reference["408位足长语句"], reference["408位完整帧"],
                reference["128位固定64正确恢复帧"], reference["时间字段置零固定64平均SNR"])
    group = [r for r in coverage if r["cohort"] == name]
    assert len(group) == 100
    got = (sum(int(r["eligible_408bits"]) for r in group),sum(int(r["complete_frames"]) for r in group))
    assert got == expected[:2]
    assert sum(int(r["eligible_128bits"]) for r in group) == 100
    ids = {r["file_id"] for r in group}
    for cond in ("clean","negative"):
        results = [r for r in test if r["cohort"] == name and r["condition"] == cond and r["method"] == "fixed64"]
        assert len(results) == 100 and {r["file_id"] for r in results} == ids
        assert sum(int(r["complete_frames"]) for r in results)==expected[2]
        if cond=="clean":
            assert sum(int(r["exact_frames"]) for r in results)==expected[2]
            assert sum(int(r["recovered_clip"]) for r in results)==100
        else:
            assert sum(int(r["valid_frames"]) for r in results)==0
    assert round(static["snr_db"][name+"_fixed64"]["mean"],2) == expected[3]
    shifts = {}
    for method in ("fixed64","adaptive"):
        tag = name+"_"+method
        db = moving["snr_db"][tag]
        assert db["static_time0"]["mean"] == static["snr_db"][tag]["mean"]
        shifts[method] = round(db["indexed_k"]["mean"]-db["static_time0"]["mean"],4)
        assert abs(shifts[method]) <= .001
    report[name] = {"语句总数":100, "408位足长语句":got[0], "408位完整帧":got[1],
                    "128位足长语句":100, "128位固定64正确恢复帧":expected[2],
                    "128位固定64未嵌入误接受":0,"未嵌入预设窗口":expected[2],
                    "时间字段置零固定64平均SNR":expected[3], "改用序号后的均值差dB":shifts}
report["改用序号后正确恢复帧"] = moving["clean_frames_recovered"]
report["依据SHA256"] = files
(out/"本次核对.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n", encoding="utf8")
print("核对完成", report["development"], report["holdout"])
