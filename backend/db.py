import sqlite3
from contextlib import closing
from pathlib import Path

from .models import CATEGORY_LABELS, Category
from .gallery import initialize_gallery
from .neighborhoods import seed_neighborhoods
from .search_normalization import normalize_catalog_text, normalize_text
from .seed import DEMO_LOST_POSTS, migrate_demo_locations, seed_demo


CLAIMS_TABLE = """CREATE TABLE IF NOT EXISTS {table} (
    claim_id TEXT PRIMARY KEY NOT NULL,
    claimant_id TEXT NOT NULL REFERENCES users(user_id),
    location_id TEXT REFERENCES locations(location_id),
    region TEXT,
    category TEXT NOT NULL,
    features TEXT NOT NULL,
    proof TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected', 'returned')),
    created_at TEXT NOT NULL,
    approved_item_id TEXT REFERENCES items(item_id) ON DELETE SET NULL,
    reviewer_id TEXT REFERENCES users(user_id),
    reply TEXT,
    CHECK ((location_id IS NULL) != (region IS NULL)),
    CHECK (status != 'approved' OR approved_item_id IS NOT NULL)
)"""
CLAIMS_INDEXES = (
    "CREATE UNIQUE INDEX IF NOT EXISTS approved_claim_item ON claims(approved_item_id) WHERE status = 'approved'",
    "CREATE INDEX IF NOT EXISTS claims_by_user ON claims(claimant_id, created_at DESC)",
    "CREATE INDEX IF NOT EXISTS claims_by_status ON claims(status, created_at)",
)


