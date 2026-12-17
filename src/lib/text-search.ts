import synonyms from "../../backend/fixtures/item-synonyms.json";

const terms = new Map<string, string>();
for (const [group, words] of Object.entries(synonyms)) {
  for (const word of words) terms.set(word, group);
}
for (const word of ["바지락", "키보드", "도서관"]) terms.set(word, word);
const pattern = [...terms.keys()].sort((a, b) => b.length - a.length)
  .map(word => [...word].join("\\s*")).join("|");
const aliases = new RegExp(pattern, "gu");

export function normalizeItem(text: string) {
  return text.normalize("NFKC").toLowerCase().replace(aliases, word => terms.get(word.replace(/\s/g, ""))!);
}

export function cleanQuery(text: string) {
  const input = text.normalize("NFKC").trim().replace(/[.!?~]+$/u, "");
  return input.replace(/\s*(?:을|를|이|가)?\s*(?:잃어버렸(?:어요|습니다)|잃어버림|분실했(?:어요|습니다)|분실|찾습니다|찾아요|찾고 있어요|주웠어요|습득했어요)$/u, "").trim() || input;
}

let worker: Worker | undefined;
let idle: number | undefined;
let sequence = 0;

export function closestItem(query: string, signal: AbortSignal) {
  return new Promise<string | null>((resolve, reject) => {
    const id = ++sequence;
    const engine = worker ??= new Worker("/text-worker-v1.mjs", { type: "module" });
    clearTimeout(idle);
    function stop() {
      engine.terminate();
      if (worker === engine) worker = undefined;
    }
    const timeout = window.setTimeout(fail, 100000);
    function cleanup() {
      clearTimeout(timeout);
      engine.removeEventListener("message", receive);
      engine.removeEventListener("error", fail);
      signal.removeEventListener("abort", cancel);
    }
    function cancel() {
      cleanup();
      stop();
      reject(signal.reason);
    }
    function fail() {
      cleanup();
      stop();
      reject(new Error("Text model unavailable"));
    }
    function receive({ data }: MessageEvent) {
      if (id !== data.id) return;
      if (data.failed) return fail();
      cleanup();
      idle = window.setTimeout(stop, 60000);
      resolve(data.item);
    }
    engine.addEventListener("message", receive);
    engine.addEventListener("error", fail);
    signal.addEventListener("abort", cancel);
    engine.postMessage({ id, query });
  });
}
