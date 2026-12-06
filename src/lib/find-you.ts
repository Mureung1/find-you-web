import { Backpack, CreditCard, Headphones, Package, Shirt, Umbrella, Wallet } from "lucide-react";

export const categories = {
  electronics: { label: "전자기기", icon: Headphones },
  wallet: { label: "지갑", icon: Wallet },
  card: { label: "카드·신분증", icon: CreditCard },
  accessory: { label: "생활용품", icon: Umbrella },
  clothing: { label: "의류·잡화", icon: Shirt },
  bag: { label: "가방", icon: Backpack },
  other: { label: "기타", icon: Package },
};

export type Category = keyof typeof categories;
export const foundPageSize = 48;

export interface Location {
  location_id: string;
  region: string;
  dong: string;
}

export interface LostItem {
  item_id: string;
  title: string;
  category: Category;
  location: Location;
  event_date: string;
  status: "searching" | "returned";
  image_kind?: LostImageKind | null;
  example_source?: {
    name: string;
    url: string;
    found_on: string;
  } | null;
}

export interface LostDetail extends LostItem {
  description: string;
  chat_available: boolean;
  is_author?: true;
}

export interface FoundItem extends Pick<LostItem, "item_id" | "title" | "category" | "location" | "event_date"> {
  kind: "found";
  status: "held" | "returned" | "reference";
  chat_available: boolean;
  has_thumbnail?: true;
  is_author?: true;
}

export const foundStatusLabels: Record<Exclude<FoundItem["status"], "reference">, string> = {
  held: "보관 중",
  returned: "반환 완료",
};

export function foundThumbnailUrl(itemId: string): string {
  return `/api/found-items/${encodeURIComponent(itemId)}/thumbnail`;
}

export type LostImageKind = "uploaded" | "illustration";

export function publicLostImageUrl(itemId: string): string {
  return `/api/lost-items/${encodeURIComponent(itemId)}/image`;
}

const examplePhotos: Partial<Record<string, string>> = {
  "demo-lost-01": "white-earbuds",
  "demo-lost-02": "brown-wallet",
  "demo-lost-03": "black-folding-umbrella",
  "demo-lost-04": "green-transit-card",
  "demo-lost-05": "purple-backpack",
  "demo-lost-06": "gray-scarf",
};

export function lostItemPhoto(item: LostItem) {
  if (item.image_kind) return {
    src: publicLostImageUrl(item.item_id), unoptimized: true,
    label: item.image_kind === "illustration" ? "참고 이미지" : "사진",
  };
  const example = item.example_source ? examplePhotos[item.item_id] : undefined;
  return example ? { src: `/images/lost-items/${example}.webp`, unoptimized: false, label: "참고 사진" } : undefined;
}

export function lostItemPath(itemId: string): string {
  return `/lost/${encodeURIComponent(itemId)}`;
}

export function foundItemPath(itemId: string): string {
  return `/found/${encodeURIComponent(itemId)}`;
}

export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
  }
}

export async function requestApi<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api/${path}`, { cache: "no-store", ...options });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    const message = typeof error?.detail === "string" ? error.detail : "요청을 처리하지 못했습니다.";
    throw new ApiError(response.status, message);
  }
  return response.json();
}

export function postApi<T>(path: string, payload: Record<string, unknown>): Promise<T> {
  return requestApi<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}
