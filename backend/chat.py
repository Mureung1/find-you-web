from datetime import datetime, timezone
from sqlite3 import Connection, Row
from typing import Annotated, Literal
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, StringConstraints

from . import auth, gallery
from .claims import ensure_item_editable, remove_pending_candidate
from .db import public_data_published
from .dependencies import DB, write_transaction


router = APIRouter(prefix="/api", tags=["chat"])
MESSAGE_PAGE = 50


class ChatStart(BaseModel):
    chat_id: str


class ChatLookup(BaseModel):
    chat_id: str | None


class ChatSummary(BaseModel):
    chat_id: str
    public_item_id: str | None
    public_item_kind: Literal["lost", "found"] | None
    item_title: str
    peer_name: str | None
    can_send: bool
    item_kind: Literal["lost", "found"] | None
    item_status: Literal["searching", "held", "returned"] | None
    completion: Literal["available", "review"] | None
    latest_message: str | None
    updated_at: datetime


class ChatMessage(BaseModel):
    message_id: int
    body: str
    mine: bool
    created_at: datetime


class ChatPage(BaseModel):
    chat: ChatSummary
    messages: list[ChatMessage]
    has_older: bool


class SendMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    client_id: UUID


PUBLIC_POST = "((i.kind = 'lost' AND i.consent_to_publish = 1) OR (i.kind = 'found' AND i.found_summary_public = 1))"
ChatPostColumn = Literal["item_id", "reference_item_id", "gallery_id"]


