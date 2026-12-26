"""A portable, local-only sheet for the approved crops of one immutable batch."""

from html import escape
from pathlib import Path
from urllib.parse import quote


def gallery(plates, claims):
    cards = []
    for v in plates:
        p, n = v["paper"], v["number"]
        label = escape(f"{v['author']} · 图 {n}")
        form = escape(v["shape"])
        title = escape(v["title"])
        original = "../../../" + quote(Path(v["pdf"]).as_posix(), safe="/")
        observations = [row for row in claims if row["paper"] == p and row["target"] == "图" + str(n)]
        pieces = []
        for s in v["parts"]:
            page = s["page"]
            pieces.append(
                f'<a href="{original}#page={page}"><img loading="lazy" src="{s["path"]}" '
                f'alt="{label} 第 {page} 页"><span>原页 {page} ↗</span></a>'
            )
        warning = (
            "<strong>图文方向冲突，仅供核对版式</strong>"
            if any(t["relation"] == "冲突" for t in observations)
            else ""
        )
        note = "".join("<p>" + escape(t["advice"]) + "</p>" for t in observations)
        cards.append(
            f'<article data-form="{form}" data-paper="{escape(p)}">'
            f'<div class="meta"><b>{label}</b><em>{form} · {escape(v["layout"])}</em></div>'
            f'<div class="art">{"".join(pieces)}</div><h2>{title}</h2>{warning}{note}'
            f"<footer>{escape(p)}</footer></article>"
        )
    options = "".join(f"<option>{escape(s)}</option>" for s in sorted({v["shape"] for v in plates}))
    return (
        """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>研究型论文插图对读 · 第 4 版</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f5f5f1;color:#172f37;font:15px/1.6 "Microsoft YaHei",sans-serif}
header,main,nav{width:min(1460px,92%);margin:auto}header{padding:38px 0 14px;border-bottom:2px solid #155852}
header b{color:#02685e;font-weight:600;letter-spacing:.12em}h1{margin:.15em 0;font-size:clamp(25px,3vw,38px)}
p{color:#56696b;margin:4px 0}nav{display:flex;align-items:center;gap:12px;flex-wrap:wrap;background:#f5f5f1;padding:17px 0;position:sticky;top:0;z-index:1}
input,select{border:1px solid #b4c5c1;color:inherit;padding:9px 14px;background:#fff;font:inherit;border-radius:4px}
input{flex:1;min-width:170px}output{font-variant-numeric:tabular-nums;color:#07594e}
main{display:grid;gap:18px;grid-template-columns:repeat(auto-fill,minmax(min(100%,380px),1fr));align-items:start;padding-bottom:45px}
article{background:white;padding:18px 20px;border:1px solid #e0e5e1;border-radius:6px;min-width:0}
.meta{display:flex;justify-content:space-between;flex-wrap:wrap;align-items:baseline;gap:4px}
em,footer{font-style:normal;color:#557473;font-size:13px}
.art{margin:14px 0;border-block:1px solid #ebefed}a{display:block;position:relative;padding:15px 0 24px}
a span{position:absolute;right:0;bottom:1px;color:#07685f;font-size:12px}
img{width:100%;height:234px;object-fit:contain}h2{font-size:17px;line-height:1.48;margin:.5em 0}
footer{padding-top:8px;font-family:Consolas,monospace}strong{color:#a34822}article p{font-size:14px}
@media(max-width:580px){nav{position:static}header{padding-top:24px}select{max-width:65%}}
</style></head><body><header><b>期刊写作库　 /　 第 4 版</b><h1>研究型论文插图对读</h1>
<p>本地批次快照。点击图像回到对应 PDF 页。跨页图按原序展示。实刊用于借鉴画法，实验结论请另查作者原始材料。</p>
</header><nav aria-label="筛选图例"><input type="search" id="q" aria-label="搜索" placeholder="搜索作者、图题、论文编号或图号">
<select id="kind" aria-label="按图形筛选"><option value="">全部图形</option>"""
        + options
        + """</select>
<output aria-live="polite"></output></nav><main>"""
        + "".join(cards)
        + r"""</main><script>
const q=document.querySelector("#q"), kind=document.querySelector("#kind"), list=[...document.querySelectorAll("article")];
function filterCards(){let n=0;const terms=q.value.toLowerCase().trim().split(/\s+/);
for(const c of list){const text=c.textContent.toLowerCase().replace(/图\s+(\d+)/g,"图$1");
c.hidden=(kind.value && c.dataset.form!==kind.value)||!terms.every(t=>text.includes(t)); if(!c.hidden)n++;}
document.querySelector("output").textContent=n?n+" / "+list.length+" 幅":"未找到匹配图例";}
q.oninput=kind.onchange=filterCards;filterCards();
</script></body></html>"""
    )
