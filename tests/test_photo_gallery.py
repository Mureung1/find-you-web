from hashlib import sha256
import json
from pathlib import Path
import unittest

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]


class PhotoGallery(unittest.TestCase):
    def test_semantic_targets_resolve_to_public_item_names(self):
        from backend.search_normalization import normalize_catalog_text
        posts = json.loads((ROOT / "backend/fixtures/photo-gallery.json").read_text("utf-8"))
        index = json.loads((ROOT / "public/text-intents-v1.json").read_text("utf-8"))
        names = {normalize_catalog_text(post["name"]) for post in posts}
        self.assertTrue(index)
        for label, vector in index:
            self.assertEqual(len(vector), 768)
            self.assertTrue(any(normalize_catalog_text(label) in name for name in names), label)
        for word in ("키보드", "바지락", "도서관", "노트북"):
            self.assertEqual(normalize_catalog_text(word), word)
        self.assertEqual(normalize_catalog_text("에어팟 맥스"), "헤드폰")
        self.assertEqual(normalize_catalog_text("자동차 키"), "열쇠")
        self.assertEqual(normalize_catalog_text("카드지갑"), "지갑")

    def test_public_photos_match_search_index(self):
        posts = json.loads((ROOT / "backend/fixtures/photo-gallery.json").read_text("utf-8"))
        index = json.loads((ROOT / "src/lib/photo-signatures.json").read_text("utf-8"))
        folder = ROOT / "public/images/photo-examples"
        ids = {post["id"] for post in posts}
        self.assertEqual(len(posts), 486)
        self.assertEqual(len(ids), len(posts))
        self.assertEqual(ids, set(index))
        self.assertEqual(ids, {p.stem for p in folder.glob("*.jpg")})
        seen = {sha256((folder.parent / "test-headphones.jpg").read_bytes()).digest()}
        for key, signature in index.items():
            with self.subTest(key=key):
                path = folder / f"{key}.jpg"
                digest = sha256(path.read_bytes()).digest()
                self.assertNotIn(digest, seen)
                seen.add(digest)
                with Image.open(path) as photo:
                    self.assertLessEqual(max(photo.size), 360)
                    self.assertFalse(photo.getexif())
                    photo.load()
                self.assertEqual(len(signature["vector"]), 512)
                self.assertEqual(len(signature["colors"]), 64)
                self.assertEqual(sum(signature["colors"]), 100)
                self.assertIn(signature["shade"], range(256))