SCHEMA = f"""
CREATE TABLE IF NOT EXISTS locations (
    location_id TEXT PRIMARY KEY NOT NULL,
    region TEXT NOT NULL,
    dong TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY NOT NULL,
    google_sub TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY NOT NULL,
    user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    expires_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires_at);

CREATE TABLE IF NOT EXISTS items (
    item_id TEXT PRIMARY KEY NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('lost', 'found')),
    location_id TEXT NOT NULL REFERENCES locations(location_id),
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    event_date TEXT NOT NULL,
    features TEXT,
    description TEXT NOT NULL DEFAULT '',
    consent_to_publish INTEGER NOT NULL DEFAULT 0 CHECK (consent_to_publish IN (0, 1)),
    found_summary_public INTEGER NOT NULL DEFAULT 0 CHECK (found_summary_public IN (0, 1)),
    status TEXT NOT NULL,
    owner_id TEXT REFERENCES users(user_id),
    CHECK (
        (kind = 'lost' AND features IS NULL AND status IN ('searching', 'returned')) OR
        (kind = 'found' AND features IS NOT NULL AND consent_to_publish = 0 AND status IN ('held', 'returned'))
    )
);

CREATE TABLE IF NOT EXISTS item_photos (
    item_id TEXT NOT NULL REFERENCES items(item_id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    content_type TEXT NOT NULL,
    content BLOB NOT NULL,
    PRIMARY KEY (item_id, position)
);

CREATE TABLE IF NOT EXISTS lost_item_images (
    item_id TEXT PRIMARY KEY NOT NULL REFERENCES items(item_id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('uploaded', 'illustration')),
    content BLOB NOT NULL
);

CREATE TABLE IF NOT EXISTS gallery_contacts (
    contact_key TEXT PRIMARY KEY NOT NULL,
    user_id TEXT NOT NULL REFERENCES users(user_id)
);

CREATE TABLE IF NOT EXISTS gallery_posts (
    item_id TEXT PRIMARY KEY NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('found', 'lost')),
    title TEXT NOT NULL,
    active INTEGER NOT NULL CHECK(active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS chats (
    chat_id TEXT PRIMARY KEY NOT NULL,
    item_id TEXT REFERENCES items(item_id) ON DELETE SET NULL,
    reference_item_id TEXT REFERENCES reference_found_items(item_id) ON DELETE SET NULL
        CHECK (reference_item_id IS NULL OR item_id IS NULL),
    item_title TEXT NOT NULL,
    owner_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    visitor_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    updated_at TEXT NOT NULL,
    CHECK (owner_id != visitor_id),
    UNIQUE (item_id, visitor_id)
);

CREATE INDEX IF NOT EXISTS chats_by_owner ON chats(owner_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS chats_by_visitor ON chats(visitor_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS chat_messages (
    message_id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id TEXT NOT NULL REFERENCES chats(chat_id) ON DELETE CASCADE,
    sender_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    client_id TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (chat_id, sender_id, client_id)
);

CREATE INDEX IF NOT EXISTS chat_messages_by_chat ON chat_messages(chat_id, message_id);

{CLAIMS_TABLE.format(table="claims")};

CREATE TABLE IF NOT EXISTS claim_candidates (
    claim_id TEXT NOT NULL REFERENCES claims(claim_id) ON DELETE CASCADE,
    item_id TEXT NOT NULL REFERENCES items(item_id) ON DELETE CASCADE,
    PRIMARY KEY (claim_id, item_id)
);

{";\n".join(CLAIMS_INDEXES)};
CREATE INDEX IF NOT EXISTS claim_candidates_by_item ON claim_candidates(item_id);

CREATE TABLE IF NOT EXISTS imported_items (
    dataset_id TEXT NOT NULL,
    record_id TEXT NOT NULL,
    item_id TEXT NOT NULL UNIQUE REFERENCES items(item_id) ON DELETE CASCADE,
    PRIMARY KEY (dataset_id, record_id)
);

CREATE TABLE IF NOT EXISTS reference_found_items (
    item_id TEXT PRIMARY KEY NOT NULL,
    source_record_id TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    region TEXT NOT NULL,
    event_date TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reference_found_photos (
    item_id TEXT PRIMARY KEY NOT NULL REFERENCES reference_found_items(item_id) ON DELETE CASCADE,
    content BLOB NOT NULL,
    clear_thumbnail INTEGER NOT NULL DEFAULT 0 CHECK (clear_thumbnail IN (0, 1))
);

CREATE TABLE IF NOT EXISTS catalog_settings (
    name TEXT PRIMARY KEY NOT NULL
);

CREATE TABLE IF NOT EXISTS reference_photo_signatures (
    item_id TEXT PRIMARY KEY NOT NULL REFERENCES reference_found_photos(item_id) ON DELETE CASCADE,
    model_key TEXT NOT NULL,
    signature BLOB NOT NULL
);

CREATE TRIGGER IF NOT EXISTS invalidate_reference_photo_signature
AFTER UPDATE OF content ON reference_found_photos
WHEN NEW.content IS NOT OLD.content
BEGIN
    DELETE FROM reference_photo_signatures WHERE item_id = OLD.item_id;
END;

CREATE TABLE IF NOT EXISTS demo_found_thumbnail_sources (
    item_id TEXT PRIMARY KEY NOT NULL REFERENCES items(item_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS reference_found_by_date ON reference_found_items(event_date DESC, item_id);

CREATE INDEX IF NOT EXISTS public_items_date ON items(event_date DESC, item_id)
    WHERE kind = 'lost' AND consent_to_publish = 1;

CREATE INDEX IF NOT EXISTS held_items_location ON items(location_id, category)
    WHERE kind = 'found' AND status = 'held';
"""


