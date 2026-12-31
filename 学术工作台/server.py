"""Loopback web server for the journal workbench. Only document IDs resolve to files."""
import argparse
from collections import OrderedDict
import contextlib
import gzip
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import threading
from urllib.parse import urlsplit,unquote
import webbrowser

HERE=Path(__file__).resolve().parent
DEFAULT_PORT=8765
ID="journal-workbench/1"
os.environ.setdefault("OMP_NUM_THREADS","1")
os.environ.setdefault("OPENBLAS_NUM_THREADS","1")
os.environ["HF_HUB_OFFLINE"]="1"
os.environ["TRANSFORMERS_OFFLINE"]="1"
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
STATIC={"app.js":"text/javascript; charset=utf-8","app.css":"text/css; charset=utf-8",
        "mark.svg":"image/svg+xml","landscape.png":"image/png"}
PID=re.compile(r"[PRU][0-9a-zA-Z_-]{1,42}$")
PAGE=re.compile(r"/page/([PRU][0-9a-zA-Z_-]{1,42})/([1-9][0-9]{0,3})/(small|large)\.jpg$")


class PageCache:
    """Bounded memory only. Always check the current file before serving a preview."""
    def __init__(self):
        self.lock=threading.Lock()
        self.slots=threading.BoundedSemaphore(2)
        self.items=OrderedDict()
        self.total=0

    def fetch(self,store,pid,number,size):
        filename=store.get_pdf(pid)
        if number>int(store.detail(pid)["paper"]["pages"]):
            raise KeyError
        key=(pid,filename.stat().st_mtime_ns,number,size)
        with self.slots:
            with self.lock:
                if key in self.items:
                    self.items.move_to_end(key)
                    return self.items[key]
            try:
                job=subprocess.run([sys.executable,"-I","-B","-X","utf8",str(HERE/"render_page.py"),
                    str(filename),str(number),"296" if size=="small" else "1550"],
                    stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=12,cwd=HERE,
                    creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),
                    env={k:v for k,v in os.environ.items() if k.upper() in
                        ("SYSTEMROOT","WINDIR","LOCALAPPDATA","PATH","TEMP","TMP","LANG","HOME","USERPROFILE")})
            except (subprocess.TimeoutExpired,OSError):
                raise KeyError from None
            image=job.stdout
            if job.returncode or not image.startswith(b"\xff\xd8") or len(image)>6*1024*1024:
                raise KeyError
            with self.lock:
                if key not in self.items:
                    self.items[key]=image
                    self.total+=len(image)
                    while self.total>24*1024*1024 or len(self.items)>320:
                        self.total-=len(self.items.popitem(last=False)[1])
                return image


