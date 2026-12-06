"use client";

import { Send } from "lucide-react";
import { type FormEvent, useId, useRef, useState } from "react";
import styles from "./chat-panel.module.css";

type MessagePayload = { body: string; client_id: string };

export function ChatComposer({ send, inline = false }: {
  send: (message: MessagePayload) => Promise<void>;
  inline?: boolean;
}) {
  const inputId = useId();
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const failedMessage = useRef<MessagePayload | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const body = draft.trim();
    if (!body || sending) return;
    const payload = failedMessage.current?.body === body ? failedMessage.current : { body, client_id: crypto.randomUUID() };
    failedMessage.current = payload;
    setSending(true);
    setError("");
    try {
      await send(payload);
      failedMessage.current = null;
      setDraft("");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "메시지를 보내지 못했어요.");
    } finally {
      setSending(false);
    }
  }

  return <>
    {error && <p className={styles.notice} role="alert">{error}</p>}
    <form className={`${styles.composer}${inline ? ` ${styles.inlineComposer}` : ""}`} onSubmit={submit} aria-busy={sending}>
      <label className="sr-only" htmlFor={inputId}>메시지</label>
      <textarea id={inputId} placeholder="메시지를 입력하세요." rows={2} maxLength={1000} autoFocus={inline}
        value={draft} onChange={(event) => setDraft(event.target.value)} disabled={sending} />
      <button className="primary-button" type="submit" disabled={sending || !draft.trim()}>
        <Send size={17} aria-hidden />{sending ? "보내는 중…" : "보내기"}
      </button>
    </form>
  </>;
}
