"""Route public photo-board conversations to the verified service inbox."""
import json
from hashlib import pbkdf2_hmac
from hmac import compare_digest
from pathlib import Path
from sqlite3 import Connection
from uuid import uuid4


# A verifier, not a login credential. Only use claims returned by Google's ID token verifier.
CONTACT_SALT = bytes.fromhex("5afb5fc0165350882efa8e58bd2a2996")
CONTACT_KEY = "5e10ff961bc631f9a8f7cae6817fac473aa396ae72b63f80722049dd87efb763"
PENDING_SUBJECT = f"reference-author:inbox:{CONTACT_KEY}"


def matches_contact(claims: dict) -> bool:
    address = claims.get("email")
    if claims.get("email_verified") is not True or not isinstance(address, str):
        return False
    address = address.strip().lower()
    if not address.endswith("@gmail.com"):
        return False
    digest = pbkdf2_hmac("sha256", address.encode(), CONTACT_SALT, 600_000)
    return compare_digest(digest.hex(), CONTACT_KEY)


def initialize_gallery(db: Connection) -> None:
    posts = json.loads(Path(__file__).with_name("fixtures").joinpath("photo-gallery.json").read_text("utf-8"))
    db.execute("UPDATE gallery_posts SET active = 0")
    db.executemany(
        """INSERT INTO gallery_posts (item_id, kind, title, active) VALUES (?, ?, ?, 1)
           ON CONFLICT(item_id) DO UPDATE SET kind = excluded.kind, title = excluded.title, active = 1""",
        [(post["id"], post["kind"], f'{post["color"]} {post["name"]}') for post in posts],
    )


def contact_id(db: Connection) -> str | None:
    row = db.execute("SELECT user_id FROM gallery_contacts WHERE contact_key = ?", (CONTACT_KEY,)).fetchone()
    return row["user_id"] if row else None


def recipient(db: Connection) -> str:
    owner = contact_id(db)
    if owner:
        return owner
    # Keep messages sent before the first login in a reserved, non-login account.
    db.execute(
        """INSERT INTO users (user_id, google_sub, display_name) VALUES (?, ?, 'Find you')
           ON CONFLICT(google_sub) DO NOTHING""",
        (str(uuid4()), PENDING_SUBJECT),
    )
    return db.execute("SELECT user_id FROM users WHERE google_sub = ?", (PENDING_SUBJECT,)).fetchone()["user_id"]


def bind_contact(db: Connection, user_id: str) -> None:
    # Pin the first verified Google subject. Never transfer other users' conversations.
    db.execute(
        "INSERT INTO gallery_contacts (contact_key, user_id) VALUES (?, ?) ON CONFLICT(contact_key) DO NOTHING",
        (CONTACT_KEY, user_id),
    )
    if contact_id(db) == user_id:
        db.execute(
            """UPDATE chats SET owner_id = ?
               WHERE gallery_id IS NOT NULL AND visitor_id != ?
                 AND owner_id = (SELECT user_id FROM users WHERE google_sub = ?)""",
            (user_id, user_id, PENDING_SUBJECT),
        )
