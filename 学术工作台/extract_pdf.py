"""Run the PDF parser in a disposable process. Read one file, write JSON only."""
from contextlib import closing
import json
import re
import sys
import unicodedata

import pypdfium2 as pdfium

MAX_PAGES = 500
MAX_TEXT = 1_000_000
MAX_UNITS = 6500
HEADING = re.compile(r"^(?:第[一二三四五六七八九十\d]+章\s*|\d+(?:[.．]\d+)*[\s、.．]*)?(摘要|引言|绪论|相关工作|背景|实验|评估|结果|分析|讨论|结论|总结|方法|参考文献|abstract|introduction|methods?|results?|discussion|experiments?|conclusions?|references)",re.I)
PARTS = {"摘要":"摘要","abstract":"摘要","引言":"引言","绪论":"引言","introduction":"引言",
         "相关工作":"相关工作","背景":"相关工作","实验":"实验","评估":"实验","结果":"实验",
         "分析":"讨论","讨论":"讨论","结论":"结论","总结":"结论","方法":"方法",
         "参考文献":"参考文献","references":"参考文献","discussion":"讨论"}


def clean(s):
    s = unicodedata.normalize("NFKC", str(s or ""))
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b\ufeff]", "", s)
    return re.sub(r"[ \t]+"," ",s).strip()


def pieces(s, limit=208):
    """Prefer natural sentence boundaries; retain the page number in the caller."""
    while len(s)>limit:
        cuts=[m.end() for m in re.finditer(r"[。！？；.!?;](?:\s+|(?=[^\d])|$)|，|,\s",s[:limit])]
        n=cuts[-1] if cuts and cuts[-1]>limit//2 else limit
        if n==limit and s[n-1].isascii() and s[n].isalnum():
            n=max(s.rfind(" ",limit//2,limit),0) or limit
        yield s[:n].strip()
        s=s[n:].strip()
    if s:
        yield s


def section_name(line):
    if len(line)>52:
        return None
    m=HEADING.match(line.strip())
    if not m:
        return None
    word=m[1].lower()
    if word.isascii() and len(line)>m.end() and line[m.end()].isalnum():
        return None
    if word in PARTS:
        return PARTS[word]
    return "结论" if word.startswith("conclusion") else "方法" if word.startswith("method") else "实验"


def extract(path):
    units=[];empty=[];letters=0;total=0;section="正文"
    with closing(pdfium.PdfDocument(path)) as doc:
        n=len(doc)
        if not 1<=n<=MAX_PAGES:
            raise ValueError("页数应在 1 至 500 之间，请拆分后导入")
        try:
            info=doc.get_metadata_dict()
        except Exception:
            info={}
        for index in range(n):
            with closing(doc[index]) as page:
                with closing(page.get_textpage()) as text:
                    if text.count_chars()>160_000:
                        raise ValueError("单页文本过多，请拆分后导入")
                    raw=text.get_text_bounded()
            lines=[clean(x) for x in raw.splitlines()]
            lines=[x for x in lines if x and not re.fullmatch(r"[-—\s]*\d{1,4}[-—\s]*",x)]
            length=sum(map(len,lines))
            total+=length
            if total>MAX_TEXT:
                raise ValueError("提取文本超过 100 万字，请拆分后导入")
            chars=sum(1 for line in lines for c in line if c.isalpha())
            if chars<4:
                empty.append(index+1)
                continue
            letters+=chars
            block=""
            def flush(buf,sec):
                for part in pieces(buf):
                    if len(part)>=3:
                        units.append([index+1,sec,part])
            for line in lines:
                head=section_name(line)
                if head:
                    flush(block,section)
                    section=head
                    block=""
                joiner="" if block and '\u4e00'<=block[-1]<='\u9fff' and '\u4e00'<=line[0]<='\u9fff' else " "
                if block and len(block)+len(line)>208 and len(block)>=95:
                    flush(block,section)
                    block=""
                block=block+joiner+line if block else line
            flush(block,section)
            if len(units)>MAX_UNITS:
                raise ValueError("片段数量过多，请拆分后导入")
    if letters<20 or not units:
        raise ValueError("没有足够的可检索文字。扫描件请先在本机完成 OCR，再导入带文字层的 PDF")
    title=clean(info.get("Title")).replace("\n"," ").replace("\r"," ")[:180]
    if re.match(r"(?i)^(untitled|unknown|无标题|Microsoft Word|Adobe (?:PDF|Acrobat))",title):
        title=""
    author=clean(info.get("Author")).replace("\n"," ").replace("\r"," ")[:90]
    if author.lower() in ("anonymous","unknown","user","admin","administrator"):
        author=""
    return dict(title=title,author=author,pages=n,units=units,empty=empty)


if __name__=="__main__":
    try:
        result=extract(sys.argv[1])
    except ValueError as e:
        result={"error":str(e) if '导入' in str(e) or 'OCR' in str(e) else 'PDF 内容异常，请尝试重新导出'}
    except Exception as e:
        result={"error":"PDF 已加密，请用可读取的副本导入" if "password" in str(e).lower() else "无法读取 PDF，请检查是否损坏或加密"}
    print(json.dumps(result,ensure_ascii=False,separators=(",",":")))
