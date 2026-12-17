"use client";

import { MessageCircle } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useSession } from "@/hooks/use-session";
import { ApiError, foundItemPath, lostItemPath, postApi, requestApi } from "@/lib/find-you";
import { ChatComposer } from "./chat-composer";

export function PostChatButton({ itemId, kind, isAuthor, managed }: {
  itemId: string; kind: "lost" | "found"; isAuthor?: boolean; managed?: boolean;
}) {
  const router = useRouter();
  const session = useSession();
  const [pending, setPending] = useState(false);
  const [composing, setComposing] = useState(false);
  const [error, setError] = useState("");
  const path = `${kind}-items/${encodeURIComponent(itemId)}/chat`;

  async function openChat() {
    if (pending) return;
    setPending(true);
    setError("");
    try {
      const { chat_id } = await requestApi<{ chat_id: string | null }>(path);
      if (chat_id) {
        router.push(`/chat/${encodeURIComponent(chat_id)}`);
        return;
      }
      setComposing(true);
      setPending(false);
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 409) {
        router.push("/chat");
        return;
      }
      setError(failure instanceof Error ? failure.message : "채팅을 열지 못했어요.");
      setPending(false);
    }
  }

  if (session === undefined) return <p role="status">로그인 상태를 확인하고 있어요.</p>;
  if (managed && session && !session.gallery_chat_available) {
    return <p role="status">채팅 연결을 준비하고 있어요. 잠시 후 다시 열어 주세요.</p>;
  }
  const post = kind === "found" ? foundItemPath(itemId) : lostItemPath(itemId);
  if (!session?.user) return <Link className="primary-button" href={`/login?post=${encodeURIComponent(post)}`}>
    <MessageCircle size={18} aria-hidden />채팅하기
  </Link>;
  if (managed && session.user.is_gallery_contact) return <Link className="primary-button" href="/chat">
    <MessageCircle size={18} aria-hidden />문의 확인하기
  </Link>;
  if (isAuthor) return <Link className="primary-button" href="/chat">
    <MessageCircle size={18} aria-hidden />채팅하기
  </Link>;
  if (composing) return <ChatComposer inline send={async (payload) => {
    const { chat_id } = await postApi<{ chat_id: string }>(path, payload);
    setComposing(false);
    router.push(`/chat/${encodeURIComponent(chat_id)}`);
  }} />;

  return (
    <>
      <div className="form-actions">
        <button type="button" className="primary-button" onClick={() => void openChat()} disabled={pending}>
          <MessageCircle size={18} aria-hidden />{pending ? "채팅 여는 중…" : "채팅하기"}
        </button>
      </div>
      {error && <p className="input-error" role="alert">{error}</p>}
    </>
  );
}
