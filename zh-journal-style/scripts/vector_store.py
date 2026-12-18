"""Content-addressed embeddings. A search backend sees only eligible vectors."""
import hashlib
from itertools import batched
import faiss
import numpy as np

from vectors import DIMS, Encoder, SCHEMA


def key(text):
    return hashlib.sha256((SCHEMA + text).encode()).hexdigest()


def validate(matrix):
    if matrix.shape[1] != DIMS or not np.allclose(np.linalg.norm(matrix, axis=1), 1, atol=1e-5):
        raise ValueError("向量维度或归一化异常")


class ExactSearch:
    """Search in bounded blocks, keeping the global top unique vector IDs."""
    def nearest(self, blocks, query, limit):
        best = []
        for ids, matrix in blocks:
            index = faiss.IndexFlatIP(DIMS)
            index.add(matrix)
            scores, indices = index.search(query, min(len(ids), limit))
            best.extend((float(s), ids[i]) for s, i in zip(scores[0], indices[0]))
            best.sort(key=lambda hit: (-hit[0], hit[1]))
            del best[limit:]
        return [vid for _, vid in best]


class Vectors:
    def __init__(self, db, root, backend=None):
        self.db = db
        self.root = root
        self.backend = backend or ExactSearch()
        self._encoder = None
        self.encoded = 0

    @property
    def encoder(self):
        if self._encoder is None:
            self._encoder = Encoder(self.root)
        return self._encoder

    def intern(self, units, saved=None):
        """Resolve both columns together. Existing values never go through ONNX."""
        needed = {text: key(text) for u in units for text in (u["text"], u["logic"])}
        found = {}
        for keys in batched(needed.values(), 400):
            marks = ",".join("?" * len(keys))
            found.update(self.db.execute(f"SELECT digest,id FROM embeddings WHERE digest IN ({marks})", keys))
        missing = [s for s, k in needed.items() if k not in found]
        for batch in batched(missing, 8):
            mat = (np.stack([saved[s] for s in batch]) if saved is not None
                   else self.encoder.encode(list(batch)))
            validate(mat)
            if saved is None:
                self.encoded += len(batch)
            for text, row in zip(batch, mat):
                digest = needed[text]
                found[digest] = self.db.execute("INSERT INTO embeddings(digest,value) VALUES(?,?)",
                                                (digest, row.tobytes())).lastrowid
        return {text: found[digest] for text, digest in needed.items()}

    def blocks(self, statement, params):
        rows = self.db.execute(statement, params)
        while batch := rows.fetchmany(1024):
            ids, blobs = zip(*batch)
            mat = np.frombuffer(b"".join(blobs), dtype="float32").reshape(len(ids), DIMS)
            yield ids, mat

    def nearest(self, query, field, candidates, params, limit):
        if field not in ("content_id", "intent_id"):
            raise ValueError("未知向量列")
        sql = f"SELECT id,value FROM embeddings WHERE id IN (SELECT u.{field} {candidates}) ORDER BY id"
        return self.backend.nearest(self.blocks(sql, params), query, limit)
