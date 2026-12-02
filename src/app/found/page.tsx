import type { Metadata } from "next";
import { PublicLostCatalog } from "@/components/find-you/public-lost-catalog";

export const metadata: Metadata = {
  title: "습득했어요",
  description: "동네에서 다른 사람들이 공개한 습득물을 검색하고, 주운 물건을 등록하세요.",
};

export default function FoundBoardPage() {
  return <PublicLostCatalog view="found" />;
}
