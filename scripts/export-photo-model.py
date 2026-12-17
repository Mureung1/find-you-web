"""Export the pinned OpenCLIP ViT-B/32 vision tower for single-image WASM inference."""
from pathlib import Path
import argparse
import hashlib
import json

import numpy as np
from onnx import TensorProto as T, helper, numpy_helper, checker
from safetensors import safe_open


def export(weights: Path, destination: Path):
    tensors = safe_open(weights, framework="numpy")
    nodes, constants = [], []

    def weight(key):
        return tensors.get_tensor("visual." + key)

    def const(array):
        name = f"c{len(constants)}"
        constants.append(numpy_helper.from_array(np.asarray(array), name))
        return name

    def op(kind, *inputs, outputs=1, **attrs):
        names = [f"n{len(nodes)}_{i}" for i in range(outputs)]
        nodes.append(helper.make_node(kind, inputs, names, **attrs))
        return names[0] if outputs == 1 else names

    def reshape(x, *shape):
        return op("Reshape", x, const(np.array(shape, dtype=np.int64)))

    def norm(x, key):
        return op("LayerNormalization", x, const(weight(key + ".weight")),
                  const(weight(key + ".bias")), epsilon=1e-5)

    def matmul(x, matrix):
        # Per-output-channel signed weights, dynamically quantized input activations.
        scale = np.maximum(np.abs(matrix).max(axis=0) / 127, np.float32(1e-10))
        quantized = np.round(matrix / scale).astype(np.int8)
        data, factor, zero = op("DynamicQuantizeLinear", x, outputs=3)
        product = op("MatMulInteger", data, const(quantized), zero, const(np.int8(0)))
        return op("Mul", op("Cast", product, to=T.FLOAT), op("Mul", factor, const(scale)))

    def linear(x, key, sep="."):
        return op("Add", matmul(x, weight(key + sep + "weight").T), const(weight(key + sep + "bias")))

    # Non-overlapping 32x32 patches in CHW order, equivalent to stride-32 convolution.
    patches = op("Transpose", reshape("pixels", 3, 7, 32, 7, 32), perm=[1, 3, 0, 2, 4])
    tokens = matmul(reshape(patches, 49, 3072), weight("conv1.weight").reshape(768, 3072).T)
    x = op("Concat", const(weight("class_embedding")[None]), tokens, axis=0)
    x = norm(op("Add", x, const(weight("positional_embedding"))), "ln_pre")
    for i in range(12):
        base = f"transformer.resblocks.{i}."
        qkv = linear(norm(x, base + "ln_1"), base + "attn.in_proj", "_")
        qkv = op("Transpose", reshape(qkv, 50, 3, 12, 64), perm=[1, 2, 0, 3])
        q, k, v = [op("Gather", qkv, const(np.int64(j)), axis=0) for j in range(3)]
        dots = op("MatMul", op("Mul", q, const(np.float32(0.125))), op("Transpose", k, perm=[0, 2, 1]))
        attention = op("MatMul", op("Softmax", dots, axis=-1), v)
        merged = reshape(op("Transpose", attention, perm=[1, 0, 2]), 50, 768)
        x = op("Add", x, linear(merged, base + "attn.out_proj"))
        h = linear(norm(x, base + "ln_2"), base + "mlp.c_fc")
        gelu = op("Mul", op("Mul", h, const(np.float32(0.5))),
                  op("Add", const(np.float32(1)), op("Erf", op("Mul", h, const(np.float32(2 ** -0.5))))))
        x = op("Add", x, linear(gelu, base + "mlp.c_proj"))
    cls = norm(op("Gather", x, const(np.array([0], np.int64)), axis=0), "ln_post")
    embedding = matmul(cls, weight("proj"))
    nodes.append(helper.make_node("LpNormalization", [embedding], ["embedding"], axis=1, p=2))
    graph = helper.make_graph(nodes, "OpenCLIP-ViT-B-32-INT8",
                              [helper.make_tensor_value_info("pixels", T.FLOAT, [1, 3, 224, 224])],
                              [helper.make_tensor_value_info("embedding", T.FLOAT, [1, 512])], constants)
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)], ir_version=9)
    checker.check_model(model)
    data = model.SerializeToString()
    destination.mkdir(parents=True, exist_ok=True)
    size = 8 * 1024 * 1024
    for n, start in enumerate(range(0, len(data), size)):
        (destination / f"vision-{n}.bin").write_bytes(data[start:start + size])
    print(json.dumps(dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("weights", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    export(args.weights, args.destination)
