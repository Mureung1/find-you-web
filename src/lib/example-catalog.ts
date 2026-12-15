import { exampleItems } from "./example-items";
import { categories, type Category, type Location } from "./find-you";

export type ExampleKind = "lost" | "found";
export type ExamplePost = {
  kind: ExampleKind;
  id: string;
  location: Location;
  category: Category;
  name: string;
  color: string;
  date: string;
  place: string;
};
export type ExamplePage = { posts: ExamplePost[]; total: number };
export const examplePageSize = 24;

const colors = [
  "검정색", "흰색", "남색", "파란색", "초록색", "빨간색",
  "보라색", "회색", "갈색", "분홍색", "베이지색", "노란색",
];
const referenceColors = new Map([
  ["무선 이어폰", "흰색"], ["장지갑", "갈색"], ["접이식 우산", "검정색"],
  ["교통카드", "초록색"], ["백팩", "보라색"], ["목도리", "회색"],
]);

// The dates belong to a fixed fictional period. An example never becomes a new report on refresh.
const dates = Array.from({ length: 90 }, (_, day) =>
  new Date(Date.UTC(2026, 11, 14 - day)).toISOString().slice(0, 10));

const scenes = [
  ["버스 정류장", "버스를 기다리면서 벤치에 잠시 올려뒀어요. 버스에 올라타고 나서야 두고 온 걸 알았어요.", "버스 정류장 벤치 아래에서 발견했어요. 주변에 물어봤지만 주인을 찾지 못했어요."],
  ["공원 입구", "산책을 마치고 공원 입구에서 짐을 정리할 때까지는 갖고 있었어요.", "공원 입구 안내판 옆에 떨어져 있었어요. 산책로 쪽에서 오신 분이 두고 가신 것 같아요."],
  ["동네 카페", "카페 창가 자리에 앉았다가 나오면서 놓고 온 것 같아요. 다시 갔을 때는 자리에 없었어요.", "창가 테이블과 벽 사이에서 발견해 카페 직원에게 맡겼어요."],
  ["편의점 앞", "편의점 앞에서 장바구니를 다시 챙기다가 두고 온 것 같아요.", "편의점 바깥 테이블에 한참 놓여 있어서 매장 직원에게 전달했어요."],
  ["횡단보도 근처", "신호를 기다릴 때 마지막으로 봤어요. 길을 건넌 뒤에 없어진 걸 알았어요.", "횡단보도 옆 인도에서 주웠어요. 지나가는 분들이 밟지 않도록 챙겨 두었어요."],
  ["도서관", "도서관에서 자료를 복사하고 열람실로 돌아가는 사이에 잃어버렸어요.", "자료실 복사기 옆에 놓여 있어서 도서관 안내 데스크에 맡겼어요."],
  ["시장 골목", "시장 입구에서 장을 보고 골목을 빠져나오는 길에 분실했어요.", "시장 골목 안쪽에서 발견했어요. 한동안 근처에서 기다렸지만 찾으러 오신 분이 없었어요."],
  ["마트 출입구", "계산을 마치고 짐을 나눠 담던 중에 빠뜨린 것 같아요.", "마트 출입구 옆 짐 정리대에서 발견해 고객센터에 맡겼어요."],
  ["산책로", "산책로를 따라 걷다가 잠깐 쉬었던 곳에 두고 온 것 같아요.", "산책로 쉼터의 긴 의자 옆에서 주웠어요. 비가 올 것 같아 챙겨 두었어요."],
  ["빵집 앞", "빵집에서 나와 일행을 기다리던 중에 잃어버린 것 같아요.", "빵집 출입문 근처에서 발견했어요. 매장 안에 계신 직원에게 맡겨 뒀어요."],
  ["주차장", "차에서 짐을 내리고 건물로 들어갈 때 떨어뜨린 것 같아요.", "주차장 보행 통로에서 발견해 관리실에 전달했어요."],
  ["약국 근처", "약국에 들렀다가 집으로 돌아오는 길에 잃어버렸어요. 근처 골목까지 다시 살펴봤어요.", "약국 앞 의자에 남아 있었어요. 주인이 다시 올 수 있어 약국에 맡겼어요."],
  ["체육관", "운동을 마치고 나올 때 출입문 옆 벤치에 두고 온 것 같아요.", "체육관 로비에서 발견해 입구 안내 데스크에 맡겨 두었어요."],
  ["음식점", "식사를 마치고 나올 때 의자 옆에 둔 걸 잊었어요. 출입구와 자리를 다시 확인했어요.", "손님들이 나간 뒤 테이블 아래에서 발견했어요. 음식점 카운터에 보관 중이에요."],
  ["택시 승강장", "승강장에서 택시를 타기 직전까지는 갖고 있었어요. 내릴 때 확인하니 없었어요.", "택시 승강장에서 줄을 서다가 발밑에 떨어진 걸 발견했어요."],
  ["동네 세탁방", "빨래를 개고 짐을 챙기다가 정리대에 놓고 나온 것 같아요.", "세탁방 건조기 앞에 놓여 있었어요. 세탁방 관리인에게 전달했어요."],
] as const;

function hash(text: string) {
  let value = 2166136261;
  for (const letter of text) value = Math.imul(value ^ letter.charCodeAt(0), 16777619);
  return (value ^ (value >>> 16)) >>> 0;
}

