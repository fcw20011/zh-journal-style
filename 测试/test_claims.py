"""Behaviour checks for numeric-context warnings; no corpus access required."""

from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE if (HERE / "zh-journal-style").is_dir() else HERE.parent
sys.path.insert(0, str(ROOT / "zh-journal-style" / "scripts"))
from claim_check import compare_claims


class ClaimChecks(unittest.TestCase):
    def test_group_swap_and_location(self):
        findings = compare_claims("记录\n白天检出率为93.75%，夜间为50%。", "白天检出率为50%，夜间为93.75%。")
        self.assertEqual(len(findings), 2)
        self.assertEqual(findings[0]["改前"]["行"], 2)
        self.assertEqual(findings[0]["改后"]["行"], 1)
        self.assertEqual(findings[0]["变化"]["组别"], ["白天", "夜间"])

    def test_reassigned_measurement(self):
        pairs = [
            ("平均用时5 ms。", "最大用时5 ms。", "统计量"),
            ("准确率提高3个百分点。", "准确率降低3个百分点。", "方向"),
            ("检出率为95%。", "误报率为95%。", "指标"),
            ("按语句计算的恢复率为65%。", "按帧计算的恢复率为65%。", "计数对象"),
            ("语句恢复率为79%。", "帧恢复率为79%。", "计数对象"),
            ("水印帧恢复率为95%。", "采样帧恢复率为95%。", "计数对象"),
            ("恢复18/20。", "恢复18/30。", "分母"),
            ("白天和夜间分别为95%和50%。", "白天和夜间分别为50%和95%。", "组别"),
            ("恢复率由95%降至50%。", "恢复率由50%升至95%。", "数值角色"),
            ("甲组为90%，乙组为80%。", "甲组为80%，乙组为90%。", "组别"),
            ("模型A准确率为85%。", "模型B准确率为85%。", "组别"),
            ("平均耗时为5 ms。平均耗时为5 ms。", "平均耗时为5 ms。最大耗时为5 ms。", "统计量"),
            ("准确率为96%，但夜间未达标。", "准确率为96%，全部达标。", "例外待复核"),
        ]
        for old, new, label in pairs:
            with self.subTest(before=old, after=new):
                self.assertIn(label, compare_claims(old, new)[0]["类别"])

    def test_no_alarm_for_equivalent_or_missing_context(self):
        pairs = [
            ("白天为93.75%，夜间为50%。", "夜间为50%，白天为93.75%。"),
            ("白天和夜间检出率分别为95%和50%。", "夜间检出率为50%，白天检出率为95%。"),
            ("按语句计算的恢复率为65%。", "按句统计的恢复率为65%。"),
            ("语句覆盖率为80%。", "按语句统计的覆盖率为80%。"),
            ("峰值用时为10毫秒。", "最大用时为10 ms。"),
            ("白天为93.75%，夜间为50%。", "白天较高，夜间较低。"),
            ("平均用时5 ms。", r"平均用时 $5\,\mathrm{ms}$。"),
            (r"准确率提升 $3\%$。", "准确率提高3%。"),
            ("平均用时5 ms。", "平均用时为5毫秒。"),
            ("甲组和乙组的准确率均为80%。", "准确率为80%。"),
            ("白天检出率为90%，夜间为90%。", "两组检出率均为90%。"),
            ("准确率为96%，但夜间未达标。", "准确率为96%，并非全部达标。"),
        ]
        for old, new in pairs:
            with self.subTest(before=old, after=new):
                self.assertEqual(compare_claims(old, new), [])


if __name__ == "__main__":
    unittest.main()
