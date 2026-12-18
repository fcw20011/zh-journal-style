"""Pinned BGE ONNX CPU encoder. Vectors never leave this machine."""
import hashlib
import os
import sqlite3

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("OMP_NUM_THREADS", "2")
import numpy as np
from model_files import REV, FILES, MODEL, check

DIMS = 768
MAX = 256
PROMPT = "为这个句子生成表示以用于检索相关文章："
SCHEMA = f"{REV}-cls-{MAX}-v1"


class Encoder:
    def __init__(self, root):
        from tokenizers import Tokenizer
        import onnxruntime as ort
        folder = root / "模型" / "bge-base-zh-v1.5"
        for name in FILES:
            check(folder / name, name)
        self.tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=MAX)
        self.tokenizer.no_padding()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = min(4, os.cpu_count() or 1)
        opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(folder / MODEL), sess_options=opts,
                                            providers=["CPUExecutionProvider"])
        self.names = [v.name for v in self.session.get_inputs()]
        self.output = self.session.get_outputs()[0].name

    def encode(self, texts):
        ids = [x.ids for x in self.tokenizer.encode_batch(texts)]
        n = max(map(len, ids))
        padded = np.array([row+[0]*(n-len(row)) for row in ids], dtype=np.int64)
        tensors = {"input_ids": padded, "attention_mask": (padded != 0).astype(np.int64),
                   "token_type_ids": np.zeros_like(padded)}
        result, = self.session.run([self.output], {n: tensors[n] for n in self.names})
        v = result[:, 0, :] if result.ndim == 3 else result
        lengths = np.linalg.norm(v, axis=1, keepdims=True)
        if v.shape != (len(ids), DIMS) or not np.isfinite(lengths).all() or (lengths <= 0).any():
            raise RuntimeError("模型输出异常")
        return np.ascontiguousarray(v/lengths, dtype="float32")

    def query(self, text):
        return self.encode([PROMPT + text])


def embed(root, units):
    sentences = sorted({e[k] for e in units for k in ("text", "logic")}, key=lambda s: (len(s), s))
    folder = root / ".runtime"
    folder.mkdir(exist_ok=True)
    cache = sqlite3.connect(folder / "embeddings.sqlite")
    cache.execute("CREATE TABLE IF NOT EXISTS embeddings(key TEXT PRIMARY KEY, vec BLOB)")
    values = {}
    keys = {s: hashlib.sha256((SCHEMA+s).encode()).hexdigest() for s in sentences}
    try:
        for s in sentences:
            row = cache.execute("SELECT vec FROM embeddings WHERE key=?", (keys[s],)).fetchone()
            if row:
                values[s] = np.frombuffer(row[0], dtype=np.float32)
        pending = [s for s in sentences if s not in values]
        print(f"语义文本 {len(sentences)} 条，命中缓存 {len(values)} 条，需编码 {len(pending)} 条。", flush=True)
        if pending:
            model = Encoder(root)
            for i in range(0, len(pending), 8):
                batch = pending[i:i+8]
                for s, vector in zip(batch, model.encode(batch)):
                    cache.execute("INSERT OR REPLACE INTO embeddings VALUES (?, ?)", (keys[s], vector.tobytes()))
                    values[s] = vector
                if i % 80 == 0 or i+8 >= len(pending):
                    cache.commit()
                if i % 400 == 0 or i+8 >= len(pending):
                    print("编码进度", min(i+8, len(pending)), "/", len(pending), flush=True)
    finally:
        cache.close()
    arrays = {k: np.vstack([values[r[k]] for r in units]) for k in ("text", "logic")}
    for mat in arrays.values():
        if mat.shape != (len(units), DIMS) or not np.allclose(np.linalg.norm(mat, axis=1), 1, atol=1e-5):
            raise ValueError("向量缓存需重新生成")
    return arrays