CHAT_SUMMARY_QUERY = f"""
    SELECT c.chat_id, c.item_title, c.updated_at,
           CASE WHEN c.gallery_id IS NOT NULL AND c.visitor_id = :actor
                THEN NULL ELSE peer.display_name END AS peer_name,
           i.item_id IS NOT NULL OR public_reference.item_id IS NOT NULL OR g.item_id IS NOT NULL AS can_send,
           COALESCE(i.kind, g.kind, CASE WHEN c.reference_item_id IS NOT NULL THEN 'found' END) AS item_kind,
           i.status AS item_status,
           CASE WHEN i.owner_id = :actor AND i.status IN ('searching', 'held') THEN
               CASE WHEN EXISTS (
                   SELECT 1 FROM claims c2 WHERE c2.approved_item_id = i.item_id AND c2.status = 'approved'
               ) THEN 'review' ELSE 'available' END
           END AS completion,
           CASE WHEN {PUBLIC_POST} THEN i.item_id ELSE COALESCE(g.item_id, public_reference.item_id) END AS public_item_id,
           CASE WHEN {PUBLIC_POST} THEN i.kind WHEN public_reference.item_id IS NOT NULL THEN 'found'
                ELSE g.kind END AS public_item_kind,
           substr(latest.body, 1, 120) AS latest_message
    FROM chats c
    JOIN users peer ON peer.user_id = CASE WHEN c.owner_id = :actor THEN c.visitor_id ELSE c.owner_id END
    LEFT JOIN items i ON i.item_id = c.item_id
    LEFT JOIN gallery_posts g ON g.item_id = c.gallery_id AND g.active = 1
    LEFT JOIN reference_found_photos public_reference ON public_reference.item_id = c.reference_item_id
        AND public_reference.clear_thumbnail = 1
        AND EXISTS (SELECT 1 FROM catalog_settings WHERE name = 'publish_public_data')
    LEFT JOIN chat_messages latest ON latest.message_id = (
        SELECT m.message_id FROM chat_messages m WHERE m.chat_id = c.chat_id ORDER BY m.message_id DESC LIMIT 1
    )
    WHERE (c.owner_id = :actor OR c.visitor_id = :actor)
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _require_chat(db: Connection, chat_id: str, actor: str) -> ChatSummary:
    row = db.execute(
        CHAT_SUMMARY_QUERY + " AND c.chat_id = :chat_id",
        {"actor": actor, "chat_id": chat_id},
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="채팅방을 찾을 수 없어요.")
    return ChatSummary(**dict(row))


def _message(row: Row, actor: str) -> ChatMessage:
    return ChatMessage(
        message_id=row["message_id"], body=row["body"], created_at=row["created_at"],
        mine=row["sender_id"] == actor,
    )


@router.get("/lost-items/{item_id}/chat")
def find_lost_chat(item_id: str, request: Request, db: DB) -> ChatLookup:
    return _find_chat(item_id, "lost", request, db)


@router.get("/found-items/{item_id}/chat")
def find_found_chat(item_id: str, request: Request, db: DB) -> ChatLookup:
    return _find_chat(item_id, "found", request, db)


def _find_chat(item_id: str, kind: Literal["lost", "found"], request: Request, db: Connection) -> ChatLookup:
    actor = auth.require_user(request, db)["user_id"]
    _, post_column = _chat_post(db, item_id, kind, actor)
    row = db.execute(
        f"""SELECT c.chat_id FROM chats c WHERE c.{post_column} = ? AND c.visitor_id = ?
            AND EXISTS (SELECT 1 FROM chat_messages m WHERE m.chat_id = c.chat_id)""",
        (item_id, actor),
    ).fetchone()
    return ChatLookup(chat_id=row["chat_id"] if row else None)


def _chat_post(db: Connection, item_id: str, kind: Literal["lost", "found"], actor: str) -> tuple[Row, ChatPostColumn]:
    post = db.execute(
        f"""SELECT i.title, i.owner_id FROM items i
            WHERE i.item_id = ? AND i.kind = ? AND {PUBLIC_POST}""",
        (item_id, kind),
    ).fetchone()
    if post is not None and post["owner_id"] is not None:
        if post["owner_id"] == actor:
            raise HTTPException(status_code=409, detail="내가 작성한 글의 대화는 채팅 목록에서 확인할 수 있어요.")
        return post, "item_id"
    if post is None:
        board_post = db.execute(
            "SELECT title FROM gallery_posts WHERE item_id = ? AND kind = ? AND active = 1",
            (item_id, kind),
        ).fetchone()
        if board_post is not None:
            if gallery.contact_id(db) == actor:
                raise HTTPException(status_code=409, detail="이 글의 문의는 채팅 목록에서 확인할 수 있어요.")
            return board_post, "gallery_id"
    if post is None and kind == "found" and public_data_published(db):
        reference = db.execute(
            """SELECT r.title FROM reference_found_items r JOIN reference_found_photos p USING (item_id)
               WHERE r.item_id = ? AND p.clear_thumbnail = 1""",
            (item_id,),
        ).fetchone()
        if reference is not None:
            return reference, "reference_item_id"
    raise HTTPException(status_code=404, detail="채팅할 수 있는 게시글을 찾을 수 없어요.")


def _reference_author(db: Connection, item_id: str) -> str:
    subject = f"{auth.REFERENCE_AUTHOR_PREFIX}{item_id}"
    owner_id = str(uuid5(NAMESPACE_URL, f"find-you:{subject}"))
    db.execute(
        "INSERT INTO users (user_id, google_sub, display_name) VALUES (?, ?, ?) ON CONFLICT(user_id) DO NOTHING",
        (owner_id, subject, f"가상 작성자 {item_id[:8]}"),
    )
    return owner_id


@router.post("/lost-items/{item_id}/chat", status_code=201)
def start_lost_chat(item_id: str, message: SendMessage, request: Request, db: DB) -> ChatStart:
    return _start_chat(item_id, "lost", message, request, db)


@router.post("/found-items/{item_id}/chat", status_code=201)
def start_found_chat(item_id: str, message: SendMessage, request: Request, db: DB) -> ChatStart:
    return _start_chat(item_id, "found", message, request, db)


def _start_chat(
    item_id: str, kind: Literal["lost", "found"], message: SendMessage, request: Request, db: Connection,
) -> ChatStart:
    actor = auth.require_user(request, db, write=True)["user_id"]
    with write_transaction(db):
        post, post_column = _chat_post(db, item_id, kind, actor)
        if post_column == "gallery_id":
            owner_id = gallery.recipient(db)
        elif post_column == "reference_item_id":
            owner_id = _reference_author(db, item_id)
        else:
            owner_id = post["owner_id"]
        db.execute(
            f"""INSERT INTO chats (chat_id, {post_column}, item_title, owner_id, visitor_id, updated_at)
                VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT({post_column}, visitor_id) DO NOTHING""",
            (str(uuid4()), item_id, post["title"], owner_id, actor, _now()),
        )
        row = db.execute(
            f"SELECT chat_id FROM chats WHERE {post_column} = ? AND visitor_id = ?", (item_id, actor),
        ).fetchone()
        _store_message(db, row["chat_id"], actor, message)
    return ChatStart(chat_id=row["chat_id"])


@router.get("/chats")
def inbox(request: Request, db: DB) -> list[ChatSummary]:
    actor = auth.require_user(request, db)["user_id"]
    rows = db.execute(
        CHAT_SUMMARY_QUERY
        + " AND latest.message_id IS NOT NULL ORDER BY c.updated_at DESC, c.chat_id",
        {"actor": actor},
    )
    return [ChatSummary(**dict(row)) for row in rows]


@router.get("/chats/{chat_id}")
def history(
    chat_id: str, request: Request, db: DB,
    after: Annotated[int | None, Query(ge=0)] = None,
    before: Annotated[int | None, Query(gt=0)] = None,
) -> ChatPage:
    if before is not None and after is not None:
        raise HTTPException(status_code=422, detail="메시지 조회 범위를 확인해 주세요.")
    actor = auth.require_user(request, db)["user_id"]
    chat = _require_chat(db, chat_id, actor)
    limit = MESSAGE_PAGE + 1
    if after is not None:
        rows = db.execute(
            """SELECT * FROM chat_messages WHERE chat_id = ? AND message_id > ?
               ORDER BY message_id LIMIT ?""",
            (chat_id, after, MESSAGE_PAGE),
        ).fetchall()
        return ChatPage(chat=chat, messages=[_message(row, actor) for row in rows], has_older=False)
    rows = db.execute(
        """SELECT * FROM chat_messages WHERE chat_id = ? AND (? IS NULL OR message_id < ?)
           ORDER BY message_id DESC LIMIT ?""",
        (chat_id, before, before, limit),
    ).fetchall()
    return ChatPage(
        chat=chat, messages=[_message(row, actor) for row in reversed(rows[:MESSAGE_PAGE])],
        has_older=len(rows) == limit,
    )


@router.post("/chats/{chat_id}/complete-item")
def complete_item(chat_id: str, request: Request, db: DB) -> ChatSummary:
    actor = auth.require_user(request, db, write=True)["user_id"]
    with write_transaction(db):
        post = db.execute(
            """
            SELECT c.owner_id AS author, i.owner_id, i.item_id, i.kind, i.status
            FROM chats c LEFT JOIN items i ON i.item_id = c.item_id
            WHERE c.chat_id = ? AND (c.owner_id = ? OR c.visitor_id = ?)
            """,
            (chat_id, actor, actor),
        ).fetchone()
        if post is None:
            raise HTTPException(status_code=404, detail="채팅방을 찾을 수 없어요.")
        if post["author"] != actor:
            raise HTTPException(status_code=403, detail="게시글을 등록한 사람만 상태를 변경할 수 있어요.")
        if post["item_id"] is None:
            raise HTTPException(status_code=409, detail="삭제된 게시글의 상태는 변경할 수 없어요.")
        if post["owner_id"] != actor:
            raise HTTPException(status_code=403, detail="게시글을 등록한 사람만 상태를 변경할 수 있어요.")
        if post["status"] != "returned":
            item_id = post["item_id"]
            ensure_item_editable(db, item_id)
            db.execute("UPDATE items SET status = 'returned' WHERE item_id = ?", (item_id,))
            if post["kind"] == "found":
                remove_pending_candidate(db, item_id)
        return _require_chat(db, chat_id, actor)


@router.post("/chats/{chat_id}/messages", status_code=201)
def send(chat_id: str, message: SendMessage, request: Request, db: DB) -> ChatMessage:
    actor = auth.require_user(request, db, write=True)["user_id"]
    with write_transaction(db):
        return _store_message(db, chat_id, actor, message)


def _store_message(db: Connection, chat_id: str, actor: str, message: SendMessage) -> ChatMessage:
    chat = _require_chat(db, chat_id, actor)
    client_id = str(message.client_id)
    existing = db.execute(
        "SELECT * FROM chat_messages WHERE chat_id = ? AND sender_id = ? AND client_id = ?",
        (chat_id, actor, client_id),
    ).fetchone()
    if existing is not None:
        if existing["body"] != message.body:
            raise HTTPException(status_code=409, detail="이미 전송한 요청이에요. 새 메시지로 보내 주세요.")
        return _message(existing, actor)
    if not chat.can_send:
        raise HTTPException(status_code=409, detail="삭제된 게시글의 채팅에는 새 메시지를 보낼 수 없어요.")
    now = _now()
    row = db.execute(
        """INSERT INTO chat_messages (chat_id, sender_id, client_id, body, created_at)
           VALUES (?, ?, ?, ?, ?) RETURNING *""",
        (chat_id, actor, client_id, message.body, now),
    ).fetchone()
    db.execute("UPDATE chats SET updated_at = ? WHERE chat_id = ?", (now, chat_id))
    return _message(row, actor)
