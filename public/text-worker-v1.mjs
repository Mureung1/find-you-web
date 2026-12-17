import { env, InferenceSession, Tensor } from "./vendor/ort-1.23.2.mjs";

const revision = "8fca7c9c98c26599be0e14b9916b11a756a26f19";
const source = "https://huggingface.co/jhgan/ko-sroberta-multitask/resolve/" + revision + "/";
const runtime = "https://raw.githubusercontent.com/Mureung1/find-you-web/f97f2a1754e79359c08e675c408d101576c67866/";
let ready;

async function asset(url, digest) {
  let cache;
  try { cache = await caches.open("find-you-text-" + revision); } catch { /* private browsing */ }
  const stored = await cache?.match(url).catch(() => null);
  const response = stored || await fetch(url, { credentials: "omit", signal: AbortSignal.timeout(90000) });
  if (!response.ok) throw new Error("Model asset unavailable");
  const data = await response.arrayBuffer();
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", data));
  if (Array.from(hash, x => x.toString(16).padStart(2, "0")).join("") !== digest) {
    await cache?.delete(url).catch(() => {});
    throw new Error("Invalid model asset");
  }
  if (!stored) await cache?.put(url, new Response(data)).catch(() => {});
  return new Uint8Array(data);
}

async function load() {
  const [model, vocab, wasm, index] = await Promise.all([
    asset(source + "onnx/model_qint8_avx512_vnni.onnx", "ddd6107a06385baf8a76a1ccbfd8718c684a1a751708db116061069a1224ffd6"),
    asset(source + "vocab.txt", "1ad4978b5dbe269dcc402a3c6eb71ceab21d712bca3b7d3b9994845e54cdcb39"),
    asset(runtime + "ort-wasm-simd-threaded.wasm", "45eaee27761ad883742a8d4b8fce1538d60ce43b51adf1726fafccc59b8c1a15"),
    fetch("/text-intents-v1.json").then(r => r.json()),
  ]);
  env.wasm.numThreads = 1;
  env.wasm.wasmBinary = wasm;
  const session = await InferenceSession.create(model, { executionProviders: ["wasm"], enableCpuMemArena: false });
  const tokens = new TextDecoder().decode(vocab).trimEnd().split(/\r?\n/);
  return { session, index, dictionary: new Map(tokens.map((word, i) => [word, i])) };
}

// KLUE uses case-sensitive BERT WordPiece, CLS = 0, SEP = 2 and UNK = 3.
function tokenize(query, dictionary) {
  const ids = [];
  for (const word of query.normalize("NFC").match(/[\p{L}\p{M}\p{N}]+|[^\s]/gu) ?? []) {
    const pieces = [];
    for (let start = 0; start < word.length;) {
      let end = word.length;
      let token;
      while (end > start) {
        token = dictionary.get((start ? "##" : "") + word.slice(start, end));
        if (token !== undefined) break;
        end--;
      }
      if (token === undefined) { pieces.splice(0, pieces.length, 3); break; }
      pieces.push(token);
      start = end;
    }
    ids.push(...pieces);
  }
  return [0, ...ids.slice(0, 126), 2];
}

async function classify(query) {
  const { session, dictionary, index } = await (ready ??= load());
  const ids = tokenize(query, dictionary);
  const tensor = values => new Tensor("int64", BigInt64Array.from(values, BigInt), [1, ids.length]);
  const result = await session.run({ input_ids: tensor(ids), attention_mask: tensor(ids.map(() => 1)) });
  // Single sentence, no padding. The mean factor cancels during L2 normalization.
  const pooled = new Float32Array(768);
  result.last_hidden_state.data.forEach((value, i) => { pooled[i % 768] += value; });
  const norm = Math.hypot(...pooled);
  const best = new Map();
  for (const [item, embedding] of index) {
    const cosine = embedding.reduce((sum, value, i) => sum + value * pooled[i], 0) / (norm * Math.hypot(...embedding));
    best.set(item, Math.max(best.get(item) ?? -1, cosine));
  }
  const [first, second] = [...best].sort((a, b) => b[1] - a[1]);
  return first[1] >= .65 && first[1] - second[1] >= .04 ? first[0] : null;
}

self.onmessage = async ({ data }) => {
  try {
    self.postMessage({ id: data.id, item: await classify(data.query) });
  } catch {
    self.postMessage({ id: data.id, failed: true });
  }
};
