from collections import OrderedDict
from collections.abc import Iterable
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from itertools import batched
from pathlib import Path
from sqlite3 import Connection, Row

from PIL import Image, ImageOps

from .photo_description import PhotoDescriber
from .seed import DEMO_LOST_POSTS


DEMO_PHOTOS = Path(__file__).resolve().parent.parent / "public" / "images" / "lost-items"
PHOTO_BATCH_SIZE = 8
SIGNATURE_CACHE_SIZE = 1024


@dataclass(frozen=True)
class PhotoSignature:
    colors: tuple[int, ...]
    pixels: bytes
    embedding: list[float] | None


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
    semantic = sum(a * b for a, b in zip(left.embedding, right.embedding, strict=True))
    return 0.92 * semantic + 0.08 * appearance


class ImageRanker:
    def __init__(self, describer: PhotoDescriber | None):
        self.describer = describer
        self.signatures: OrderedDict[bytes, PhotoSignature] = OrderedDict()

    def _signatures(self, photos: list[bytes]) -> list[PhotoSignature]:
        vectors = self.describer.image_vectors(photos) if self.describer else [None] * len(photos)
        return [_signature(photo, vector) for photo, vector in zip(photos, vectors, strict=True)]

    def rank(self, photo: bytes, candidates: Iterable[tuple[str, bytes]]) -> list[str]:
        query, = self._signatures([photo])
        scores: dict[str, float] = {}
        for batch in batched(candidates, PHOTO_BATCH_SIZE):
            keys = [sha256(image).digest() for _, image in batch]
            missing = {key: image for key, (_, image) in zip(keys, batch, strict=True) if key not in self.signatures}
            if missing:
                fresh = self._signatures(list(missing.values()))
                self.signatures.update(zip(missing, fresh, strict=True))
            for (item_id, _), key in zip(batch, keys, strict=True):
                score = similarity(query, self.signatures[key])
                if item_id not in scores or score > scores[item_id]:
                    scores[item_id] = score
                self.signatures.move_to_end(key)
            while len(self.signatures) > SIGNATURE_CACHE_SIZE:
                self.signatures.popitem(last=False)
        return sorted(scores, key=lambda item_id: (-scores[item_id], item_id))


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
