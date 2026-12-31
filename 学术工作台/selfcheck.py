"""Repeatable offline acceptance tests. Never open the live personal shelf."""
import argparse
import contextlib
import gzip
import hashlib
import http.client
import json
from pathlib import Path
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from urllib.parse import quote

HERE=Path(__file__).resolve().parent


def sample(text):
    """Synthetic two-page text PDF. No copied paper or external font."""
    objects=[b"<< /Type /Catalog /Pages 2 0 R >>",
             b"<< /Type /Pages /Kids [4 0 R 6 0 R] /Count 2 >>",
             b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for index,line in enumerate(("Abstract. Crop growth is recorded in the greenhouse.",text)):
        content=b"BT /F0 11 Tf 60 700 Td ("+line.encode("ascii")+b") Tj ET\n"
        objects.extend([b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources "
                        b"<< /Font << /F0 3 0 R >> >> /Contents "+str(5+2*index).encode()+b" 0 R >>",
                        b"<< /Length "+str(len(content)).encode()+b" >>\nstream\n"+content+b"endstream"])
    pdf=b"%PDF-1.4\n";index=b"0000000000 65535 f \n"
    for n,obj in enumerate(objects,1):
        index+=b"%010d 00000 n \n"%len(pdf)
        pdf+=b"%d 0 obj\n"%n+obj+b"\nendobj\n"
    total=len(objects)+1
    return pdf+b"xref\n0 %d\n"%total+index+b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"%(total,len(pdf))


class Client:
    def __init__(self,port):
        self.port=port
        self.origin=f"http://127.0.0.1:{port}"
        page=self.request("/").decode()
        self.token=re.search(r'name="desk-token" content="([A-Za-z0-9_-]+)"',page)[1]

    def request(self,path,method="GET",body=None,headers=None,status=200):
        with contextlib.closing(http.client.HTTPConnection("127.0.0.1",self.port,timeout=30)) as conn:
            conn.request(method,path,body,headers or {})
            response=conn.getresponse()
            buf=response.read()
            if response.status!=status:
                raise AssertionError(f"{method} {path} HTTP {response.status}，预期 {status}")
            return gzip.decompress(buf) if response.getheader("Content-Encoding")=="gzip" else buf

    def get(self,path):
        return json.loads(self.request("/api/"+path))

    def post(self,path,obj,status=200,headers=None):
        hdr={"Origin":self.origin,"X-Desk-Token":self.token,"Content-Type":"application/json",**(headers or {})}
        if isinstance(obj,bytes):
            hdr.update({"Content-Type":"application/pdf","X-File-Name":quote("自检文献.pdf")})
        else:
            obj=json.dumps(obj).encode()
        return json.loads(self.request("/api/"+path,"POST",obj,hdr,status))

    def ask(self,query,scope="all",kind="all"):
        return self.post("ask",dict(query=query,scope=scope,kind=kind))

    def completed(self,job):
        limit=time.monotonic()+100
        while time.monotonic()<limit:
            row=next(r for r in self.get("jobs") if r["id"]==job["id"])
            if row["status"] not in ("queued","parse","vector"):
                return row
            time.sleep(.25)
        raise AssertionError("自检任务超时")


@contextlib.contextmanager
def running(root,folder):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    cmd=[sys.executable,"-I","-B","-X","utf8",str(HERE/"server.py"),"--root",str(root),
         "--port",str(port),"--test-store",str(folder)]
    proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                          creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    api=None
    try:
        # Only proceed after our own instance reports readiness.
        line=proc.stdout.readline().decode("utf8","replace")
        if "工作台已就绪" not in line or str(port) not in line:
            raise RuntimeError((line+proc.stdout.read().decode("utf8","replace"))[-450:])
        api=Client(port)
        yield api
    finally:
        try:
            if api is not None:
                api.post("stop",{"stop":True})
            proc.wait(timeout=35)
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)
            proc.stdout.close()
        if proc.returncode:
            raise RuntimeError("自检服务未正常退出")


def signatures(root):
    data=root/"写作库数据"
    paths=[data/"文献索引.sqlite",data/"知识图谱"/"index.html",data/"千问向量"/"research.sqlite"]
    for sub in ("增强","关联"):
        marker=data/sub/"current"
        paths.extend([marker,marker.parent/marker.read_text("utf-8-sig").strip()/"manifest.json"])
    def digest(file):
        with file.open("rb") as src:
            return hashlib.file_digest(src,"sha256").hexdigest()
    return {str(p):digest(p) for p in paths if p.is_file()}


