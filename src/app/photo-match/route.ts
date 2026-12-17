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
  const { vector, colors } = await request.json().catch(() => null) ?? {};
  if (vector !== undefined ? !valid(vector, 512, -1, 1) : !valid(colors, 64, 0, 100)) {
    return new Response(null, { status: 400 });
  }
  const scores = Object.entries(signatures).map(([id, ref]) => {
    const score = vector
      ? ref.vector.reduce((sum, x, i) => sum + vector[i] * x, 0) / 100000
      : ref.colors.reduce((sum, x, i) => sum + Math.min(x, colors[i]), 0);
    return { id, score };
  });
  return Response.json(scores.sort((a, b) => b.score - a.score).map(item => item.id));
}
