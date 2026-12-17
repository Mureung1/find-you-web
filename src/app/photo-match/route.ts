import signatures from "@/lib/photo-signatures.json";

function valid(value: unknown, size: number, min: number, max: number): value is number[] {
  return Array.isArray(value) && value.length === size &&
    value.every(n => Number.isFinite(n) && n >= min && n <= max);
}

// The index contains only the manually selected public example thumbnails.
export async function POST(request: Request) {
  const length = Number(request.headers.get("content-length"));
  if (!length || length > 24576 || request.headers.get("content-type") !== "application/json") {
    return new Response(null, { status: 400 });
  }
  const { vector, colors, shade } = await request.json().catch(() => null) ?? {};
  if (shade !== undefined && (!Number.isInteger(shade) || shade < 0 || shade > 255)) {
    return new Response(null, { status: 400 });
  }
  if (vector !== undefined ? !valid(vector, 512, -1, 1) : !valid(colors, 64, 0, 100)) {
    return new Response(null, { status: 400 });
  }
  const scores = Object.entries(signatures).map(([id, ref]) => {
    if (!vector) {
      return { id, score: ref.colors.reduce((sum, x, i) => sum + Math.min(x, colors[i]), 0) };
    }
    let dot = 0;
    for (let i = 0; i < 512; i++) dot += vector[i] * ref.vector[i];
    const difference = shade === undefined ? 0 : Math.abs(shade - ref.shade) / 255;
    return { id, score: dot / 100000 - 0.16 * difference };
  });
  return Response.json(scores.sort((a, b) => b.score - a.score).map(item => item.id));
}
