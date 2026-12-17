"use client";

import { ArrowLeft, MessageCircle } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { useSession } from "@/hooks/use-session";
import { exampleDetail } from "@/lib/example-catalog";
import { ApiError, foundItemPath, lostItemPath, postApi, requestApi } from "@/lib/find-you";
import { ChatComposer } from "./chat-composer";
import styles from "./chat-panel.module.css";

type ChatSummary = {
  chat_id: string;
  public_item_id: string | null;
  public_item_kind: "lost" | "found" | null;
  item_title: string;
  peer_name: string;
  can_send: boolean;
  item_kind: "lost" | "found" | null;
  item_status: "searching" | "held" | "returned" | null;
  completion: "available" | "review" | null;
  latest_message: string | null;
  updated_at: string;
};

type Message = { message_id: number; body: string; mine: boolean; created_at: string };
type History = { chat: ChatSummary; messages: Message[]; has_older: boolean };

function peerLabel(chat: ChatSummary, isContact?: boolean) {
  if (!isContact && chat.public_item_kind && chat.public_item_id &&
      exampleDetail(chat.public_item_kind, chat.public_item_id)) return null;
  return chat.peer_name;
}

const seoulTime = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "numeric", minute: "2-digit",
});

function useChatPolling(enabled: boolean, load: (signal: AbortSignal) => Promise<void>) {
  const [error, setError] = useState<Error>();
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    let timer: number | undefined;
    async function poll() {
      try {
        await load(controller.signal);
        if (!controller.signal.aborted) setError(undefined);
      } catch (failure) {
        if (controller.signal.aborted) return;
        setError(failure instanceof Error ? failure : new Error("채팅을 불러오지 못했어요."));
        if (failure instanceof ApiError && [401, 404].includes(failure.status)) return;
      }
      if (!controller.signal.aborted) timer = window.setTimeout(poll, 2500);
    }
    void poll();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [enabled, load]);
  return error;
}

function SignIn() {
  return <div className={styles.empty}>
    <p>로그인하면 채팅을 이용할 수 있어요.</p>
    <Link className="primary-button" href="/login">로그인</Link>
  </div>;
}

export function ChatInbox() {
  const session = useSession();
  const [chats, setChats] = useState<ChatSummary[]>();
  const load = useCallback(async (signal: AbortSignal) => {
    const result = await requestApi<ChatSummary[]>("chats", { signal });
    if (!signal.aborted) setChats(result);
  }, []);
  const error = useChatPolling(Boolean(session?.user), load);
  return (
    <main className={`shell ${styles.page}`}>
      <h1><MessageCircle size={25} aria-hidden />채팅</h1>
      <section className={styles.panel} aria-label="채팅 목록">
        {session === undefined ? <p className={styles.empty} role="status">로그인 상태를 확인하고 있어요.</p>
          : !session?.user || (error instanceof ApiError && error.status === 401) ? <SignIn />
            : <>
              {error && <p className={styles.notice} role="alert">{error.message}</p>}
              {!chats && !error && <p className={styles.empty} role="status">대화를 불러오고 있어요.</p>}
              {chats?.length === 0 && <div className={styles.empty}>
                <p>아직 대화가 없어요.</p>
                <Link className="secondary-button" href="/lost">분실글 보기</Link>
              </div>}
              {!!chats?.length && <ul className={styles.inbox}>
                {chats.map((chat) => {
                  const peer = peerLabel(chat, session.user?.is_gallery_contact);
                  return (
                    <li key={chat.chat_id}>
                      <Link href={`/chat/${encodeURIComponent(chat.chat_id)}`} className={styles.thread}>
                        <span className={styles.threadIcon}><MessageCircle size={20} aria-hidden /></span>
                        <div>
                          <strong>{peer ?? chat.item_title}</strong>
                          {peer && <span>{chat.item_title}</span>}
                          {chat.latest_message && <p>{chat.latest_message}</p>}
                        </div>
                        <time dateTime={chat.updated_at}>{seoulTime.format(new Date(chat.updated_at))}</time>
                      </Link>
                    </li>
                  );
                })}
              </ul>}
            </>}
      </section>
    </main>
  );
}

function mergeMessages(current: Message[], incoming: Message[]) {
  const indexed = new Map(current.map((message) => [message.message_id, message]));
  for (const message of incoming) indexed.set(message.message_id, message);
  return [...indexed.values()].sort((left, right) => left.message_id - right.message_id);
}

