"""Local evidence retrieval. Assertions come from registered checks or verbatim passages."""
import collections
import math
import re
import unicodedata
import numpy as np
from baseline import normalize,short

NOISE=re.compile(r"请问|请帮我|帮忙|一下|如何|怎么|为什么|哪些|有什么|是否|怎样|有没有|可以|能否|多少|什么|说明一下|给我|请|论文中|资料里|这篇|研究中|结论是|是什么|的|这个|关于")
SPLIT=re.compile(r"[a-z]+[a-z0-9]*(?:[_-][a-z0-9]+)*|\d+(?:\.\d+)?|[\u3400-\u9fff]+")
WORD=re.compile(r"[\u3400-\u9fff]")
PAPER=re.compile(r"(?<![A-Z0-9])(?:R\d{2,4}|[UP][A-F0-9]{4,16})(?![A-Z0-9])")
SECTION=re.compile(r"^(?:请|帮我|查看|看看|找出|读一下|原文|论文|这篇|的|\s|[,.，。:：?？])*(摘要|引言|绪论|相关工作|问题定义|方法|理论分析|实验(?:结果)?|讨论|结论|总结|参考文献|正文|ABSTRACT|RESULTS|CONCLUSION)(?:部分|原文|内容|是什么|怎么说|有哪些|说了什么|\s|[,.，。:：?？])*$")


def fold(text):
    return unicodedata.normalize("NFKC",text).lower()


def words(value):
    for tok in SPLIT.findall(fold(value)):
        if WORD.match(tok):
            if len(tok)==1:
                yield tok
            else:
                for i in range(len(tok)-1):
                    yield tok[i:i+2]
        else:
            yield tok


def plain(text):
    return "".join(SPLIT.findall(fold(text)))


def excerpt(text,q):
    if len(text)<=235:
        return text
    fragments=re.split(r"(?<=[。！？!?])|(?<=\.)\s+",text)
    best=max(range(len(fragments)),key=lambda i:len(set(words(fragments[i]))&q))
    answer=fragments[best].strip()
    if len(answer)<65 and best+1<len(fragments):
        answer+=fragments[best+1]
    if len(answer)>275:
        start=min([fold(answer).find(w) for w in q if w in fold(answer)] or [0])
        first=max(0,min(start-58,len(answer)-255))
        answer=("…" if first else "")+answer[first:first+255]+("…" if first+255<len(answer) else "")
    return answer


def answer_for(entry,q):
    t=entry["type"]
    if t=="claim":
        c=entry["check"]
        return [
            ["核对结论" if c["relation"]=="支持" else c["relation"]+"提醒",c["claim"]],
            ["比较条件",c["condition"]],["原页观察",c["observed"]],
            ["适用边界",c["limit"]],["写作建议",c["advice"]]]
    if t=="figure":
        pages=entry["pages"]
        where="正文第 "+"、".join(map(str,pages))+" 页提到这一图表。" if pages else "现有索引还没有定位到正文提及位置。"
        return [["图表定位",entry["label"]+" 在 PDF 第 "+str(entry["page"])+" 页。"+where],
                ["提示","此处只有图表定位，请对照原图和正文核查数值与条件。"]]
    if t=="note":
        return [["随库写作记录",excerpt(entry["text"],q)],["适用范围","借鉴这里的叙述方式，具体结果需回到自己的实验记录。"]]
    return [["论文原句",excerpt(entry["text"],q)]]


