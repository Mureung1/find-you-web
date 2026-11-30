import { categories, type Category } from "./find-you";

export const illustrationColors = {
  navy: { label: "남색", ink: "#215069", paper: "#dcecf1" },
  white: { label: "흰색", ink: "#f7f7f4", paper: "#e6e9e3" },
  black: { label: "검정", ink: "#31393c", paper: "#e3e8e7" },
  gray: { label: "회색", ink: "#737986", paper: "#e6eaf1" },
  brown: { label: "갈색", ink: "#85583c", paper: "#f1e5d8" },
  red: { label: "빨강", ink: "#b74b49", paper: "#f5e4e2" },
  orange: { label: "주황", ink: "#c17544", paper: "#f5e7d9" },
  yellow: { label: "노랑", ink: "#bf8d33", paper: "#f7efd7" },
  green: { label: "초록", ink: "#367459", paper: "#dfede4" },
  blue: { label: "파랑", ink: "#4784b2", paper: "#dfedf7" },
  pink: { label: "분홍", ink: "#b66584", paper: "#f4e5eb" },
  purple: { label: "보라", ink: "#785792", paper: "#ebe3f3" },
} as const;

export type IllustrationColor = keyof typeof illustrationColors;

const colorWords: [RegExp, IllustrationColor][] = [
  [/흰색|하얀|화이트/, "white"],
  [/검정|검은|까만|블랙/, "black"],
  [/회색|그레이|은색/, "gray"],
  [/갈색|밤색|브라운/, "brown"],
  [/빨간|빨강|적색/, "red"],
  [/주황|오렌지색/, "orange"],
  [/노란|노랑|황색/, "yellow"],
  [/초록|녹색|연두/, "green"],
  [/파란|파랑|파랑색|하늘색|청색/, "blue"],
  [/분홍|핑크/, "pink"],
  [/보라|자주색|퍼플/, "purple"],
];

export function suggestIllustrationColor(title: string): IllustrationColor {
  return colorWords.find(([pattern]) => pattern.test(title))?.[1] ?? "navy";
}

// The silhouettes use a 24×24 canvas coordinate system.
const shapes: Record<string, string> = {
  electronics: "M4 13v-1a8 8 0 0 1 16 0v1 M4 12h3a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z M20 12h-3a2 2 0 0 0-2 2v4a2 2 0 0 0 2 2h1a2 2 0 0 0 2-2z",
  phone: "M8 3h8a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z M10 6h4 M11 18h2",
  laptop: "M5 6h14v10H5z M5 16l-3 3h20l-3-3",
  wallet: "M20 8V6a1 1 0 0 0-1-1H6a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h13a1 1 0 0 0 1-1v-3 M4 8h15a2 2 0 0 1 2 2v5h-6a2 2 0 0 1 0-4h6 M16 13h.01",
  card: "M4 5h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z M2 10h20 M6 15h4",
  accessory: "M5 8h14v12H5z M8 8V6a4 4 0 0 1 8 0v2",
  umbrella: "M3 12a9 9 0 0 1 18 0H3z M12 12v6a2 2 0 1 0 4 0",
  key: "M10 14a5 5 0 1 1 3.5-8.5A5 5 0 0 1 14 12l7 7-2 2-3-3-2 2-3-3 2-2z M8 9h.01",
  glasses: "M2 14h1 M21 14h1 M11 14a1 1 0 0 1 2 0 M11 15a4 4 0 1 1-8 0 4 4 0 1 1 8 0z M21 15a4 4 0 1 1-8 0 4 4 0 1 1 8 0z",
  bottle: "M9 3h6v4l3 3v9a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2v-9l3-3z M6 12h12 M6 17h12",
  clothing: "M8 4 3 7 2 12l4 2 2-3v9h8v-9l2 3 4-2-1-5-5-3a4 4 0 0 1-8 0z",
  bag: "M9 6V5a3 3 0 0 1 6 0v1 M8 6h8a4 4 0 0 1 4 4v8a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3v-8a4 4 0 0 1 4-4z M4 14h16 M8 17h5",
  other: "M4 8 12 4l8 4v10l-8 4-8-4z M4 8l8 4 8-4 M12 12v10",
};

const specificShapes: [RegExp, string][] = [
  [/핸드폰|스마트폰|휴대폰|아이폰|갤럭시|태블릿|아이패드/i, "phone"],
  [/노트북|맥북|랩탑/i, "laptop"],
  [/우산/, "umbrella"],
  [/열쇠|차키/, "key"],
  [/안경|선글라스/, "glasses"],
  [/물병|텀블러|보온병/, "bottle"],
];

export function createLostIllustration(title: string, category: Category, color: IllustrationColor): Blob {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 720;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("사진 그리기를 시작할 수 없어요.");
  const palette = illustrationColors[color];
  const backdrop = ctx.createLinearGradient(0, 0, 720, 720);
  backdrop.addColorStop(0, "#fffefa");
  backdrop.addColorStop(1, palette.paper);
  ctx.fillStyle = backdrop;
  ctx.fillRect(0, 0, 720, 720);

  ctx.save();
  ctx.shadowColor = "#253a402b";
  ctx.shadowBlur = 28;
  ctx.shadowOffsetY = 14;
  ctx.fillStyle = palette.paper;
  ctx.beginPath();
  ctx.roundRect(164, 114, 392, 374, 65);
  ctx.fill();
  ctx.restore();

  const key = specificShapes.find(([pattern]) => pattern.test(title))?.[1] ?? category;
  ctx.save();
  ctx.translate(228, 168);
  ctx.scale(11, 11);
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  const silhouette = new Path2D(shapes[key]);
  ctx.strokeStyle = color === "white" ? "#8a9395" : "rgba(26,43,45,.14)";
  ctx.lineWidth = 3;
  ctx.stroke(silhouette);
  ctx.strokeStyle = palette.ink;
  ctx.lineWidth = 2.4;
  ctx.stroke(silhouette);
  ctx.restore();

  const family = getComputedStyle(document.body).fontFamily;
  ctx.textBaseline = "middle";
  ctx.textAlign = "center";
  ctx.fillStyle = "#243f3b";
  ctx.font = `700 40px ${family}`;
  ctx.fillText(title, 360, 548, 592);
  ctx.fillStyle = "#486661";
  ctx.font = `550 25px ${family}`;
  ctx.fillText(`${categories[category].label} · ${palette.label} · 참고 이미지`, 360, 608);

  const base64 = canvas.toDataURL("image/jpeg", .9).split(",")[1];
  if (!base64) throw new Error("참고 이미지를 저장할 수 없어요.");
  return new Blob([Uint8Array.from(atob(base64), (char) => char.charCodeAt(0))], { type: "image/jpeg" });
}
