"""Explicit, short-lived DashScope calls. No SDK, environment key or file fallback."""
import http.client
import json
import math
import re
import ssl
import sys
import time

import numpy as np

from vectors import DIMS

HOST = "cn-beijing.maas.qianwenaiapi.com"
EMBED_PATH = "/api/v1/services/embeddings/text-embedding/text-embedding"
RANK_PATH = "/api/v1/services/rerank/text-rerank/text-rerank"
MODEL = "qwen3.7-text-embedding"
RERANK = "qwen3.7-text-rerank"
TARGET = "zh-journal-style/DASHSCOPE_API_KEY"
BATCH = 20
INSTRUCTION = "Retrieve passages and writing guidance that address the research paper writing question."
LIMIT = 4 * 1024 * 1024


class CloudError(Exception):
    """Safe to display. Do not wrap API payloads, request headers or input texts."""


def credential():
    if sys.platform != "win32":
        raise CloudError("百炼调用需要本机 Windows 凭据。离线检索不需要密钥。")
    import ctypes as c
    from ctypes import wintypes as w

    class Credential(c.Structure):
        _fields_ = [
            ("flags", w.DWORD), ("kind", w.DWORD), ("target", w.LPWSTR),
            ("comment", w.LPWSTR), ("modified", w.FILETIME), ("size", w.DWORD),
            ("value", c.c_void_p), ("persist", w.DWORD), ("count", w.DWORD),
            ("attributes", c.c_void_p), ("alias", w.LPWSTR), ("user", w.LPWSTR),
        ]

    api = c.WinDLL("advapi32", use_last_error=True)
    ptr = c.POINTER(Credential)()
    api.CredReadW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, c.POINTER(type(ptr))]
    api.CredReadW.restype = w.BOOL
    api.CredFree.argtypes = [c.c_void_p]
    api.CredFree.restype = None
    if not api.CredReadW(TARGET, 1, 0, c.byref(ptr)):
        raise CloudError("未能读取 Windows 本机凭据 " + TARGET)
    try:
        item = ptr.contents
        if item.persist != 2 or not item.value or not 0 < item.size <= 2560:
            raise CloudError("需要仅在本机持久保存的 Windows 普通凭据。")
        try:
            key = c.string_at(item.value, item.size).decode("utf-16-le")
        except UnicodeError:
            raise CloudError("本机凭据编码不正确。") from None
        if not re.fullmatch(r"sk-[a-zA-Z0-9_.\-]+", key):
            raise CloudError("本机凭据格式不正确。")
        return key
    finally:
        api.CredFree(ptr)


def check_input(text):
    if not isinstance(text, str) or not text.strip() or len(text) > 8000:
        raise CloudError("仅接受非空短文本，每条限 8000 字符。")
    if re.search(r"(?i)sk-[a-z0-9_.\-]{12,}|authorization\s*:\s*bearer\b|-----BEGIN [^-\n]*PRIVATE KEY", text):
        raise CloudError("输入可能含凭据，已阻止发送。")
    if re.search(r"(?i)(?<![a-z0-9])[a-z]:[\\/]|file:///|/(?:home|Users)/[^/\s]+/", text):
        raise CloudError("输入包含本地路径，已阻止发送。请改用通用写作问题。")


def checked_rows(response, field, index, size):
    output = response.get("output")
    rows = output.get(field) if isinstance(output, dict) else None
    if not isinstance(rows, list) or len(rows) != size:
        raise CloudError("返回条数不匹配，未使用本批结果。")
    numbers = [row.get(index) if isinstance(row, dict) else None for row in rows]
    if any(type(i) is not int for i in numbers) or set(numbers) != set(range(size)):
        raise CloudError("返回序号有重复、缺失或越界，未使用本批结果。")
    return rows