def check(root,folder):
    before=signatures(root)
    with running(root,folder) as api:
        state=api.get("state")
        n=state["sources"]
        assert n==len(state["papers"])==state["counts"]["papers"] and not state["stale"]
        assert not api.get("jobs")
        for p in state["papers"]:
            assert api.request("/pdf/"+p["id"],headers={"Range":"bytes=0-4"},status=206)==b"%PDF-"
        figures=api.get("figures")
        assert len(figures)==state["counts"]["figures"]+state["counts"]["tables"]
        assert all(t["pid"] in {d["id"] for d in state["papers"]} for t in figures)
        print("通过 · 实刊、原件、图表",n,len(figures))
        assert api.request("/landscape.png").startswith(b"\x89PNG\r\n\x1a\n")
        assert len(state["similar"])==state["counts"]["similar"]
        for variant in ("small","large"):
            path="/page/R23/14/"+variant+".jpg"
            preview=api.request(path)
            assert preview.startswith(b"\xff\xd8") and preview.endswith(b"\xff\xd9")
            assert preview==api.request(path)
        for path in ("/page/R23/17/small.jpg","/page/R23/0/small.jpg","/page/R23/1/other.jpg"):
            api.request(path,status=404)
        print("通过 · 首页插画、近邻、两种原页尺寸、重复读取与页码边界")
        api.request("/server.py",status=404)
        api.request("/api/state",headers={"Host":"example.invalid"},status=403)
        api.request("/api/state",headers={"Sec-Fetch-Site":"cross-site"},status=403)
        api.post("ask",{"query":"R23"},403,{"X-Desk-Token":"wrong"})
        api.post("ask",{"query":"R23"},403,{"Origin":"https://example.invalid"})
        api.post("edit",dict(pid="R23",rev=0,patch={"title":"test"}),400)
        api.post("upload",b"not a PDF",400)
        api.post("ask",{"query":"test","scope":[]},400)
        print("通过 · 访问边界、输入格式与实刊写保护")
        answer=api.ask("R23 表8")
        assert answer["hits"][0]["uid"]=="C25" and {int(x["page"]) for x in answer["hits"]}>={13,14}
        assert api.ask("C24")["relation"]=="冲突"
        assert api.ask("这个实验有哪些比较？")["mode"]=="empty"
        assert api.ask("表8有何发现")["mode"]=="empty"
        assert api.ask("R23 第17页")["mode"]=="empty"
        assert api.ask("R23 第13页")["hits"][0]["page"]==13
        assert api.ask("R23 摘要")["hits"][0]["label"]=="原文 · 摘要"
        assert api.ask("消融实验怎么写？")["kind"]=="note"
        assert api.ask("R23-089")["hits"][0]["uid"]=="R23-089"
        assert api.ask("深海珊瑚礁钙化与海水酸碱度")["mode"]=="empty"
        print("通过 · 编号、章节、页码、冲突、写法、模糊问题与库外问题")

        sample1=sample("DewProbe reported 87 samples on day four and 62 on day five.")
        sample2=sample("MapleRuler records the size and weight of leaves for comparison.")
        first=api.post("upload",sample1,202)
        assert api.post("upload",sample1,202)["status"]=="duplicate"
        second=api.post("upload",sample2,202)
        invalid=api.post("upload",b"%PDF-1.6\nbroken",202)
        done=api.completed(first)
        assert done["status"]=="done" and api.completed(second)["status"]=="done"
        assert api.completed(invalid)["status"]=="failed"
        pid=done["pid"]
        assert api.request("/pdf/"+pid)==sample1
        assert api.request("/page/"+pid+"/2/large.jpg").startswith(b"\xff\xd8")
        assert api.get("state")["counts"]["papers"]==n+2
        assert api.ask("DewProbe","private")["hits"][0]["page"]==2
        assert api.ask("DewProbe","journal")["mode"]=="empty"
        print("通过 · 两篇同名文件、内容去重、损坏 PDF 与个人原句定位")
        def edit(rev,patch,status=200):
            return api.post("edit",{"pid":pid,"rev":rev,"patch":patch},status)
        attrs={"title":"玻璃温室 <b>文字</b>","author":"自检","year":"2026","tags":["测量","测量"],
               "starred":True,"note":"第二页有完整数据","reading":"在读"}
        saved=edit(0,attrs)
        assert saved["tags"]==["测量"] and saved["rev"]==1
        edit(0,{"note":"旧版本"},409)
        assert api.ask("DewProbe","starred")["hits"][0]["pid"]==pid
        graph=api.request("/graph",headers={"Accept-Encoding":"gzip"}).decode()
        assert pid in graph and "<b>文字</b>" not in graph and r"\u003cb\u003e文字" in graph
        assert 'data-dimension="3"' in graph
        edit(1,{"archived":True})
        assert api.ask("DewProbe")["mode"]=="empty"
        assert pid.encode() not in api.request("/graph")
        assert api.request("/pdf/"+pid)==sample1
        edit(2,{"archived":False})
        print("通过 · 阅读记录、版本冲突、图谱、归档与恢复")
    with running(root,folder) as api:
        saved=api.get("paper/"+pid)["paper"]
        assert saved["rev"]==3 and saved["reading"]=="在读" and saved["note"]==attrs["note"]
        assert api.ask("DewProbe","private")["hits"][0]["pid"]==pid
        assert api.post("upload",sample1,202)["pid"]==pid
    with contextlib.closing(sqlite3.connect((folder/"personal.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)
        assert db.execute("SELECT count(*) FROM papers").fetchone()==(2,)
        assert db.execute("SELECT count(*) FROM parts WHERE length(embedding)=3072").fetchone()==(4,)
    assert not list((folder/"inbox").iterdir())
    assert before==signatures(root)
    print("通过 · 重启持久化、向量、SQLite 完整性、索引和原图谱摘要")


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("自检请勿使用 -O")
    arg=argparse.ArgumentParser()
    arg.add_argument("--root",type=Path,default=HERE.parent)
    options=arg.parse_args()
    with tempfile.TemporaryDirectory(prefix="journal-bench-test-") as tmp:
        check(options.root.resolve(),Path(tmp).resolve()/"isolated")
    print("验收通过 · 临时文库已关闭并清理")
