from collections import OrderedDict
from collections.abc import Iterable
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from itertools import batched
from math import sumprod
from pathlib import Path
from sqlite3 import Connection, Row
from struct import Struct

from PIL import Image, ImageOps

from .images import public_data_thumbnail
from .photo_description import PhotoDescriber
from .seed import DEMO_LOST_POSTS


DEMO_PHOTOS = Path(__file__).resolve().parent.parent / "public" / "images" / "lost-items"
PHOTO_BATCH_SIZE = 8
SIGNATURE_CACHE_SIZE = 1024
REFERENCE_SEARCH_LIMIT = 48
REFERENCE_SIGNATURE = Struct("<64H300s512f")
REFERENCE_SIGNATURE_VERSION = "1"


@dataclass(frozen=True)
class PhotoSignature:
    colors: tuple[int, ...]
    pixels: bytes
    embedding: list[float] | None

    def to_bytes(self) -> bytes:
        if self.embedding is None:
            raise ValueError("Reference photo signature has no OpenCLIP embedding")
        return REFERENCE_SIGNATURE.pack(*self.colors, self.pixels, *self.embedding)

    @classmethod
    def from_bytes(cls, data: bytes) -> "PhotoSignature":
        values = REFERENCE_SIGNATURE.unpack(data)
        return cls(values[:64], values[64], list(values[65:]))


def _signature(photo: bytes, embedding: list[float] | None) -> PhotoSignature:
    with Image.open(BytesIO(photo)) as source:
        square = ImageOps.fit(source.convert("RGB"), (40, 40), method=Image.Resampling.LANCZOS)
    colors = [0] * 64
    rgb = square.tobytes()
    for index in range(0, len(rgb), 3):
        red, green, blue = rgb[index:index + 3]
        colors[(red >> 6) * 16 + (green >> 6) * 4 + (blue >> 6)] += 1
    pixels = square.resize((10, 10), Image.Resampling.BOX).tobytes()
    return PhotoSignature(tuple(colors), pixels, embedding)


def similarity(left: PhotoSignature, right: PhotoSignature) -> float:
    color_distance = sum(abs(a - b) for a, b in zip(left.colors, right.colors, strict=True)) / (2 * 40 * 40)
    structure_distance = sum(abs(a - b) for a, b in zip(left.pixels, right.pixels, strict=True)) / (255 * len(left.pixels))
    appearance = 1 - (0.6 * color_distance + 0.4 * structure_distance)
    if left.embedding is None or right.embedding is None:
        return appearance
    semantic = sumprod(left.embedding, right.embedding)
    return 0.92 * semantic + 0.08 * appearance


class ImageRanker:
    def __init__(self, describer: PhotoDescriber | None):
        self.describer = describer
        self.signatures: OrderedDict[bytes, PhotoSignature] = OrderedDict()

    @property
    def reference_model_key(self) -> str | None:
        if self.describer is None:
            return None
        return f"{REFERENCE_SIGNATURE_VERSION}:{self.describer.model_key}"

    def signatures_for(self, photos: list[bytes]) -> list[PhotoSignature]:
        vectors = self.describer.image_vectors(photos) if self.describer else [None] * len(photos)
        return [_signature(photo, vector) for photo, vector in zip(photos, vectors, strict=True)]

    def rank(
        self, photo: bytes, candidates: Iterable[tuple[str, bytes | PhotoSignature]], *, limit: int | None = None,
    ) -> list[str]:
        query, = self.signatures_for([photo])
        scores: dict[str, float] = {}
        for batch in batched(candidates, PHOTO_BATCH_SIZE):
            images = []
            for item_id, candidate in batch:
                if isinstance(candidate, PhotoSignature):
                    scores[item_id] = similarity(query, candidate)
                else:
                    images.append((item_id, candidate, sha256(candidate).digest()))
            missing = {key: image for _, image, key in images if key not in self.signatures}
            if missing:
                fresh = self.signatures_for(list(missing.values()))
                self.signatures.update(zip(missing, fresh, strict=True))
            for item_id, _, key in images:
                score = similarity(query, self.signatures[key])
                if item_id not in scores or score > scores[item_id]:
                    scores[item_id] = score
                self.signatures.move_to_end(key)
            while len(self.signatures) > SIGNATURE_CACHE_SIZE:
                self.signatures.popitem(last=False)
        return sorted(scores, key=lambda item_id: (-scores[item_id], item_id))[:limit]


def reference_catalog_photos(
    db: Connection, items: list[Row], model_key: str | None,
) -> Iterable[tuple[str, bytes | PhotoSignature]]:
    for ids in batched((item["item_id"] for item in items), 500):
        placeholders = ", ".join("?" for _ in ids)
        rows = db.execute(
            f"""
            SELECT p.item_id, s.signature, CASE WHEN s.signature IS NULL THEN p.content END AS content
            FROM reference_found_photos p
            LEFT JOIN reference_photo_signatures s ON s.item_id = p.item_id AND (? IS NULL OR s.model_key = ?)
            WHERE p.clear_thumbnail = 1 AND p.item_id IN ({placeholders})
            """,
            (model_key, model_key, *ids),
        )
        for row in rows:
            signal = row["signature"]
            yield row["item_id"], PhotoSignature.from_bytes(signal) if signal else public_data_thumbnail(row["content"])


def catalog_photos(
    db: Connection, lost: list[Row], found: list[Row], owner_id: str | None,
) -> Iterable[tuple[str, bytes]]:
    for item in lost:
        item_id = item["item_id"]
        if item["image_kind"]:
            photo = db.execute(
                """SELECT p.content FROM lost_item_images p JOIN items i ON i.item_id = p.item_id
                   WHERE i.item_id = ? AND i.kind = 'lost' AND i.consent_to_publish = 1""",
                (item_id,),
            ).fetchone()
            if photo is not None:
                yield item_id, photo["content"]
            continue
        sample = DEMO_LOST_POSTS.get(item_id)
        if sample and item["owner_id"] is None and item["title"] == sample.title:
            path = DEMO_PHOTOS / sample.photo_file
            if path.is_file():
                yield item_id, path.read_bytes()
    for item in found:
        item_id = item["item_id"]
        photos = db.execute(
            """SELECT p.content FROM item_photos p JOIN items i ON i.item_id = p.item_id
               WHERE i.item_id = ? AND i.kind = 'found' AND i.owner_id = ?""",
            (item_id, owner_id),
        )
        for photo in photos:
            yield item_id, photo["content"]
