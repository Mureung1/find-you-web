import { env, InferenceSession, Tensor } from "./vendor/ort-1.23.2.mjs";

const revision = "f97f2a1754e79359c08e675c408d101576c67866";
const sources = [
  "https://raw.githubusercontent.com/Mureung1/find-you-web/" + revision + "/",
  "https://cdn.jsdelivr.net/gh/Mureung1/find-you-web@" + revision + "/",
];
const length = 88700777;
const chunk = 8388608;
let session;

async function bytes(name, size, cache) {
  const key = sources[0] + name;
  const stored = await cache?.match(key).catch(() => undefined);
  if (stored) {
    const data = await stored.arrayBuffer();
    if (data.byteLength === size) return new Uint8Array(data);
  }
  for (const source of sources) {
    try {
      const response = await fetch(source + name, { credentials: "omit", signal: AbortSignal.timeout(30000) });
      if (!response.ok) continue;
      const data = await response.arrayBuffer();
      if (data.byteLength !== size) continue;
      await cache?.put(key, new Response(data)).catch(() => {});
      return new Uint8Array(data);
    } catch { /* Try the other host. */ }
  }
  throw new Error("Download failed: " + name);
}

async function verify(data, expected) {
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", data));
  if (Array.from(hash, b => b.toString(16).padStart(2, "0")).join("") !== expected) {
    await caches.delete("find-you-" + revision);
    throw new Error("Invalid model checksum");
  }
}

async function load() {
  let cache;
  try { cache = await caches.open("find-you-" + revision); } catch { /* private browsing */ }
  const model = new Uint8Array(length);
  let next = 0;
  let done = 0;
  async function download() {
    while (next * chunk < length) {
      const i = next++;
      const part = await bytes("vision-" + i + ".bin", Math.min(chunk, length - i * chunk), cache);
      model.set(part, i * chunk);
      done += part.byteLength;
      self.postMessage({ progress: Math.round(done * 100 / length) });
    }
  }
  const [runtime] = await Promise.all([
    bytes("ort-wasm-simd-threaded.wasm", 11905541, cache), download(), download(), download(),
  ]);
  await verify(runtime, "45eaee27761ad883742a8d4b8fce1538d60ce43b51adf1726fafccc59b8c1a15");
  await verify(model, "a588122b05fd46e9226f1b81bc9d15b05110621137317304ae0cedfd1c308c29");
  env.wasm.numThreads = 1;
  env.wasm.wasmBinary = runtime;
  return InferenceSession.create(model, { executionProviders: ["wasm"], enableCpuMemArena: false });
}

self.onmessage = async ({ data: { pixels, id } }) => {
  try {
    session ??= load();
    const encoder = await session;
    const plane = 224 * 224;
    const values = new Float32Array(plane * 3);
    const mean = [0.48145466, 0.4578275, 0.40821073];
    const std = [0.26862954, 0.26130258, 0.27577711];
    for (let i = 0; i < plane; i++) {
      for (let c = 0; c < 3; c++) values[c * plane + i] = (pixels[4 * i + c] / 255 - mean[c]) / std[c];
    }
    const result = await encoder.run({ pixels: new Tensor("float32", values, [1, 3, 224, 224]) });
    self.postMessage({ id, vector: Array.from(result.embedding.data) });
  } catch (error) {
    console.warn("OpenCLIP", error.message);
    self.postMessage({ id, failed: true });
  }
};
