import type { Metadata } from "next";
import { connection } from "next/server";
import { PublicLostCatalog } from "@/components/find-you/public-lost-catalog";

export const metadata: Metadata = {
  title: "습득했어요",
  description: "습득물을 비공개로 등록하고 내가 올린 글을 확인하세요.",
};

export default async function FoundBoardPage() {
  await connection();
  return <PublicLostCatalog view="found" />;
}
