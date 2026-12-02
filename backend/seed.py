from datetime import date
from pathlib import Path
from sqlite3 import Connection
from typing import NamedTuple

from .models import PublicExampleSource


class DemoLostPost(NamedTuple):
    location_id: str
    category: str
    title: str
    event_date: str
    status: str
    source: str
    found_on: str
    photo_file: str


# The names and reference dates come from the team's November 2026 police export.
# Locations, loss dates and statuses describe fictional scenarios.
DEMO_LOST_POSTS = {
    "demo-lost-01": DemoLostPost(
        "mapo-seongsan", "electronics", "흰색 무선 이어폰", "2026-11-21", "searching", "portal", "2026-11-07",
        "white-earbuds.webp",
    ),
    "demo-lost-02": DemoLostPost(
        "mapo-yeonnam", "wallet", "갈색 장지갑", "2026-11-20", "searching", "police", "2026-11-04",
        "brown-wallet.webp",
    ),
    "demo-lost-03": DemoLostPost(
        "mapo-sangam", "accessory", "검정색 접이식 우산", "2026-11-20", "searching", "portal", "2026-11-05",
        "black-folding-umbrella.webp",
    ),
    "demo-lost-04": DemoLostPost(
        "mapo-seongsan", "card", "초록색 교통카드", "2026-11-19", "searching", "police", "2026-11-07",
        "green-transit-card.webp",
    ),
    "demo-lost-05": DemoLostPost(
        "seodaemun-sinchon", "bag", "보라색 백팩", "2026-11-18", "returned", "portal", "2026-11-01",
        "purple-backpack.webp",
    ),
    "demo-lost-06": DemoLostPost(
        "mapo-yeonnam", "clothing", "회색 목도리", "2026-11-17", "searching", "portal", "2026-11-07",
        "gray-scarf.webp",
    ),
}
PUBLIC_DATA_SOURCES = {
    "portal": ("경찰청 포털기관 습득물정보", "https://www.data.go.kr/data/15057670/openapi.do"),
    "police": ("경찰청 습득물정보", "https://www.data.go.kr/data/15058696/openapi.do"),
}


def public_example_source(item_id: str, title: str) -> PublicExampleSource | None:
    post = DEMO_LOST_POSTS.get(item_id)
    if post is None or post.title != title:
        return None
    name, url = PUBLIC_DATA_SOURCES[post.source]
    return PublicExampleSource(name=name, url=url, found_on=date.fromisoformat(post.found_on))


def migrate_demo_locations(db: Connection) -> None:
    replacements = [
        ("mapo-seongsan", "haeon-east-library"),
        ("mapo-yeonnam", "haeon-west-library"),
        ("mapo-seongsan", "haeon-east-student-center"),
        ("mapo-sangam", "world-cup-park"),
        ("seodaemun-sinchon", "narae-main-hall"),
    ]
    db.executemany("UPDATE items SET location_id = ? WHERE location_id = ?", replacements)
    db.executemany("DELETE FROM locations WHERE location_id = ?", [(old_id,) for _, old_id in replacements])


def seed_demo(db: Connection) -> None:
    db.executemany(
        "INSERT OR IGNORE INTO locations (location_id, region, dong) VALUES (?, ?, ?)",
        [
            ("mapo-mangwon", "서울 마포구", "망원동"),
            ("mapo-sangam", "서울 마포구", "상암동"),
            ("mapo-seongsan", "서울 마포구", "성산동"),
            ("mapo-yeonnam", "서울 마포구", "연남동"),
            ("seodaemun-sinchon", "서울 서대문구", "신촌동"),
        ],
    )
    db.executemany(
        """
        INSERT INTO items
            (item_id, kind, location_id, category, title, event_date, consent_to_publish, status)
        VALUES (:item_id, 'lost', :location_id, :category, :title, :event_date, 1, :status)
        ON CONFLICT(item_id) DO UPDATE SET
            location_id = excluded.location_id,
            category = excluded.category,
            title = excluded.title,
            event_date = excluded.event_date,
            status = excluded.status
        WHERE items.kind = 'lost' AND items.owner_id IS NULL
        """,
        ({**post._asdict(), "item_id": item_id} for item_id, post in DEMO_LOST_POSTS.items()),
    )
    db.execute(
        """
        INSERT INTO items
            (item_id, kind, location_id, category, title, event_date, features, status, found_summary_public)
        VALUES ('demo-found-01', 'found', 'mapo-seongsan', 'accessory',
                '접이식 우산', '2026-11-21', '손잡이에 별 스티커', 'held', 1)
        ON CONFLICT(item_id) DO UPDATE SET found_summary_public = 1
        WHERE items.kind = 'found' AND items.owner_id IS NULL AND items.title = excluded.title
        """,
    )
    fixture = Path(__file__).with_name("fixtures") / "demo-umbrella.png"
    db.execute(
        """
        INSERT OR IGNORE INTO item_photos (item_id, position, content_type, content)
        VALUES ('demo-found-01', 0, 'image/png', ?)
        """,
        (fixture.read_bytes(),),
    )
    db.execute("INSERT OR IGNORE INTO demo_found_thumbnail_sources (item_id) VALUES ('demo-found-01')")