function normalize(text: string) {
  return text.normalize("NFKC").toLowerCase()
    .replace(/검은색?|검정색?|블랙|black|흑색/g, "검정색")
    .replace(/하얀색?|화이트|white|아이보리/g, "흰색")
    .replace(/파랑색?|블루(?!투스)|blue/g, "파란색")
    .replace(/녹색|그린|민트|green/g, "초록색")
    .replace(/회색|그레이|gr[ae]y/g, "회색")
    .replace(/빨강색?|레드|red/g, "빨간색")
    .replace(/분홍색?|핑크|pink/g, "분홍색")
    .replace(/브라운|brown/g, "갈색")
    .replace(/보라색?|퍼플|purple/g, "보라색")
    .replace(/네이비|navy/g, "남색")
    .replace(/노랑색?|옐로우|yellow/g, "노란색");
}

function colorFor(index: number, shift: number) {
  const reference = referenceColors.get(exampleItems[index].name);
  return shift === 0 && reference ? reference : colors[(index + shift) % colors.length];
}

const variants = colors.map((_, shift) => exampleItems.map((item, index) => {
  const color = colorFor(index, shift);
  const terms = [item.name, ...(item.aliases ?? []), categories[item.category].label];
  return {
    index, category: item.category,
    text: terms.map(term => normalize(color + term).replace(/\s/g, "")).join(" "),
    featured: referenceColors.has(item.name),
  };
}));

function variantFor(seed: number) {
  // Give the six illustrated items a regular place among the other color variations.
  return seed % 4 === 0 ? 0 : 1 + ((seed >>> 8) % (colors.length - 1));
}

function sceneFor(seed: number) {
  return scenes[(seed >>> 10) % scenes.length];
}

function makePost(location: Location, kind: ExampleKind, index: number): ExamplePost {
  const item = exampleItems[index];
  const color = colorFor(index, variantFor(hash(location.location_id + kind)));
  const seed = hash(location.location_id + kind + item.name);
  return {
    kind, location, name: item.name, category: item.category, color,
    id: `${location.location_id}-${index}`,
    date: dates[seed % dates.length],
    place: sceneFor(seed)[0],
  };
}

export function exampleDetail(locations: Location[], kind: ExampleKind, id: string) {
  const separator = id.lastIndexOf("-");
  const locationId = id.slice(0, separator);
  const location = locations.find(entry => entry.location_id === locationId);
  const index = Number(id.slice(separator + 1));
  const item = exampleItems[index];
  if (!location || !item || id !== `${location.location_id}-${index}`) return null;
  const post = makePost(location, kind, index);
  const seed = hash(location.location_id + kind + item.name);
  const scene = sceneFor(seed);
  const hour = 9 + ((seed >>> 18) % 11);
  const time = hour < 12 ? `오전 ${hour}시` : hour === 12 ? "낮 12시" : `오후 ${hour - 12}시`;
  const description = `${time}쯤 ` + (kind === "lost" ? `${scene[1]} ${item.detail}` : scene[2]);
  return { ...post, description };
}

type Filters = { q: string; region: string; location_id: string };
const kinds = ["lost", "found"] as const;

export function examplePage(
  locations: Location[], view: ExampleKind | "all", page: number,
  filters: Filters = { q: "", region: "", location_id: "" }, selected?: Category[],
): ExamplePage {
  const words = normalize(filters.q).trim().split(/\s+/).filter(Boolean);
  const towns = locations.filter(location =>
    (!filters.location_id || location.location_id === filters.location_id)
    && (!filters.region || location.region === filters.region));
  const boards = view === "all" ? kinds : [view];
  const places = towns.flatMap(location => boards.map(kind => ({ location, kind, order: hash(kind + location.location_id) })))
    .sort((a, b) => a.order - b.order);

  // Only the color rotation and non-location terms affect which items match.
  // A nationwide search can share a dozen short lists across thousands of towns.
  const matches = new Map<string, number[]>();
  const rows: { location: Location; kind: ExampleKind; choices: number[]; start: number }[] = [];
  let total = 0;
  const referenceCount = !words.length && !selected ? referenceColors.size : 0;
  let featured = 0;
  for (const { location, kind } of places) {
    const address = (location.region + location.dong).replace(/\s/g, "");
    const remaining = words.filter(word => !address.includes(word));
    const shift = variantFor(hash(location.location_id + kind));
    const key = shift + ":" + remaining.join(" ");
    let choices = matches.get(key);
    if (!choices) {
      choices = variants[shift].filter(item =>
        (!selected || selected.includes(item.category)) && remaining.every(word => item.text.includes(word)))
        .sort((left, right) => Number(right.featured) - Number(left.featured))
        .map(item => item.index);
      matches.set(key, choices);
    }
    if (!choices.length) continue;
    // Rotate the first object in each town, mixing categories and avoiding repeated reference photos.
    if (rows.length % examplePageSize === 0) featured = 0;
    const start = shift === 0 && featured < referenceCount
      ? featured++
      : referenceCount + (rows.length * 37 + 7) % (choices.length - referenceCount);
    rows.push({ location, kind, choices, start });
    total += choices.length;
  }

  // Round-robin by town, constructing only the requested page of full posts.
  const posts: ExamplePost[] = [];
  let skip = page * examplePageSize;
  if (skip >= total) return { posts, total };
  for (let round = 0; round < exampleItems.length; round++) {
    for (const row of rows) {
      if (round >= row.choices.length) continue;
      if (skip > 0) {
        skip--;
        continue;
      }
      const index = row.choices[(row.start + round) % row.choices.length];
      posts.push(makePost(row.location, row.kind, index));
      if (posts.length === examplePageSize) return { posts, total };
    }
  }
  return { posts, total };
}