class Client:
    def __init__(self):
        self._conn = None
        self.usage = {"向量请求": 0, "重排请求": 0, "向量Token": 0, "重排Token": 0}

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _post(self, path, body):
        # Pin the host and protocol. No redirects, user-supplied endpoints or request logging.
        if path not in (EMBED_PATH, RANK_PATH):
            raise CloudError("不支持该请求路径。")
        if self._conn is None:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            context.load_default_certs()
            self._conn = http.client.HTTPSConnection(HOST, timeout=40, context=context)
        if self._conn.sock is None:
            self._conn.connect()
        self._conn.request("POST", path, body=body,
                           headers={"Content-Type": "application/json",
                                    "Authorization": "Bearer " + credential()})
        response = self._conn.getresponse()
        return response.status, response.read(LIMIT + 1)

    def request(self, path, payload):
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        kind = "重排" if path == RANK_PATH else "向量"
        for attempt in range(3):
            try:
                self.usage[kind + "请求"] += 1
                status, raw = self._post(path, body)
            except (OSError, http.client.HTTPException) as exc:
                self.close()
                raise CloudError(f"{kind}连接失败（{type(exc).__name__}），请检查北京地域网络和证书。") from None
            if status in (429, 502, 503, 504) and attempt < 2:
                self.close()
                time.sleep(2 ** attempt)
                continue
            if status != 200:
                self.close()
                hint = {401: "请核对凭据和地域", 403: "请核对模型授权和 IP 白名单",
                        404: "请核对模型和接口", 429: "限流，请稍后重试"}.get(status, "未使用此批响应")
                raise CloudError(f"{kind}接口 HTTP {status}，{hint}。")
            if len(raw) > LIMIT:
                self.close()
                raise CloudError("接口返回超过大小限制。")
            try:
                result = json.loads(raw)
            except (ValueError, RecursionError):
                raise CloudError("云端响应不是有效 JSON。") from None
            if not isinstance(result, dict) or not isinstance(result.get("output"), dict):
                raise CloudError("云端未返回有效结果。")
            usage = result.get("usage")
            tokens = usage.get("total_tokens") if isinstance(usage, dict) else None
            if type(tokens) is int and tokens >= 0:
                self.usage[kind + "Token"] += tokens
            return result

    def embed(self, texts, *, query=False):
        if not 1 <= len(texts) <= BATCH:
            raise CloudError("向量化每批限 1 至 20 条。")
        for t in texts:
            check_input(t)
        params = {"dimension": DIMS, "output_type": "dense",
                  "text_type": "query" if query else "document"}
        if query:
            params["instruct"] = INSTRUCTION
        response = self.request(EMBED_PATH, {"model": MODEL, "input": {"texts": texts},
                                              "parameters": params})
        rows = checked_rows(response, "embeddings", "text_index", len(texts))
        matrix = np.empty((len(texts), DIMS), dtype=np.float32)
        for row in rows:
            vec = row.get("embedding")
            if (not isinstance(vec, list) or len(vec) != DIMS or
                    not all(type(x) in (float, int) and -1e20 < x < 1e20 for x in vec)):
                raise CloudError("向量维度或数值无效。")
            vector = np.asarray(vec, dtype=np.float64)
            length = np.linalg.norm(vector)
            if not math.isfinite(length) or length <= 0:
                raise CloudError("向量范数无效。")
            matrix[row["text_index"]] = vector / length
        return matrix

    def rank(self, query, documents):
        check_input(query)
        if not 1 <= len(documents) <= 20:
            raise CloudError("每次只重排 1 至 20 个候选。")
        for text in documents:
            check_input(text)
        params = {"top_n": len(documents), "return_documents": False, "instruct": INSTRUCTION}
        result = self.request(RANK_PATH, {"model": RERANK, "input": {"query": query, "documents": documents},
                                          "parameters": params})
        rows = checked_rows(result, "results", "index", len(documents))
        scores = [None] * len(documents)
        for row in rows:
            score = row.get("relevance_score")
            if type(score) not in (float, int) or not 0 <= score <= 1:
                raise CloudError("重排序得分无效。")
            scores[row["index"]] = score
        return scores


def probe(client, rerank=False):
    # Deliberately independent of the writing library, local paths and query history.
    q = "消融实验中有一组表现回落，正文应当如何交代？"
    samples = ["先报告总体趋势，再指出性能下降的组别和对照条件。", "浇水前先摸一摸花盆里的土。"]
    docs = client.embed(samples)
    query = client.embed([q], query=True)
    scores = (docs @ query[0]).tolist()
    report = {"模型": MODEL, "维度": DIMS, "向量首位符合示例": scores[0] > scores[1]}
    if rerank:
        ranks = client.rank(q, samples)
        report.update({"重排模型": RERANK, "重排首位符合示例": ranks[0] > ranks[1]})
    return {**report, "范围": "只发两条虚构样例和一条问题，未读取论文。", "用量": client.usage}
