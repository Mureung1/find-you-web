let worker: Worker | undefined;
let sequence = 0;

function encode(pixels: Uint8ClampedArray, signal: AbortSignal, progress: (value: number) => void) {
  return new Promise<number[]>((resolve, reject) => {
    signal.throwIfAborted();
    const id = ++sequence;
    const engine = worker ??= new Worker("/photo-worker-v1.mjs", { type: "module" });
    const timeout = window.setTimeout(fail, 90000);
    function cleanup() {
      clearTimeout(timeout);
      engine.removeEventListener("message", receive);
      engine.removeEventListener("error", fail);
      signal.removeEventListener("abort", abort);
    }
    function abort() {
      cleanup();
      reject(signal.reason);
    }
    function fail() {
      cleanup();
      engine.terminate();
      worker = undefined;
      reject(new Error("OpenCLIP unavailable"));
    }
    function receive({ data }: MessageEvent) {
      if (data.progress !== undefined) return progress(data.progress);
      if (data.id !== id) return;
      if (data.failed || data.vector?.length !== 512 || !data.vector.every(Number.isFinite)) return fail();
      cleanup();
      resolve(data.vector);
    }
    engine.addEventListener("message", receive);
    engine.addEventListener("error", fail);
    signal.addEventListener("abort", abort, { once: true });
    engine.postMessage({ id, pixels }, [pixels.buffer]);
  });
}

// Match the indexer's 20th percentile of brightness in the center of the image.
function centerShade(input: Uint8ClampedArray) {
  const histogram = new Uint16Array(256);
  for (let y = 45; y < 179; y++) {
    for (let x = 45; x < 179; x++) {
      const i = (224 * y + x) * 4;
      histogram[(77 * input[i] + 150 * input[i + 1] + 29 * input[i + 2]) >> 8]++;
    }
  }
  let count = 0;
  return histogram.findIndex(n => (count += n) > 134 * 134 / 5);
}

export async function rankPhotos(url: string, signal: AbortSignal, progress: (value: number) => void) {
  const image = new Image();
  image.src = url;
  await image.decode();
  signal.throwIfAborted();
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 224;
  const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
  ctx.fillStyle = "white";
  ctx.fillRect(0, 0, 224, 224);
  ctx.imageSmoothingQuality = "high";
  const ratio = 224 / Math.max(image.naturalWidth, image.naturalHeight);
  const w = image.naturalWidth * ratio, h = image.naturalHeight * ratio;
  ctx.drawImage(image, (224 - w) / 2, (224 - h) / 2, w, h);
  const input = ctx.getImageData(0, 0, 224, 224).data;
  const shade = centerShade(input);
  const vector = await encode(input, signal, progress).catch(() => null);
  signal.throwIfAborted();
  const colors = Array<number>(64).fill(0);
  if (!vector) {
    ctx.drawImage(canvas, 0, 0, 10, 10);
    const pixels = ctx.getImageData(0, 0, 10, 10).data;
    for (let i = 0; i < pixels.length; i += 4) {
      colors[(pixels[i] >> 6) * 16 + (pixels[i + 1] >> 6) * 4 + (pixels[i + 2] >> 6)]++;
    }
  }
  const response = await fetch("/photo-match", {
    method: "POST", signal, headers: { "Content-Type": "application/json" },
    body: JSON.stringify(vector ? { vector, shade } : { colors }),
  });
  if (!response.ok) throw new Error("Photo comparison failed");
  return { order: await response.json() as string[], ai: Boolean(vector) };
}