def connect(path: Path) -> sqlite3.Connection:
    # FastAPI can run dependency setup, the handler, and cleanup on different worker threads.
    db = sqlite3.connect(path, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.create_function("normalize_text", 1, normalize_text, deterministic=True)
    db.create_function("normalize_catalog_text", 1, normalize_catalog_text, deterministic=True)
    db.create_function("category_label", 1, lambda value: CATEGORY_LABELS.get(value, value), deterministic=True)
    return db


def public_data_published(db: sqlite3.Connection) -> bool:
    return db.execute("SELECT 1 FROM catalog_settings WHERE name = 'publish_public_data'").fetchone() is not None


def migrate_claim_scope(db: sqlite3.Connection) -> None:
    def has_region() -> bool:
        return any(row["name"] == "region" for row in db.execute("PRAGMA table_info(claims)"))

    if has_region():
        return
    # Rebuild claims without cascading the old table's deletion to claim_candidates.
    db.execute("PRAGMA foreign_keys = OFF")
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            if has_region():
                return
            fields = "claim_id, claimant_id, location_id, category, features, proof, status, created_at, approved_item_id, reviewer_id, reply"
            db.execute(CLAIMS_TABLE.format(table="claims_with_scope"))
            db.execute(f"INSERT INTO claims_with_scope ({fields}) SELECT {fields} FROM claims")
            db.execute("DROP TABLE claims")
            db.execute("ALTER TABLE claims_with_scope RENAME TO claims")
            for statement in CLAIMS_INDEXES:
                db.execute(statement)
            if (db.execute("PRAGMA foreign_key_check(claims)").fetchone()
                    or db.execute("PRAGMA foreign_key_check(claim_candidates)").fetchone()):
                raise sqlite3.IntegrityError("Claim references could not be preserved")
    finally:
        db.execute("PRAGMA foreign_keys = ON")


def initialize(path: Path, *, with_demo: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect(path)) as db, db:
        db.executescript(SCHEMA)
        migrate_claim_scope(db)
        db.execute("BEGIN IMMEDIATE")
        columns = {row["name"] for row in db.execute("PRAGMA table_info(locations)")}
        legacy = "place" in columns
        if legacy:
            db.execute("ALTER TABLE locations RENAME COLUMN place TO dong")
        item_columns = {row["name"] for row in db.execute("PRAGMA table_info(items)")}
        if "owner_id" not in item_columns:
            db.execute("ALTER TABLE items ADD COLUMN owner_id TEXT REFERENCES users(user_id)")
        if "description" not in item_columns:
            db.execute("ALTER TABLE items ADD COLUMN description TEXT NOT NULL DEFAULT ''")
        if "found_summary_public" not in item_columns:
            db.execute("""
                ALTER TABLE items ADD COLUMN found_summary_public INTEGER NOT NULL DEFAULT 0
                CHECK (found_summary_public IN (0, 1))
            """)
        chat_columns = {row["name"] for row in db.execute("PRAGMA table_info(chats)")}
        if "reference_item_id" not in chat_columns:
            db.execute("""
                ALTER TABLE chats ADD COLUMN reference_item_id TEXT
                REFERENCES reference_found_items(item_id) ON DELETE SET NULL
                CHECK (reference_item_id IS NULL OR item_id IS NULL)
            """)
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS chats_by_reference ON chats(reference_item_id, visitor_id)")
        if "gallery_id" not in chat_columns:
            db.execute("""
                ALTER TABLE chats ADD COLUMN gallery_id TEXT REFERENCES gallery_posts(item_id)
                CHECK (gallery_id IS NULL OR (item_id IS NULL AND reference_item_id IS NULL))
            """)
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS chats_by_gallery ON chats(gallery_id, visitor_id)")
        initialize_gallery(db)
        photo_columns = {row["name"] for row in db.execute("PRAGMA table_info(reference_found_photos)")}
        if "clear_thumbnail" not in photo_columns:
            db.execute("""
                ALTER TABLE reference_found_photos ADD COLUMN clear_thumbnail INTEGER NOT NULL DEFAULT 0
                CHECK (clear_thumbnail IN (0, 1))
            """)
        db.execute("CREATE INDEX IF NOT EXISTS items_by_owner ON items(owner_id, event_date DESC)")
        db.execute("""
            CREATE INDEX IF NOT EXISTS public_found_by_date ON items(event_date DESC, item_id)
            WHERE kind = 'found' AND found_summary_public = 1
        """)
        seed_neighborhoods(db)
        if legacy:
            migrate_demo_locations(db)
        if with_demo and not public_data_published(db):
            seed_demo(db)


def public_lost_items(
    db: sqlite3.Connection, query: str, region: str | None, location_id: str | None, category: Category | None,
    *, include_examples: bool = True,
) -> list[sqlite3.Row]:
    conditions = ["i.kind = 'lost'", "i.consent_to_publish = 1"]
    values: list[str] = []
    if not include_examples:
        placeholders = ", ".join("?" for _ in DEMO_LOST_POSTS)
        conditions.append(f"(i.owner_id IS NOT NULL OR i.item_id NOT IN ({placeholders}))")
        values.extend(DEMO_LOST_POSTS)
    apply_catalog_filters(conditions, values, query, region, location_id, category)
    return db.execute(
        f"""
        SELECT i.item_id, i.title, i.category, i.event_date, i.status, i.owner_id, l.location_id, l.region, l.dong,
               (SELECT p.kind FROM lost_item_images p WHERE p.item_id = i.item_id) AS image_kind
        FROM items i JOIN locations l ON i.location_id = l.location_id
        WHERE {' AND '.join(conditions)}
        ORDER BY i.event_date DESC, i.item_id
        """,
        values,
    ).fetchall()


def public_lost_item(db: sqlite3.Connection, item_id: str) -> sqlite3.Row | None:
    return db.execute(
        """
        SELECT i.item_id, i.title, i.category, i.event_date, i.status, i.owner_id,
               i.description, l.location_id, l.region, l.dong, p.kind AS image_kind
        FROM items i JOIN locations l ON i.location_id = l.location_id
        LEFT JOIN lost_item_images p ON i.item_id = p.item_id
        WHERE i.item_id = ? AND i.kind = 'lost' AND i.consent_to_publish = 1
        """,
        (item_id,),
    ).fetchone()


def found_catalog_items(
    db: sqlite3.Connection, query: str, region: str | None, location_id: str | None, category: Category | None,
    *, owner_id: str | None = None, include_references: bool = False, include_demo_thumbnails: bool = False,
    require_clear_thumbnail: bool = False,
    categories: tuple[Category, ...] = (), limit: int | None = None, offset: int = 0,
    item_id: str | None = None,
) -> list[sqlite3.Row]:
    visibility = "i.found_summary_public = 1" if owner_id is None else "i.owner_id = ?"
    values: list[str] = [] if owner_id is None else [owner_id]
    demo_thumbnail = """i.owner_id IS NULL AND EXISTS (
        SELECT 1 FROM demo_found_thumbnail_sources t JOIN item_photos p USING (item_id)
        WHERE t.item_id = i.item_id
    )""" if include_demo_thumbnails and owner_id is None else "0"
    catalog = f"""
        SELECT i.item_id, i.title, i.category, i.event_date, i.status, l.location_id, l.region, l.dong, i.owner_id,
               i.found_summary_public = 1 AND i.owner_id IS NOT NULL AS contactable,
               {demo_thumbnail} AS has_thumbnail
        FROM items i JOIN locations l ON i.location_id = l.location_id
        WHERE i.kind = 'found' AND {visibility}
    """
    if include_references and owner_id is None:
        catalog += """
            UNION ALL
            SELECT item_id, title, category, event_date, 'reference',
                   'reference-region:' || region, region, '동네 미상', NULL,
                   clear_thumbnail = 1 AND EXISTS (
                       SELECT 1 FROM catalog_settings WHERE name = 'publish_public_data'
                   ), 1
            FROM reference_found_items JOIN reference_found_photos USING (item_id)
        """
        if require_clear_thumbnail:
            catalog += " WHERE clear_thumbnail = 1"
    conditions: list[str] = []
    apply_catalog_filters(conditions, values, query, region, location_id, category, location_alias="i")
    if item_id is not None:
        conditions.append("i.item_id = ?")
        values.append(item_id)
    if categories:
        conditions.append(f"i.category IN ({', '.join('?' for _ in categories)})")
        values.extend(categories)
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    return db.execute(
        f"SELECT i.* FROM ({catalog}) i {where} ORDER BY i.event_date DESC, i.item_id LIMIT ? OFFSET ?",
        (*values, -1 if limit is None else limit, offset),
    ).fetchall()


def apply_catalog_filters(
    conditions: list[str], values: list[str], query: str, region: str | None, location_id: str | None,
    category: Category | None, *, location_alias: str = "l",
) -> None:
    for column, value in [(f"{location_alias}.region", region), ("i.location_id", location_id), ("i.category", category)]:
        if value:
            conditions.append(f"{column} = ?")
            values.append(value)

    searchable_text = f"""replace(normalize_catalog_text(
        i.title || ' ' || category_label(i.category) || ' ' || {location_alias}.region || ' ' || {location_alias}.dong
    ), ' ', '')"""
    for word in dict.fromkeys(normalize_catalog_text(query).split()):
        conditions.append(f"instr({searchable_text}, ?) > 0")
        values.append(word)
