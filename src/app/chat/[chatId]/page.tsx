import type { Metadata } from "next";
import { ChatRoom } from "@/components/find-you/chat-panel";

export const metadata: Metadata = { title: "1:1 채팅", robots: { index: false } };

export default async function ChatPage({ params }: { params: Promise<{ chatId: string }> }) {
  const { chatId } = await params;
  return <ChatRoom key={chatId} chatId={chatId} />;
}