class Finder:
    def __init__(self,graph,vectors,intent):
        self.docs=graph["papers"];self.data=graph
        self.rows=[];self.alias={};self.ids={};self.by_pair={};values=[];self.dfs=collections.Counter()
        by_term=collections.defaultdict(list)
        for i in self.docs:
            for s in (short(i),i):
                self.alias.setdefault(s.upper(),[]).append(i)
        def add(entry,terms,vector):
            idx=len(self.rows)
            entry["simple"]=plain(terms)
            self.rows.append(entry);values.append(vector)
            counts=collections.Counter(words(terms))
            self.dfs.update(counts.keys())
            entry["length"]=max(1,sum(counts.values()))
            for tok,n in counts.items():
                by_term[tok].append((idx,n))
        for uid,r in graph["records"].items():
            pid=r["paper"];raw=r["kind"]=="原文"
            use=normalize(vectors[uid]*.73+intent[uid]*.27) if uid in intent else vectors[uid]
            entry=dict(pid=pid,uid=uid,type="text" if raw else "note",label=r["kind"]+" · "+r["section"],
                       text=r["text"],page=r["first"],end=r["last"],route="unit/"+uid)
            self.ids[uid.upper()]=len(self.rows)
            add(entry,r["text"]+" "+r.get("logic","")+" "+r["section"],use)
        zero=np.zeros_like(values[0])
        for pid,p in self.docs.items():
            for key,t in p["targets"].items():
                caption=t.get("caption") or t.get("topic") or "图表位置"
                txt=" ".join(t.get(k) or "" for k in ("caption","question","observed","shape","topic"))
                pages=list(dict.fromkeys(m["page"] for m in t["mentions"]))
                entry=dict(pid=pid,uid=short(pid)+" "+key,type="figure",label=key+" · "+caption,
                           text=t.get("observed") or t.get("question") or caption,page=t["first"],
                           end=t["last"],route="item/"+pid+"/"+key,pages=pages,claims=t["claims"])
                self.by_pair[pid,key]=len(self.rows)
                refs=[vectors[k] for k in t.get("linked",[]) if k in vectors]
                add(entry,key+" "+txt,normalize(np.mean(refs,axis=0)) if refs else zero)
        for cid,c in graph["claims"].items():
            pid=c["paper"]
            entry=dict(pid=pid,uid=cid,type="claim",label=cid+" · "+c["target"]+" · "+c["relation"],
                       text=c["question"]+"。"+c["observed"],page=c["page"],end=c["page"],check=c,
                       route="claim/"+cid)
            self.ids[cid.upper()]=len(self.rows)
            refs=[vectors[k] for k in c["refs"] if k in vectors]
            add(entry," ".join(c[k] for k in ("claim","question","target","condition","limit","observed","advice")),
                normalize(np.mean(refs,axis=0)) if refs else zero)
        self.n=len(values)
        self.matrix=np.ascontiguousarray(values,dtype="float32")
        self.length=np.array([r["length"] for r in self.rows],dtype="float32")
        self.by_term={k:np.array(v,dtype="int32").T for k,v in by_term.items()}

    def ref(self,idx,q):
        e=self.rows[idx];p=self.docs[e["pid"]]
        out={k:v for k,v in e.items() if k not in ("simple","length","check")}
        out.update(text=excerpt(e["text"],q),title=p["title"],code=short(e["pid"]))
        if "check" in e:
            out["relation"]=e["check"]["relation"]
        return out

    def exact(self,question,pids,kind):
        def match(idx):
            return self.rows[idx]["pid"] in pids and (kind=="all" or self.rows[idx]["type"]==kind)
        direct=re.search(r"(?<![A-Z0-9])((?:R\d{2,4}|[UP][A-F0-9]{4,16})-[A-Z0-9]{3,30}|C\d{2,4})(?![A-Z0-9])",question)
        if direct:
            uid=direct[1];idx=self.ids.get(uid)
            if idx is None or not match(idx):
                return [],"没有在所选范围找到编号 "+uid
            output=[idx];e=self.rows[idx]
            if e["type"]=="claim":
                c=e["check"]
                output.extend([self.by_pair[(e["pid"],c["target"])]]+[self.ids[k.upper()] for k in c["refs"]])
            return [j for j in output if match(j)],""
        asked=PAPER.findall(question)
        if asked:
            selected=set()
            for code in asked:
                found=set(self.alias.get(code,[]))&pids
                if not found:
                    return [],"所选范围没有这篇论文，请核对编号和归档状态"
                if len(found)>1:
                    return [],"这个简写对应多篇论文，请使用完整编号"
                selected.update(found)
            pids.intersection_update(selected)
        spec=re.search(r"([图表])\s*(\d{1,3})(?!\d)",question)
        if spec and len(pids)>1:
            key=spec[1]+str(int(spec[2]))
            choices=[short(k) for k in sorted(pids) if (k,key) in self.by_pair]
            examples="可选论文有 "+"、".join(choices[:5])+(" 等。" if len(choices)>5 else "。") if choices else ""
            return [],"请先选择论文或在问题中写明编号，再定位"+key+"。"+examples
        if spec and len(pids)==1:
            pid=next(iter(pids));key=spec[1]+str(int(spec[2]))
            idx=self.by_pair.get((pid,key))
            if idx is None:
                if self.docs[pid]["topic"]=="personal":
                    return None,""
                return [],"该篇还没有登记这个图表，请核对论文编号和图表号"
            t=self.docs[pid]["targets"][key]
            ids=[self.ids[c.upper()] for c in t["claims"]]+[idx]
            ids.extend(self.ids[k.upper()] for k in t.get("linked",[]) if k.upper() in self.ids)
            for cid in t["claims"]:
                ids.extend(self.ids[k.upper()] for k in self.data["claims"][cid]["refs"])
            return [j for j in dict.fromkeys(ids) if match(j)],"该范围下没有已登记的对应材料"
        raw=PAPER.sub("",question)
        page=re.search(r"(?:第\s*(\d{1,5})\s*页|(?<![A-Z])P[. ]+(\d{1,5})(?!\d))",raw)
        if page and len(pids)>1:
            return [],"请先选择论文或在页码旁写明论文编号。"
        if page:
            pid=next(iter(pids))
            n=int(page[1] or page[2])
            if not 1<=n<=int(self.docs[pid]["pages"]):
                return [],"所选 PDF 共 "+str(self.docs[pid]["pages"])+" 页，请核对页码。"
            terms=set(words(NOISE.sub(" ",fold(raw[:page.start()]+" "+raw[page.end():]))))
            ids=[idx for idx,r in enumerate(self.rows) if match(idx) and int(r["page"])<=n<=int(r["end"])]
            ids.sort(key=lambda i:(self.rows[i]["type"]!="text",-len(terms&set(words(self.rows[i]["text"])))))
            if kind=="all":
                ids=[i for i in ids if self.rows[i]["type"]=="text"]
            return ids[:10],"这页没有符合条件的记录。请打开原件核查文字层、页码和筛选范围。"
        section=SECTION.fullmatch(raw)
        if len(pids)==1 and section and kind in ("all","text"):
            pid=next(iter(pids))
            part={"ABSTRACT":"摘要","RESULTS":"实验","CONCLUSION":"结论","实验结果":"实验","总结":"结论","绪论":"引言"}.get(section[1],section[1])
            ids=[self.ids[u.upper()] for u in self.docs[pid]["units"]
                 if self.data["records"][u]["kind"]=="原文" and self.data["records"][u]["section"]==part]
            return ids[:10],"这篇论文没有单独标出「"+part+"」章节，请打开原件核对。"
        if len(pids)==1 and asked and plain(question)==plain(asked[0]):
            ids=[idx for idx,e in enumerate(self.rows) if match(idx)]
            ids.sort(key=lambda i:(self.rows[i]["type"]!="text","摘要" not in self.rows[i]["label"],int(self.rows[i]["page"])))
            return ids[:8],""
        return None,""

    def ask(self,query,eligible,kind,model):
        def empty(message=""):
            return dict(mode="empty",blocks=[],hits=[],message=message or "没有找到足以回答的原文。试试更具体的术语、论文编号或图表号。")
        if not eligible:
            return empty("所选范围还没有可查阅的文献")
        question=unicodedata.normalize("NFKC",query).upper()
        compact=NOISE.sub(" ",fold(PAPER.sub(" ",question)))
        q=set(words(compact))
        exact,msg=self.exact(question,eligible,kind)
        if exact is None and len(eligible)>1 and re.search(r"(?:这|该|那)(?:个|篇|项|组)?(?:论文|文章|实验|研究|模型|结果|方法|工作)",query):
            return empty("请先选择具体论文，或在问题里加上论文编号，例如 R23。")
        if exact is not None:
            if not exact:
                return empty(msg)
            ranked=exact;mode="exact"
        else:
            allowed=np.array([r["pid"] in eligible and (kind=="all" or r["type"]==kind) for r in self.rows])
            if not allowed.any() or not q:
                return empty()
            lex=np.zeros(self.n);weight=np.zeros(self.n);hits=np.zeros(self.n)
            total=0.
            for tok in sorted(q):
                count=self.dfs[tok]
                idf=math.log(1+(self.n-count+.5)/(count+.5))
                total+=idf
                if not count:
                    continue
                idx,tf=self.by_term[tok]
                lex[idx]+=idf*(tf*2.3)/(tf+1.3*(.32+.68*self.length[idx]/105.))
                weight[idx]+=idf;hits[idx]+=1
            title_hits={}
            simple=plain(compact)
            for k in eligible:
                title=plain(self.docs[k]["title"]+" "+self.docs[k]["author"]+" "+self.docs[k]["short"])
                if len(simple)>=2 and simple in title:
                    title_hits[k]=1
            if not np.any(hits[allowed]) and not title_hits:
                return empty()
            sem=self.matrix@model.encode([PAPER.sub("",question).strip() or query],query=True)
            coverage=weight/max(total,.01)
            score=lex/max(1.,lex[allowed].max())*.35+coverage*.32+np.clip((sem-.58)*2.7,0,1)*.33
            guide=bool(re.search(r"怎么写|如何写|怎样写|如何叙述|写法|如何交代|如何描述|怎么交代|怎么叙述",query))
            figure=bool(re.search(r"图[表形\d示]|表格|绘图|配图|图题|表题",query))
            result=[]
            for idx in np.flatnonzero(allowed):
                r=self.rows[idx]
                pref=title_hits.get(r["pid"],0)
                if not pref and ((len(q)>=4 and hits[idx]<2 and coverage[idx]<.35) or not hits[idx]):
                    continue
                s=float(score[idx])
                if pref:
                    s+=.14+(.10 if "摘要" in r["label"] else 0)
                if simple and simple in r["simple"]:
                    s+=.13
                if r["type"]=="claim" and hits[idx]>1 and coverage[idx]>=.27:
                    s+=.13
                if guide and r["type"] in ("note","claim"):
                    s+=.09
                if figure and r["type"]=="figure":
                    s+=.14
                if (hits[idx]>=1 and (coverage[idx]>.14 or sem[idx]>.83) and s>=.23) or pref:
                    result.append((s,int(idx)))
            result.sort(key=lambda x:(-x[0],x[1]))
            ranked=[];extra=[];freq=collections.Counter()
            for score,idx in result:
                pid=self.rows[idx]["pid"]
                if freq[pid]<(3 if len(eligible)>1 else 10):
                    ranked.append(idx)
                else:
                    extra.append(idx)
                freq[pid]+=1
                if len(ranked)>=10:
                    break
            ranked+=extra
            if not ranked:
                return empty()
            mode="hybrid"
        chosen=list(dict.fromkeys(ranked))[:10]
        primary=self.rows[chosen[0]]
        answer=answer_for(primary,q)
        blocks=[dict(label=k,text=v,ref=1) for k,v in answer if v]
        if primary["type"]=="text" and len(chosen)>1:
            for pos,idx in enumerate(chosen[1:5],2):
                row=self.rows[idx]
                if row["type"]=="text" and row["text"]!=primary["text"] and (
                        mode!="exact" or primary["label"]==row["label"]):
                    blocks.append(dict(label="相关原句" if primary["pid"]==row["pid"] else "另一篇论文",text=excerpt(row["text"],q),ref=pos))
                    break
        return dict(mode=mode,blocks=blocks,hits=[self.ref(idx,q) for idx in chosen],message="",
                    kind=primary["type"],relation=primary.get("check",{}).get("relation",""))
