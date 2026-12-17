import gallery from "../../backend/fixtures/photo-gallery.json";
import { categories, type Category, type Location } from "./find-you";
import { normalizeItem } from "./text-search";

export type ExampleKind = "lost" | "found";
export type ExamplePost = {
  kind: ExampleKind;
  id: string;
  location: Location;
  category: Category;
  name: string;
  color: string;
  source: "portal" | "police";
  date: string;
  place: string;
};
export type ExamplePage = { posts: ExamplePost[]; total: number };
export const examplePageSize = 24;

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
  return normalizeItem(text)
    .replace(/검은색?|검정색?|블랙|black|흑색|새?까만|까망/g, "검정색")
    .replace(/하얀색?|하양|화이트|white|ivory|아이보리|흰(?!색)/g, "흰색")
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


const posts = (gallery as Omit<ExamplePost, "place" | "date">[]).map(item => {
  const seed = hash(item.id);
  const scene = scenes[seed % scenes.length];
  return {
    ...item, date: dates[seed % dates.length], place: scene[0],
    description: item.kind === "lost" ? scene[1] : scene[2],
  };
});
const postsById = new Map(posts.map(post => [post.id, post]));
const searchable = new Map(posts.map(post => [post.id, normalize([
  post.color, post.name, categories[post.category].label, post.location.region, post.location.dong, post.place,
].join(" ")).replace(/\s+/g, "")]));
const colors = new Set(posts.map(post => normalize(post.color)));

// Don't download the encoder for a dictionary, place or literal match.
export function descriptionQuery(query: string) {
  const words = normalize(query).split(/\s+/).filter(Boolean);
  if (!words.length || [...searchable.values()].some(text => words.every(word => text.includes(word)))) return;
  const color = words.find(word => colors.has(word));
  const text = query.split(/\s+/).filter(word => normalize(word) !== color).join(" ");
  if (text.replace(/[^가-힣]/g, "").length < 4 || !/\s|(?:는|할|을|때|용|거|것|담|끼|쓰|입|듣|보는)/.test(text)) return;
  return { text, color };
}

export function exampleDetail(kind: ExampleKind, id: string) {
  const post = postsById.get(id);
  return post?.kind === kind ? post : undefined;
}

type Filters = { q: string; region: string; location_id: string };

export function examplePage(
  view: ExampleKind | "all", page: number,
  filters: Filters = { q: "", region: "", location_id: "" }, selected?: Category[], order?: string[],
): ExamplePage {
  const words = normalize(filters.q).trim().split(/\s+/).filter(Boolean);
  const specific = filters.q.replace(/\s+/g, "").replace(/배낭|책가방/g, "백팩")
    .match(/백팩|크로스백|핸드백|토트백|에코백|아이폰|갤럭시(?!워치|탭)|선글라스|반지갑|장지갑|장우산|단우산|스마트워치|유선이어폰|무선이어폰/)?.[0];
  const ranked = order ? order.map(id => postsById.get(id)).filter(post => post !== undefined) : posts;
  const matches = ranked.filter(post => {
    if (view !== "all" && post.kind !== view) return false;
    if (selected && !selected.includes(post.category)) return false;
    if (filters.location_id && filters.location_id !== post.location.location_id) return false;
    if (filters.region && filters.region !== post.location.region) return false;
    if (!words.length) return true;
    if (specific && !post.name.replace(/\s+/g, "").includes(specific)) return false;
    const text = searchable.get(post.id)!;
    return words.every(word => text.includes(word));
  });
  if (!order && words.length) {
    const literal = filters.q.replace(/\s+/g, "");
    const exact = (post: ExamplePost) => Number((post.color + post.name).replace(/\s+/g, "").includes(literal));
    matches.sort((a, b) => exact(b) - exact(a));
  }
  const start = page * examplePageSize;
  return { total: matches.length, posts: matches.slice(start, start + examplePageSize) };
}
