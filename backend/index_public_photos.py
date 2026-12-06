"""Cache OpenCLIP signatures for approved public thumbnails in SQLite."""

import argparse
from contextlib import closing
from itertools import batched
from os import cpu_count
from pathlib import Path
from sqlite3 import Connection

from .db import connect, initialize
from .image_search import ImageRanker
from .images import public_data_thumbnail
from .photo_description import PhotoDescriber


def index_photos(db: Connection, ranker: ImageRanker) -> None:
    model_key = ranker.reference_model_key
    if model_key is None:
        raise ValueError("An OpenCLIP model is required to index public photos")
    ids = [row["item_id"] for row in db.execute(
        """
        SELECT p.item_id FROM reference_found_photos p
        LEFT JOIN reference_photo_signatures s ON s.item_id = p.item_id AND s.model_key = ?
        WHERE p.clear_thumbnail = 1 AND s.item_id IS NULL ORDER BY p.item_id
        """,
        (model_key,),
    )]
    indexed = 0
    for batch in batched(ids, 24):
        placeholders = ", ".join("?" for _ in batch)
        rows = db.execute(
            f"SELECT item_id, content FROM reference_found_photos WHERE clear_thumbnail = 1 AND item_id IN ({placeholders})",
            batch,
        ).fetchall()
        if not rows:
            continue
        thumbnails = [public_data_thumbnail(row["content"]) for row in rows]
        signatures = ranker.signatures_for(thumbnails)
        with db:
            result = db.executemany(
                """
                INSERT INTO reference_photo_signatures (item_id, model_key, signature)
                SELECT item_id, ?, ? FROM reference_found_photos
                WHERE item_id = ? AND clear_thumbnail = 1 AND content = ?
                ON CONFLICT(item_id) DO UPDATE SET model_key = excluded.model_key, signature = excluded.signature
                """,
                ((model_key, signature.to_bytes(), row["item_id"], row["content"])
                 for row, signature in zip(rows, signatures, strict=True)),
            )
            indexed += result.rowcount
        if indexed % 240 == 0 or indexed == len(ids):
            print(f"{indexed}/{len(ids)} photos indexed", flush=True)
    print(f"Indexed {indexed} new photos", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    args = parser.parse_args()
    if not args.db.is_file():
        parser.error("The database must already exist")

    import torch

    torch.set_num_threads(min(6, cpu_count() or 1))
    initialize(args.db, with_demo=False)
    ranker = ImageRanker(PhotoDescriber(args.model))
    with closing(connect(args.db)) as db:
        index_photos(db, ranker)


if __name__ == "__main__":
    main()