export function ChatRoom({ chatId }: { chatId: string }) {
  const session = useSession();
  const path = `chats/${encodeURIComponent(chatId)}`;
  const [history, setHistory] = useState<History>();
  const [completing, setCompleting] = useState(false);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [actionError, setActionError] = useState("");
  const cursor = useRef<number | null>(null);
  const summaryRevision = useRef(0);
  const feed = useRef<HTMLDivElement>(null);
  const follow = useRef(true);
  const load = useCallback(async (signal: AbortSignal) => {
    const previous = cursor.current;
    const revision = summaryRevision.current;
    const result = await requestApi<History>(previous === null ? path : `${path}?after=${previous}`, { signal });
    if (signal.aborted) return;
    cursor.current = result.messages.at(-1)?.message_id ?? previous ?? 0;
    setHistory((current) => current ? {
      chat: revision === summaryRevision.current ? result.chat : current.chat,
      messages: result.messages.length ? mergeMessages(current.messages, result.messages) : current.messages,
      has_older: current.has_older,
    } : result);
  }, [path]);
  const error = useChatPolling(Boolean(session?.user), load);
  const lastMessageId = history?.messages.at(-1)?.message_id;

  useEffect(() => {
    if (feed.current && follow.current) feed.current.scrollTop = feed.current.scrollHeight;
  }, [lastMessageId]);

  async function older() {
    const first = history?.messages[0];
    if (!first || loadingOlder) return;
    setLoadingOlder(true);
    setActionError("");
    try {
      const result = await requestApi<History>(`${path}?before=${first.message_id}`);
      const previousHeight = feed.current?.scrollHeight ?? 0;
      const previousTop = feed.current?.scrollTop ?? 0;
      follow.current = false;
      setHistory((current) => current && {
        ...current, messages: mergeMessages(current.messages, result.messages), has_older: result.has_older,
      });
      requestAnimationFrame(() => {
        if (feed.current) feed.current.scrollTop = previousTop + feed.current.scrollHeight - previousHeight;
      });
    } catch (failure) {
      setActionError(failure instanceof Error ? failure.message : "이전 메시지를 불러오지 못했어요.");
    } finally {
      setLoadingOlder(false);
    }
  }

  async function completeItem() {
    if (completing || history?.chat.completion !== "available") return;
    setCompleting(true);
    setActionError("");
    try {
      const updated = await postApi<ChatSummary>(path + "/complete-item", {});
      summaryRevision.current += 1;
      setHistory((current) => current && { ...current, chat: updated });
    } catch (failure) {
      setActionError(failure instanceof Error ? failure.message : "게시글 상태를 변경하지 못했어요.");
    } finally {
      setCompleting(false);
    }
  }

  const chat = history?.chat;
  const peer = chat && peerLabel(chat, session?.user?.is_gallery_contact);
  const completedLabel = chat?.item_kind === "found" ? "반환 완료" : "찾음 완료";
  const statusLabel = chat?.item_status === "returned" ? completedLabel
    : chat?.item_status === "held" ? "보관 중" : chat?.item_status === "searching" ? "찾는 중" : null;
  const publicPostUrl = chat?.public_item_id && (chat.public_item_kind === "found"
    ? foundItemPath(chat.public_item_id) : lostItemPath(chat.public_item_id));
  const inaccessible = error instanceof ApiError && error.status === 404;
  return (
    <main className={`shell ${styles.page}`}>
      <Link className={styles.back} href="/chat"><ArrowLeft size={17} aria-hidden />채팅 목록</Link>
      <h1>1:1 채팅</h1>
      <section className={styles.panel} aria-label="채팅방">
        {session === undefined ? <p className={styles.empty} role="status">로그인 상태를 확인하고 있어요.</p>
          : !session?.user || (error instanceof ApiError && error.status === 401) ? <SignIn />
            : inaccessible || !chat ? <p className={styles.empty} role={error ? "alert" : "status"}>
              {error?.message ?? "메시지를 불러오는 중이에요."}
            </p> : <>
              <header className={styles.roomHeader}>
                <div><h2>{peer ?? chat.item_title}</h2>{peer && <p>{chat.item_title}</p>}</div>
                {publicPostUrl && <Link className="text-button" href={publicPostUrl}>
                  {chat.public_item_kind === "found" ? "습득글 보기" : "분실글 보기"}
                </Link>}
              </header>
              {statusLabel && <div className={styles.postState} aria-label="게시글 상태">
                <p>게시글 상태 <span className={styles.stateLabel} role="status">{statusLabel}</span></p>
                {chat.completion === "available" && <button type="button" className="secondary-button"
                  onClick={() => void completeItem()} disabled={completing}>
                  {completing ? "변경 중…" : `${completedLabel}로 변경`}
                </button>}
                {chat.completion === "review" && <p className={styles.reviewNotice}>승인된 소유 확인 요청의 반환은 담당자가 처리해요.</p>}
              </div>}
              <div className={styles.feed} ref={feed} role="log" aria-label="메시지" tabIndex={0}
                onScroll={(event) => {
                  const area = event.currentTarget;
                  follow.current = area.scrollHeight - area.scrollTop - area.clientHeight < 80;
                }}>
                {history.has_older && <button type="button" className={styles.older} onClick={() => void older()} disabled={loadingOlder}>
                  {loadingOlder ? "불러오는 중…" : "이전 메시지 보기"}
                </button>}
                {!history.messages.length && <p className={styles.empty}>첫 메시지를 보내 보세요.</p>}
                <ul className={styles.messages} aria-label="대화 내용">
                  {history.messages.map((message) => <li key={message.message_id} data-mine={message.mine}>
                    <p><span className="sr-only">{message.mine ? "나" : peer ?? "상대방"} </span>{message.body}</p>
                    <time dateTime={message.created_at}>{seoulTime.format(new Date(message.created_at))}</time>
                  </li>)}
                </ul>
              </div>
              {(error || actionError) && <p className={styles.notice} role="alert">{actionError || error?.message}</p>}
              {chat.can_send ? <ChatComposer send={async (payload) => {
                setActionError("");
                const message = await postApi<Message>(path + "/messages", payload);
                follow.current = true;
                setHistory((current) => current && { ...current, messages: mergeMessages(current.messages, [message]) });
              }} /> : <p className={styles.notice}>게시글이 삭제되어 이전 대화만 볼 수 있어요.</p>}
            </>}
      </section>
    </main>
  );
}
