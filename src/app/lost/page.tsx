import type { Metadata } from "next";
import { PublicLostCatalog } from "@/components/find-you/public-lost-catalog";

export const metadata: Metadata = {
  title: "분실했어요",
  description: "동네에서 잃어버린 물건을 게시하고 다른 분실글을 찾아보세요.",
};

export default function LostBoardPage() {
  return <PublicLostCatalog view="lost" />;
}
