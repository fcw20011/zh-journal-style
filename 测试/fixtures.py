"""Synthetic local test inputs. Do not include these in a journal library."""
from pathlib import Path
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas


def make_pdf(path, i=1, text_layer=True):
    pdfmetrics.registerFont(TTFont("CN", "C:/Windows/Fonts/simhei.ttf"))
    c = Canvas(str(path), pagesize=(600, 800), invariant=1)
    c.setTitle("程序测试·虚构样本")
    if not text_layer:
        c.rect(12, 18, 300, 500)
        c.showPage()
        c.save()
        return
    code = f"SYN{i:03d}"

    def line(x, y, s, size=10):
        c.setFont("CN", size)
        c.drawString(x, 800 - y, s)

    def header(page):
        line(45, 36, f"程序测试专用  虚构样本  第{page}页")
        line(50, 765, f"内部页脚{page}")

    header(1)
    line(160, 85, "模拟论文 · 仅供程序测试 " + code, 15)
    line(60, 124, "摘 要：针对演示数据中水印定位误差的问题，本文提出一种测试方法。实验结果表明，")
    line(40, 140, f"在虚构编号{code}的测试中，可以观察到同步定位误差的变化。所有数据均为测试用。")
    line(40, 156, "关键词：演示；检索；测试")
    line(40, 190, "1 引言", 12)
    line(60, 212, "近年来，测试场景中常使用合成语料进行验证。")
    line(60, 230, "然而，现有方法难以识别帧偏移，导致")
    line(40, 246, "水印位置出现变化。")
    line(60, 265, "为此，本文设计了合成信号定位方案。")
    line(40, 319, "2 相关工作", 12)
    line(60, 343, "已有研究关注偏移检测与多源数据的比较。")
    line(312, 190, "3 同步算法设计", 12)
    line(332, 212, "首先，利用定位序列估计信号偏移量。")
    line(332, 230, "然后，将偏移量用于调整检测窗口。")
    line(312, 274, "4 实验与分析", 12)
    line(332, 297, "为了验证定位效果，选取合成音频作为样本。")
    line(332, 315, "与基线方法相比，检测率提高了两个百分点。")
    line(332, 333, "这是因为检测窗口随信号偏移而调整。")
    line(332, 353, "在连续两页的测试中，跨页段落的前半部分")
    c.showPage()
    header(2)
    line(40, 92, "和后半部分均应得到保留，便于后续核对页码。")
    line(40, 128, "5 结论", 12)
    line(60, 150, "综上，测试程序能够读取虚构论文的各章节。")
    line(60, 168, f"今后将增加编号{code}的验证场景。")
    line(40, 222, "参考文献")
    line(40, 240, "此处文字严禁进入向量库和风格统计分析。")
    c.showPage()
    c.save()


if __name__ == "__main__":
    import sys
    folder = Path(sys.argv[1])
    folder.mkdir(exist_ok=True, parents=True)
    make_pdf(folder / "fixture.pdf")
