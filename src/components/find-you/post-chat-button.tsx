"use client";

import { MessageCircle } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useSession } from "@/hooks/use-session";
import { ApiError, foundItemPath, lostItemPath, postApi } from "@/lib/find-you";

export function PostChatButton({ itemId, kind, isAuthor }: { itemId: string; kind: "lost" | "found"; isAuthor?: boolean }) {
  const router = useRouter();
  const session = useSession();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");

  async function openChat() {
    if (pending) return;
    setPending(true);
    setError("");
    try {
      const { chat_id } = await postApi<{ chat_id: string }>(`${kind}-items/${encodeURIComponent(itemId)}/chat`, {});
      router.push(`/chat/${encodeURIComponent(chat_id)}`);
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
  const post = kind === "found" ? foundItemPath(itemId) : lostItemPath(itemId);
  if (!session?.user) return <Link className="primary-button" href={`/login?post=${encodeURIComponent(post)}`}>
    <MessageCircle size={18} aria-hidden />로그인하고 채팅하기
  </Link>;
  if (isAuthor) return <Link className="primary-button" href="/chat">
    <MessageCircle size={18} aria-hidden />내 채팅에서 답장하기
  </Link>;

  return (
    <>
      <div className="form-actions">
        <button type="button" className="primary-button" onClick={() => void openChat()} disabled={pending}>
          <MessageCircle size={18} aria-hidden />{pending ? "채팅 여는 중…" : "작성자에게 1:1 채팅하기"}
        </button>
        <Link className="secondary-button" href="/chat">내 채팅</Link>
      </div>
      {error && <p className="input-error" role="alert">{error}</p>}
    </>
  );
}
