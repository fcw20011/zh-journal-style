"""Explicitly fetch public model files only. No corpus or draft is read here."""
import argparse
import hashlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import sleep
from urllib.request import Request, urlopen

REV = "71e50dc531959f9e04ebf190ea25b00261a0a186"
BASE = "https://huggingface.co/Xenova/bge-base-zh-v1.5/resolve/" + REV + "/"
MODEL = "model_quantized.onnx"
FILES = {MODEL: (102868746, "b665f3bba56c3119bc76ba131ebcc544d720a7408cb11581bdf354aaa0198d43"),
         "tokenizer.json": (439124, "7dfbf1966ebf99d471c3796e9b457329d2b2182b817e144f1e904b957745c839")}


def check(path, name):
    size, digest = FILES[name]
    with path.open("rb") as f:
        if path.stat().st_size != size or hashlib.file_digest(f, "sha256").hexdigest() != digest:
            raise ValueError(f"文件长度或 SHA256 校验失败，未使用 {path}")


def fetch(root):
    folder = root / "模型" / "bge-base-zh-v1.5"
    folder.mkdir(parents=True, exist_ok=True)
    chunks = root / ".runtime" / "chunks"
    chunks.mkdir(parents=True, exist_ok=True)
    step = 4 * 1024 * 1024
    for name, (size, _) in FILES.items():
        path = folder / name
        if path.exists():
            check(path, name)
            continue
        url = BASE + ("onnx/" if name == MODEL else "") + name

        def part(i):
            local = chunks / (f"{i:02d}" if name == MODEL else "vocab")
            start, end = i * step, min(size, (i + 1) * step)
            for attempt in range(5):
                offset = local.stat().st_size if local.exists() else 0
                if offset == end - start:
                    return local
                if offset > end - start:
                    raise ValueError(f"无效的分块 {local}")
                try:
                    r = Request(url + "?download=true", headers={"Range": f"bytes={start+offset}-{end-1}"})
                    with urlopen(r, timeout=120) as result:
                        if result.headers.get("Content-Range") != f"bytes {start+offset}-{end-1}/{size}":
                            if not (result.status == 200 and not start and not offset and end == size):
                                raise ValueError(f"服务器未返回指定字节范围 {i}")
                        with local.open("ab") as out:
                            while data := result.read(65536):
                                out.write(data)
                    if local.stat().st_size == end - start:
                        print(f"已核对 {name} 分块 {i+1}", flush=True)
                        return local
                except (OSError, ValueError) as e:
                    print(f"分块 {i+1} 需重试 {type(e).__name__}: {e}", flush=True)
                sleep(2 ** attempt)
            raise RuntimeError(f"未完成分块 {i+1}")

        temp = path.with_suffix(".assembling")
        with ThreadPoolExecutor(max_workers=6) as pool, temp.open("wb") as output:
            for chunk in pool.map(part, range((size + step - 1) // step)):
                output.write(chunk.read_bytes())
        check(temp, name)
        temp.replace(path)
        print("SHA256 通过", name, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    fetch(parser.parse_args().root)