@contextlib.contextmanager
def exclusive_store(folder):
    folder.mkdir(parents=True,exist_ok=True)
    lease=folder/"session.lock"
    if lease.is_symlink():
        raise SystemExit("存储目录异常")
    with lease.open("a+b") as file:
        if file.tell()==0:
            file.write(b"\0");file.flush()
        file.seek(0)
        try:
            if os.name=="nt":
                import msvcrt
                msvcrt.locking(file.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(file,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            raise SystemExit("该个人文库已由另一个工作台使用，请先停止原服务。") from None
        yield


def startup_check(host,port):
    client=http.client.HTTPConnection(host,port,timeout=.9)
    try:
        client.request("GET","/ping")
        answer=client.getresponse()
        return answer.status==200 and answer.read(64)==ID.encode()
    except (OSError,http.client.HTTPException):
        return False
    finally:
        client.close()


class Desk(ThreadingHTTPServer):
    allow_reuse_address=(os.name!="nt")
    daemon_threads=True
    request_queue_size=24
    def __init__(self,port,root,store):
        super().__init__(("127.0.0.1",port),Handler)
        self.port=self.server_address[1]
        self.url=f"http://127.0.0.1:{self.port}"
        self.token=secrets.token_urlsafe(32)
        self.uploads=threading.BoundedSemaphore(2)
        self.previews=PageCache()
        self.static={}
        for name,mime in STATIC.items():
            self.static["/"+name]=((HERE/name).read_bytes(),mime)
        self.static["/"]=((HERE/"index.html").read_text("utf8").replace("__WRITE_TOKEN__",self.token).encode("utf8"),
                          "text/html; charset=utf-8")
        self.store=store
        self.root=root

    def handle_error(self,request,client_address):
        # No query strings, PDF content or absolute paths in the logs.
        if not isinstance(sys.exception(),(ConnectionError,TimeoutError)):
            print("请求中断",type(sys.exception()).__name__,flush=True)


class Handler(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.1"
    server_version="JournalDesk"
    sys_version=""

    def setup(self):
        super().setup()
        self.connection.settimeout(30)

    def log_message(self,*args):
        pass

    def headers_for(self,status,mime,n,extra):
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(n))
        self.send_header("Cache-Control","private, no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Cross-Origin-Resource-Policy","same-origin")
        self.send_header("X-Frame-Options","SAMEORIGIN")
        self.send_header("Permissions-Policy","camera=(), microphone=(), geolocation=()")
        if mime.startswith("text/html"):
            scripts="'unsafe-inline'" if self.route=="/graph" else "'self'"
            connect="'none'" if self.route=="/graph" else "'self'"
            self.send_header("Content-Security-Policy",
             f"default-src 'none'; script-src {scripts}; style-src 'self' 'unsafe-inline'; "
             f"img-src 'self' data:; connect-src {connect}; frame-src 'self'; frame-ancestors 'self'; "
             "base-uri 'none'; object-src 'none'; form-action 'self'; font-src 'self'")
        for k,v in extra.items():
            self.send_header(k,v)
        self.end_headers()

    def body(self,result,mime="application/json; charset=utf-8",status=200,extra=None,compress=False):
        data=result if isinstance(result,bytes) else (result if isinstance(result,str)
            else json.dumps(result,ensure_ascii=False,allow_nan=False,separators=(",",":"))).encode("utf8")
        attrs=dict(extra or {})
        if compress and self.gzip_ok and len(data)>1600:
            data=gzip.compress(data,compresslevel=5,mtime=0)
            attrs.update({"Content-Encoding":"gzip","Vary":"Accept-Encoding"})
        self.headers_for(status,mime,len(data),attrs)
        if self.command!="HEAD":
            self.wfile.write(data)

    def problem(self,status,msg):
        self.close_connection=True
        self.body(dict(error=msg),status=status,extra={"Connection":"close"})

    def file(self,path,mime,pid=None):
        size=path.stat().st_size
        start=0;end=size-1;status=200
        headers={"Accept-Ranges":"bytes"}
        if pid:
            headers["Content-Disposition"]='inline; filename="'+pid+'.pdf"'
        spec=self.headers.get("Range")
        if spec:
            match=re.fullmatch(r"bytes=(\d{0,18})-(\d{0,18})",spec)
            if not match or not any(match.groups()):
                return self.body(b"",mime,416,{"Content-Range":f"bytes */{size}"})
            a,b=match.groups()
            if not a:
                start=max(size-int(b),0)
            else:
                start=int(a)
                if b:
                    end=min(int(b),size-1)
            if start>end or start>=size:
                return self.body(b"",mime,416,{"Content-Range":f"bytes */{size}"})
            status=206
            headers["Content-Range"]=f"bytes {start}-{end}/{size}"
        with path.open("rb") as stream:
            left=end-start+1
            stream.seek(start)
            self.headers_for(status,mime,left,headers)
            if self.command!="HEAD":
                while left>0:
                    block=stream.read(min(left,128*1024))
                    if not block:
                        self.close_connection=True
                        return
                    self.wfile.write(block);left-=len(block)

    def handle_expect_100(self):
        self.send_error(417)
        return False

    def allowed(self):
        permitted={f"127.0.0.1:{self.server.port}",f"localhost:{self.server.port}"}
        host=self.headers.get("Host","")
        if len(self.headers.get_all("Host",[]))!=1 or host not in permitted:
            return False
        if self.headers.get("Sec-Fetch-Site","none") not in ("none","same-origin") and not (
                self.path=="/" and self.command=="GET" and self.headers.get("Sec-Fetch-Mode")=="navigate"):
            return False
        if self.command=="POST":
            if self.headers.get("Origin")!="http://"+host:
                return False
            token=self.headers.get("X-Desk-Token","")
            if not token.isascii() or not secrets.compare_digest(token,self.server.token):
                return False
        return True

    def dispatch(self):
        self.route=''
        self.gzip_ok=any(s.strip().lower()=='gzip' for s in self.headers.get("Accept-Encoding","").split(","))
        try:
            if not self.allowed():
                return self.problem(403,"仅允许本机工作台访问。若刚重启服务，请刷新页面")
            if not self.path.startswith("/") or self.path.startswith("//") or len(self.path)>1024:
                return self.problem(400,"无效路径")
            parts=urlsplit(self.path)
            self.route=parts.path
            self.mini=parts.query=="mini=1"
            if self.headers.get("Transfer-Encoding") is not None or len(self.headers.get_all("Content-Length",[]))>1:
                return self.problem(400,"请求格式有误")
            if self.command=="POST":
                return self.write_request()
            if int(self.headers.get("Content-Length","0")):
                return self.problem(400,"请求格式有误")
            return self.read_request()
        except (BrokenPipeError,ConnectionResetError,TimeoutError):
            self.close_connection=True
        except RevisionError as exc:
            self.problem(409,str(exc))
        except (ValueError,UnicodeError) as exc:
            if type(exc) is ValueError and str(exc) and not str(exc).isascii():
                self.problem(400,str(exc)[:140])
            else:
                self.problem(400,"参数格式不正确")
        except (KeyError,FileNotFoundError):
            self.problem(404,"没有找到这项资料")
        except Exception as exc:
            print("本地请求处理异常",self.route if self.route in ("/api/ask","/api/edit","/api/upload","/graph") else "",type(exc).__name__,flush=True)
            self.problem(500,"本地服务处理失败。请检查工作库与模型，或重启服务")

    do_GET=dispatch
    do_HEAD=dispatch
    do_POST=dispatch

    def read_request(self):
        name=self.route;lib=self.server.store
        if name in self.server.static:
            return self.body(*self.server.static[name],compress=name!="/landscape.png")
        if name=="/ping":
            return self.body(ID,"text/plain; charset=utf-8")
        if name=="/api/state":
            return self.body(lib.state(),compress=True)
        if name=="/api/jobs":
            return self.body(lib.jobs(),compress=True)
        if name=="/api/figures":
            return self.body(lib.base.figures(),compress=True)
        if name=="/graph":
            content=lib.graph(self.mini,self.gzip_ok)
            return self.body(content,"text/html; charset=utf-8",extra={"Content-Encoding":"gzip","Vary":"Accept-Encoding"} if self.gzip_ok else {})
        if name.startswith("/api/paper/") and PID.fullmatch(name[11:]):
            return self.body(lib.detail(name[11:]),compress=True)
        if name.startswith("/pdf/") and PID.fullmatch(name[5:]):
            return self.file(lib.get_pdf(name[5:]),"application/pdf",name[5:])
        match=PAGE.fullmatch(name)
        if match:
            picture=self.server.previews.fetch(lib,match[1],int(match[2]),match[3])
            return self.body(picture,"image/jpeg")
        if name.startswith("/image/") and re.fullmatch("[0-9a-f]{22}",name[7:]):
            path=lib.base.thumbs[name[7:]]
            if path.resolve()!=path:
                raise KeyError
            return self.file(path,mimetypes.guess_type(path.name)[0] or "image/png")
        raise KeyError

    def write_request(self):
        name=self.route;lib=self.server.store
        n=int(self.headers.get("Content-Length","-1"))
        if n<0 or n>(MAX_FILE if name=="/api/upload" else 64000):
            return self.problem(413,"文件太大或缺少长度，单个 PDF 最大为 48 MB")
        mime=self.headers.get_content_type()
        if name=="/api/upload":
            if mime!="application/pdf":
                return self.problem(415,"请选择 PDF 文件")
            if not self.server.uploads.acquire(blocking=False):
                return self.problem(429,"当前上传较多，请稍后再试")
            try:
                filename=unquote(self.headers.get("X-File-Name",""),errors="strict")
                data=self.rfile.read(n)
                if len(data)!=n:
                    return self.problem(400,"文件未完整接收")
                return self.body(lib.add(filename,data),status=202)
            finally:
                self.server.uploads.release()
        if mime!="application/json":
            return self.problem(415,"需要 JSON 请求")
        obj=json.loads(self.rfile.read(n))
        if not isinstance(obj,dict):
            raise ValueError("参数格式错误")
        if name=="/api/ask":
            return self.body(lib.search(obj.get("query"),obj.get("scope","all"),obj.get("kind","all")),compress=True)
        if name=="/api/edit":
            pid=obj.get("pid","")
            if not isinstance(pid,str) or not PID.fullmatch(pid):
                raise ValueError("论文编号无效")
            return self.body(lib.edit(pid,obj.get("patch"),obj.get("rev")))
        if name=="/api/stop" and obj.get("stop") is True:
            self.body({"stopping":True})
            threading.Thread(target=self.server.shutdown,daemon=True).start()
            return
        raise KeyError


def main():
    global MAX_FILE,RevisionError
    p=argparse.ArgumentParser(description="本机学术工作台")
    p.add_argument("--root",type=Path,default=HERE.parent)
    p.add_argument("--port",type=int,default=DEFAULT_PORT)
    p.add_argument("--open",action="store_true",help="启动浏览器或打开已经运行的工作台")
    p.add_argument("--test-store",type=Path,help="独立验收目录，与正式个人文库分离")
    options=p.parse_args()
    if not 1024<=options.port<=65535:
        p.error("端口应在 1024 到 65535 之间")
    root=options.root.resolve()
    if not (root/"zh-journal-style"/"scripts"/"journal.py").is_file():
        p.error("找不到写作库。请把工作台保留在期刊写作库根目录或提供 --root")
    address=f"http://127.0.0.1:{options.port}/"
    if startup_check("127.0.0.1",options.port):
        print("工作台已启动",address,flush=True)
        if options.test_store:
            p.error("测试端口已在使用，请为隔离验收选择其他端口")
        if options.open:
            webbrowser.open(address)
        return
    sys.path.append(str(root/"zh-journal-style"/"scripts"))
    from shelf import MAX_FILE,RevisionError,Shelf
    folder=(options.test_store or (root/"写作库数据"/"个人文库")).absolute()
    if folder.resolve()!=folder or (options.test_store and folder.is_relative_to(root)):
        p.error("存储目录无效，独立验收目录应在写作库外")
    try:
        app=Desk(options.port,root,None)
    except OSError:
        p.error("端口已占用，请检查是否已经启动，或通过 --port 选择其他端口")
    with app,exclusive_store(folder):
        serve(app,root,folder,address,options.open,Shelf)


def serve(app,root,folder,address,open_browser,shelf_class):
    desk=app.store=shelf_class(root,folder)
    try:
        print("本地论文工作台已就绪",address,"仅本机可用。按 Ctrl+C 或在网页右上角菜单停止。",flush=True)
        if open_browser:
            webbrowser.open(address)
        with contextlib.suppress(KeyboardInterrupt):
            app.serve_forever(poll_interval=.25)
    finally:
        desk.close()


if __name__=="__main__":
    main()
