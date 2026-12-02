import type { Metadata } from "next";
import { ChatInbox } from "@/components/find-you/chat-panel";

export const metadata: Metadata = { title: "채팅" };

export default function ChatsPage() {
  return <ChatInbox />;
}
