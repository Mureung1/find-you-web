"""Rebuild the public search index offline from the approved gallery thumbnails."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
MODEL_SHA256 = "a588122b05fd46e9226f1b81bc9d15b05110621137317304ae0cedfd1c308c29"


def encoder(model_dir):
    model = b"".join((model_dir / f"vision-{i}.bin").read_bytes() for i in range(11))
    if sha256(model).hexdigest() != MODEL_SHA256:
        raise ValueError("Expected the same OpenCLIP INT8 model as photo-worker-v1.mjs")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    return ort.InferenceSession(model, options, providers=["CPUExecutionProvider"])


def signature(session, path):
    with Image.open(path) as image:
        side = max(image.size)
        square = Image.new("RGB", (side, side), "white")
        square.paste(image, ((side - image.width) // 2, (side - image.height) // 2))
    pixels = square.resize((224, 224), Image.Resampling.BICUBIC)
    rgb = np.asarray(pixels) / 255
    normalized = (rgb - [.48145466, .4578275, .40821073]) / [.26862954, .26130258, .27577711]
    tensor = normalized.transpose(2, 0, 1)[None].astype("float32")
    vector = session.run(["embedding"], {"pixels": tensor})[0][0]
    if vector.shape != (512,) or not np.isclose(np.linalg.norm(vector), 1, atol=.001):
        raise ValueError(f"Invalid embedding for {path.name}")
    # Use a lower percentile in the center to reduce the impact of bright backgrounds.
    center = np.asarray(pixels, dtype=np.int32)[45:179, 45:179]
    luma = (center @ [77, 150, 29]) >> 8
    shade = int(np.sort(luma, axis=None)[luma.size // 5])
    samples = np.asarray(pixels.resize((10, 10))).reshape(-1, 3) >> 6
    colors = np.bincount(samples @ [16, 4, 1], minlength=64)
    return {"vector": np.rint(vector * 100000).astype(int).tolist(), "colors": colors.tolist(), "shade": shade}


def build(model_dir):
    session = encoder(model_dir)
    posts = json.loads((ROOT / "backend/fixtures/photo-gallery.json").read_text("utf-8"))
    photos = ROOT / "public/images/photo-examples"
    excluded = ROOT / "public/images/test-headphones.jpg"
    seen = {sha256(excluded.read_bytes()).digest()}
    index = {}
    for post in posts:
        key = post["id"]
        path = photos / f"{key}.jpg"
        digest = sha256(path.read_bytes()).digest()
        if digest in seen or key in index:
            raise ValueError(f"Duplicate or reserved photo: {key}")
        seen.add(digest)
        index[key] = signature(session, path)
    target = ROOT / "src/lib/photo-signatures.json"
    target.write_text(json.dumps(index, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Indexed {len(index)} photos, {target.stat().st_size} bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model_dir", type=Path)
    build(parser.parse_args().model_dir)
