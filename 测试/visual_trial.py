"""CPU-only diagram retrieval. Evaluation uses the same verified pool in all three arms."""

import json
import os

import numpy as np
from PIL import Image, ImageOps

from corpus import sha
from supplement import active, batch_path, file_in, encode
from figures import figures
from casebook import plot_query
from plot_rank import rank_plots, key

MODEL_SHA = "583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299"
MODEL_URL = (
    "https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/"
    "6ef1ebc8b0766a7a8d11b146462c99cdf74dd22d/onnx/vision_model_quantized.onnx"
)
SPEC = "clip-vit-b32-q8-fit-224-white-v1"
MEAN = np.array([0.48145466, 0.4578275, 0.40821073], np.float32)
STD = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)


def load_model(path):
    if sha(path) != MODEL_SHA:
        raise ValueError("视觉模型指纹不符")
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = min(4, os.cpu_count() or 1)
    options.inter_op_num_threads = 1
    return ort.InferenceSession(str(path), sess_options=options, providers=["CPUExecutionProvider"])


def pixels(path):
    # Preserve full axes and labels. No centre crop, external fetch, temp image or prompt log.
    with Image.open(path) as src:
        if (
            src.format not in ("JPEG", "PNG", "WEBP")
            or src.width * src.height > 25000000
            or getattr(src, "n_frames", 1) != 1
        ):
            raise ValueError("仅支持单帧 PNG、JPEG 或 WebP 草图，限 2500 万像素")
        s = ImageOps.exif_transpose(src).convert("RGBA")
        base = Image.new("RGB", s.size, "white")
        base.paste(s, mask=s.getchannel("A"))
        im = ImageOps.pad(base, (224, 224), method=Image.Resampling.BICUBIC, color="white")
        a = np.asarray(im, dtype=np.float32) / 255
        return np.ascontiguousarray(((a - MEAN) / STD).transpose(2, 0, 1)[None])


def embedding(model, path):
    x = model.run(["image_embeds"], {"pixel_values": pixels(path)})[0]
    length = np.linalg.norm(x)
    if x.shape != (1, 512) or not np.isfinite(length) or length <= 0:
        raise ValueError("异常视觉向量")
    return (x[0] / length).astype("float32")


def build_vectors(lib, model, dest):
    pack, batch = active(lib)
    if not pack or not pack["plates"]:
        raise ValueError("当前批次没有已核预览")
    rows = []
    vecs = []
    for plate in pack["plates"]:
        for piece in plate["parts"]:
            path = file_in(batch_path(lib, batch), piece["path"])
            if sha(path) != piece["file_sha"]:
                raise ValueError("分片校验失败")
            rows.append([plate["paper"], plate["number"], piece["order"], piece["file_sha"]])
            vecs.append(embedding(model, path))
    dest.mkdir(parents=True, exist_ok=True)
    binary = dest / "images.npy"
    with binary.open("xb") as f:
        np.save(f, np.stack(vecs), allow_pickle=False)
    metadata = dict(rows=rows, batch=batch, model=MODEL_SHA, spec=SPEC, sha=sha(binary))
    with (dest / "index.json").open("xb") as f:
        f.write(encode(metadata))
    return metadata


def verify_vectors(lib, dest):
    pack, batch = active(lib)
    if not pack:
        raise ValueError("未启用已核图例")
    info = json.loads((dest / "index.json").read_text("utf8"))
    binary = dest / "images.npy"
    rows = [
        [p["paper"], p["number"], s["order"], s["file_sha"]] for p in pack["plates"] for s in p["parts"]
    ]
    if (
        info["batch"] != batch
        or info["model"] != MODEL_SHA
        or info["spec"] != SPEC
        or info["rows"] != rows
        or sha(binary) != info["sha"]
    ):
        raise ValueError("视觉索引不符合本批次或模型")
    mat = np.load(binary, allow_pickle=False)
    if mat.shape != (len(rows), 512) or mat.dtype != np.float32 or not np.isfinite(mat).all():
        raise ValueError("视觉索引维度或数据异常")
    return rows, mat


def arms(lib, model, index, q, sketch):
    rows, mat = verify_vectors(lib, index)
    lookup = {key(x): x for x in figures(lib, top=100000, previews=False)["结果"]}
    pool = {(p, n): lookup[p, n] for p, n, _, _ in rows if (p, n) in lookup}
    if len(set((x[0], x[1]) for x in rows)) != len(pool):
        raise ValueError("试验图池不完整")
    terms = plot_query(q)
    textual = rank_plots(lib, list(pool.values()), q, *terms)[0] if q.strip() else []
    text_rank = {key(h): i for i, h in enumerate(textual, 1)}
    scores = {}
    for (p, n, _, _), value in zip(rows, mat @ embedding(model, sketch)):
        scores[p, n] = max(float(value), scores.get((p, n), -2))
    ranked = sorted(pool, key=lambda k: (-scores[k], k))
    visual = {k: i for i, k in enumerate(ranked, 1)}

    def joint(k):
        # An absent textual hit contributes zero. Never dot text against CLIP vectors.
        return 1 / (5 + visual[k]) + (1 / (5 + text_rank[k]) if k in text_rank else 0)

    combined = sorted(pool, key=lambda k: (-joint(k), visual[k], k))
    return {"文字": list(text_rank)[:3], "草图": ranked[:3], "联合": combined[:3]}, pool
