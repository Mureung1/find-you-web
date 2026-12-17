import json
import socket
import unittest
from hashlib import pbkdf2_hmac
from base64 import b64encode
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen
from uuid import uuid4

import uvicorn
from PIL import ExifTags, Image

from backend import auth, gallery
from backend.db import connect, initialize
from backend.models import Category, PhotoDescription
from backend.team_data import evaluate_dataset, import_dataset
from backend.team_evaluation import evaluate as evaluate_team_export


ORIGIN = "http://localhost:3000"
FEATURES = "손잡이에 별 스티커"
QUERY = {"location_id": "mapo-seongsan", "category": "accessory", "features": "스티커 별 손잡이에"}


def test_photo(*, captured: str | None = None, format: str = "JPEG", color: str = "green") -> bytes:
    image = Image.new("RGB", (8, 8), color)
    exif = image.getexif()
    exif[ExifTags.Base.Model] = "Private camera information"
    exif[ExifTags.Base.DateTime] = "2025:12:13 18:02:34"
    if captured is not None:
        exif[ExifTags.IFD.Exif] = {ExifTags.Base.DateTimeOriginal: captured}
    buffer = BytesIO()
    image.save(buffer, format=format, exif=exif)
    return buffer.getvalue()


class LiveAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = cls.enterClassContext(TemporaryDirectory())
        cls.db_path = Path(work) / "api.sqlite3"
        initialize(cls.db_path)
        cls.tokens = {}
        with closing(connect(cls.db_path)) as db:
            for name in ("finder", "claimant", "other", "reviewer"):
                cls.tokens[name] = auth.start_session(db, name, name, None)
            reviewer = auth.current_user(db, cls.tokens["reviewer"])["user_id"]

        cls.enterClassContext(patch.dict("os.environ", {
            "FIND_YOU_DB_PATH": str(cls.db_path),
            "FIND_YOU_GOOGLE_CLIENT_ID": "test.apps.googleusercontent.com",
            "FIND_YOU_AUTH_ORIGIN": ORIGIN,
            "FIND_YOU_ADMIN_USER_IDS": reviewer,
            "FIND_YOU_LIVE": "0",
            "FIND_YOU_TEXT_MODEL_PATH": "",
            "FIND_YOU_PHOTO_MODEL_PATH": "",
        }))
        listener = cls.enterClassContext(socket.socket())
        listener.bind(("127.0.0.1", 0))
        cls.api = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config("backend.main:app", log_level="error", ws="none"))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join, 5)
        cls.addClassCleanup(setattr, server, "should_exit", True)
        deadline = monotonic() + 5
        while not server.started and thread.is_alive() and monotonic() < deadline:
            sleep(0.02)
        if not server.started:
            raise RuntimeError("Isolated FastAPI server did not start")

    def request(self, path, *, actor=None, method="GET", body=None, code=200, origin=ORIGIN, media=None, extra_headers=None):
        headers = {"Origin": origin, **(extra_headers or {})}
        if actor:
            headers["Cookie"] = f"{auth.SESSION_COOKIE}={self.tokens[actor]}"
        if body is not None:
            headers["Content-Type"] = media or "application/json"
            if media is None:
                body = json.dumps(body).encode()
        request = Request(self.api + path, method=method, headers=headers, data=body)
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            content = response.read()
            self.assertEqual(response.status, code, (method, path, content[:400]))
            if response.headers.get_content_type() == "application/json":
                self.assertIn("no-store", response.headers.get("Cache-Control", ""))
                return json.loads(content)
            return content, response.headers

    def test_gallery_inbox_accepts_only_verified_contact_and_keeps_visitors_separate(self):
        self.assertTrue(self.request("/api/auth/session")["gallery_chat_available"])
        with closing(connect(self.db_path)) as db:
            for role in ("buyer1", "buyer2", "contact", "unrelated"):
                self.tokens[role] = auth.start_session(db, role, role, None)
        path = "/api/found-items/photo-01/chat"
        self.request(path, code=401)
        self.request("/api/lost-items/photo-01/chat", actor="buyer1", code=404)
        self.request("/api/found-items/photo-9999/chat", actor="buyer1", code=404)
        self.assertEqual(self.request("/api/lost-items/photo-184/chat", actor="buyer1"), {"chat_id": None})
        self.assertEqual(self.request(path, actor="buyer1"), {"chat_id": None})
        message = {"body": "우산을 찾고 있습니다.", "client_id": str(uuid4())}
        self.request(path, method="POST", body=message, actor="buyer1", origin="https://other.test", code=403)
        room = self.request(path, method="POST", body=message, actor="buyer1", code=201)
        self.assertEqual(self.request(path, method="POST", body=message, actor="buyer1", code=201), room)
        history = "/api/chats/" + room["chat_id"]
        self.request(history, actor="contact", code=404)
        self.request(history, actor="buyer2", code=404)
        self.assertIsNone(self.request(history, actor="buyer1")["chat"]["peer_name"])

        claims = {"sub": "contact", "name": "담당자", "email": "board-test@gmail.com", "email_verified": True}
        digest = pbkdf2_hmac("sha256", claims["email"].encode(), gallery.CONTACT_SALT, 600_000).hex()
        with patch.object(gallery, "CONTACT_KEY", digest), patch.object(auth, "verify_oauth2_token", return_value=claims):
            self.assertFalse(gallery.matches_contact({**claims, "email_verified": False}))
            self.assertFalse(gallery.matches_contact({**claims, "email": "unrelated@gmail.com"}))
            subject, name, verified = auth.verify_google_identity("mock-credential", "client")
        self.assertTrue(verified)
        with closing(connect(self.db_path)) as db:
            self.tokens["contact"] = auth.start_session(db, subject, name, None, gallery_contact=verified)
            self.tokens["unrelated"] = auth.start_session(db, "unrelated", "other", None, gallery_contact=True)
        self.request(history, actor="unrelated", code=404)
        self.assertTrue(self.request("/api/auth/session", actor="contact")["user"]["is_gallery_contact"])
        self.request(path, actor="contact", code=409)
        inbox, = self.request("/api/chats", actor="contact")
        self.assertEqual(inbox["peer_name"], "buyer1")
        self.assertIsNone(self.request("/api/chats", actor="buyer1")[0]["peer_name"])
        self.assertEqual((inbox["public_item_kind"], inbox["public_item_id"]), ("found", "photo-01"))
        self.assertIsNone(inbox["completion"])
        reply = {"body": "확인해 볼게요.", "client_id": str(uuid4())}
        self.request(history + "/messages", actor="contact", method="POST", body=reply, code=201)
        received = self.request(history, actor="buyer1")["messages"]
        self.assertEqual([row["mine"] for row in received], [True, False])
        self.assertEqual(received[-1]["body"], reply["body"])
        second = self.request(path, method="POST", body=message, actor="buyer2", code=201)
        self.assertNotEqual(room, second)
        self.request(history, actor="buyer2", code=404)
        self.request("/api/lost-items/photo-02/chat", actor="buyer1", method="POST", body=reply, code=201)
        self.assertEqual(len(self.request("/api/chats", actor="contact")), 3)

    def test_photo_description_uses_registration_access_and_does_not_save_photo(self):
        path = "/api/photo-description"
        photo = {"method": "POST", "body": test_photo(), "media": "image/jpeg"}
        with closing(connect(self.db_path)) as db:
            stored_photos = db.execute("SELECT COUNT(*) FROM item_photos").fetchone()[0]
        self.assertFalse(self.request("/api/auth/session")["photo_description_available"])
        self.request(path, code=401, **photo)
        self.request(path, actor="finder", code=503, **photo)

        def describe(data):
            with Image.open(BytesIO(data)) as image:
                self.assertFalse(image.getexif())
            return PhotoDescription(title="초록색 가방", category=Category.BAG, description="초록색 가방으로 보입니다.")

        with patch("backend.main.app.state.photo_describer") as describer:
            describer.describe.side_effect = describe
            self.assertTrue(self.request("/api/auth/session")["photo_description_available"])
            self.request(path, actor="finder", origin="https://other.example", code=403, **photo)
            self.request(path, actor="finder", method="POST", body=b"invalid", media="image/gif", code=415)
            self.request(path, actor="finder", method="POST", body=b"invalid", media="image/jpeg", code=422)
            for image_format in ("JPEG", "PNG", "WEBP"):
                with self.subTest(image_format=image_format):
                    result = self.request(path, actor="finder", method="POST",
                                          body=test_photo(captured="2025:12:11 23:50:10", format=image_format),
                                          media=f"image/{image_format.lower()}")
                    self.assertEqual(result, {"title": "초록색 가방", "category": "bag", "description": "초록색 가방으로 보입니다.",
                                              "captured_on": "2025-12-11"})
            for invalid in (None, "2025:02:30 10:00:00", "2099:12:11 23:50:10"):
                with self.subTest(invalid=invalid):
                    result = self.request(path, actor="finder", method="POST",
                                          body=test_photo(captured=invalid), media="image/jpeg")
                    self.assertIsNone(result["captured_on"])

        with closing(connect(self.db_path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM item_photos").fetchone()[0], stored_photos)

    def test_private_photos_claim_review_and_return(self):
        item = {**QUERY, "title": "테스트 우산", "event_date": "2026-01-01", "features": FEATURES}
        # Use a unique neighborhood to keep the demo seed out of this workflow.
        item["location_id"] = "mapo-yeonnam"
        query = {**QUERY, "location_id": item["location_id"]}
        item_id = self.request("/api/found-items", actor="finder", method="POST", body=item, code=201)["item_id"]
        path = f"/api/my/items/{item_id}"
        edit = {**item, "title": "수정한 테스트 우산", "kind": "found"}
        self.request("/api/my/items", code=401)
        self.assertEqual(self.request("/api/my/items", actor="other"), [])
        self.request(path, actor="other", method="PUT", body=edit, code=404)
        self.request(path, actor="reviewer", method="DELETE", code=404)
        self.request(path, actor="finder", method="PUT", body=edit, code=403, origin="https://other.example")
        self.request(path, actor="finder", method="PUT", body=edit)
        self.assertEqual(self.request("/api/my/items", actor="finder")[0]["title"], edit["title"])

        self.request(f"{path}/photos", actor="finder", method="POST", body=b"not an image", media="image/jpeg", code=422)
        photo = self.request(f"{path}/photos", actor="finder", method="POST", body=test_photo(), media="image/jpeg", code=201)
        photo_path = f"{path}/photos/{photo['position']}"
        self.request(photo_path, code=401)
        self.request(photo_path, actor="other", code=404)
        for actor in ("finder", "reviewer"):
            content, headers = self.request(photo_path, actor=actor)
            self.assertEqual(headers["Cache-Control"], "private, no-store")
            with Image.open(BytesIO(content)) as image:
                self.assertFalse(image.getexif())
        self.assertEqual(self.request("/api/candidates/check", method="POST", body=query), {"has_candidate": True})

        proof = {**query, "proof": "안쪽에 이름을 지운 자리가 있어요."}
        self.request("/api/claims", method="POST", body=proof, code=401)
        claim_id = self.request("/api/claims", actor="claimant", method="POST", body=proof, code=201)["claim_id"]
        self.assertEqual(
            self.request("/api/claims", actor="claimant", method="POST", body=proof, code=201)["claim_id"], claim_id,
        )
        rival = self.request("/api/claims", actor="other", method="POST", body=proof, code=201)["claim_id"]
        own_claim = self.request("/api/claims/mine", actor="claimant")[0]
        self.assertEqual(own_claim["claim_id"], claim_id)
        self.assertNotIn("approved_item_id", own_claim)
        self.assertEqual(self.request("/api/claims/mine", actor="finder"), [])
        self.request("/api/claims/review", actor="claimant", code=403)
        queue = self.request("/api/claims/review", actor="reviewer")
        self.assertEqual(queue[0]["candidates"][0]["item_id"], item_id)

        decision_path = f"/api/claims/{claim_id}/review"
        approval = {"action": "approve", "item_id": item_id, "reply": "보관 담당자에게 문의해 주세요."}
        self.request(decision_path, actor="claimant", method="POST", body=approval, code=403)
        self.request(decision_path, actor="reviewer", method="POST", body=approval)
        self.request(f"/api/claims/{rival}/review", actor="reviewer", method="POST", body=approval, code=409)
        self.request(path, actor="finder", method="DELETE", code=409)
        self.request(photo_path, actor="finder", method="DELETE", code=409)
        self.assertEqual(self.request("/api/candidates/check", method="POST", body=query), {"has_candidate": False})
        self.assertEqual(self.request("/api/claims/mine", actor="claimant")[0]["reply"], approval["reply"])

        self.request(decision_path, actor="reviewer", method="POST", body={"action": "return"})
        self.assertEqual(self.request("/api/claims/mine", actor="claimant")[0]["status"], "returned")
        self.assertEqual(self.request("/api/claims/mine", actor="other")[0]["status"], "rejected")
        self.assertEqual(self.request("/api/my/items", actor="finder")[0]["status"], "returned")
        self.request(path, actor="finder", method="DELETE")
        self.request(photo_path, actor="reviewer", code=404)
        with closing(connect(self.db_path)) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM item_photos WHERE item_id = ?", (item_id,)).fetchone())

    def test_public_examples_have_source_and_match_the_catalog_filters(self):
        posts = self.request("/api/lost-items")
        examples = [row for row in posts if row["example_source"] is not None]
        self.assertEqual(len(examples), 6)
        wallet, = self.request("/api/lost-items?category=wallet&location_id=mapo-yeonnam")
        self.assertEqual(wallet["title"], "갈색 장지갑")
        self.assertEqual(wallet["example_source"], {
            "name": "경찰청 습득물정보",
            "url": "https://www.data.go.kr/data/15058696/openapi.do",
            "found_on": "2026-11-04",
        })
        for example in examples:
            self.assertEqual(set(example), {
                "item_id", "title", "category", "location", "event_date", "status", "example_source", "image_kind",
            })
        board_wallets = "/api/lost-items?include_examples=false&category=wallet&location_id=mapo-yeonnam"
        self.assertEqual(self.request(board_wallets), [])

    def test_region_candidate_check_and_claim_span_districts_in_the_selected_city(self):
        features = "바깥쪽에 보라색 삼각 자수"
        draft = {"title": "삼각 자수가 있는 가방", "category": "bag", "event_date": "2026-01-01", "features": features}

        def register(location_id):
            item = self.request("/api/found-items", actor="finder", method="POST", code=201,
                                body={**draft, "location_id": location_id})
            item_id = item["item_id"]
            self.addCleanup(self.request, f"/api/my/items/{item_id}", actor="finder", method="DELETE")
            return item_id

        inside = {register("4111113000"), register("4111710500")}
        register("mapo-mangwon")
        endpoint = "/api/candidates/check"
        query = {"category": "bag", "features": features}
        for region, expected in (("경기도 수원시", True), ("경기도 수원시 영통구", True),
                                 ("경기도 수원시 권선구", False), ("경기도 가평군", False)):
            with self.subTest(region=region):
                self.assertEqual(self.request(endpoint, method="POST", body={**query, "region": region}),
                                 {"has_candidate": expected})
        self.request(endpoint, method="POST", body=query, code=422)
        self.request(endpoint, method="POST", body={**query, "region": "경기도 수원"}, code=422)
        self.request(endpoint, method="POST", body={**query, "region": "경기도 수원시", "location_id": "mapo-mangwon"}, code=422)

        proof = {**query, "region": "경기도 수원시", "proof": "가방 안쪽에 제 별명이 적혀 있어요."}
        claim = self.request("/api/claims", actor="claimant", method="POST", body=proof, code=201)
        self.assertEqual(self.request("/api/claims", actor="claimant", method="POST", body=proof, code=201), claim)
        mine = next(row for row in self.request("/api/claims/mine", actor="claimant") if row["claim_id"] == claim["claim_id"])
        self.assertEqual(mine["region"], "경기도 수원시")
        self.assertIsNone(mine["dong"])
        review = next(row for row in self.request("/api/claims/review", actor="reviewer") if row["claim_id"] == claim["claim_id"])
        self.assertEqual({candidate["item_id"] for candidate in review["candidates"]}, inside)

    def test_board_images_respect_consent_and_can_be_removed(self):
        board = "/api/lost-items?include_examples=false"
        item = {"location_id": "mapo-seongsan", "category": "clothing", "title": "빨간 모자 사진 테스트",
                "event_date": "2026-01-01", "consent_to_publish": False}
        file = test_photo(captured="2025:12:11 23:50:10")

        def attach(item, kind, *, body=file, code=201, actor="finder"):
            return self.request("/api/lost-items/with-image", actor=actor, method="POST",
                                body=body, media="image/jpeg", code=code, extra_headers={
                                    "X-Lost-Item": quote(json.dumps(item, ensure_ascii=False), safe=""),
                                    "X-Image-Kind": kind,
                                })

        attach(item, "uploaded", actor=None, code=401)
        attach(item, "uploaded", body=b"incorrect format", code=422)
        with closing(connect(self.db_path)) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM items WHERE title = ?", (item["title"],)).fetchone())
        item_id = attach(item, "uploaded")["item_id"]
        public_path = f"/api/lost-items/{item_id}/image"
        owner_path = f"/api/my/items/{item_id}"
        self.request(public_path, code=404)
        self.request(f"{owner_path}/lost-image", actor="other", code=404)
        self.request(f"{owner_path}/lost-image", actor="reviewer", code=404)
        content, headers = self.request(f"{owner_path}/lost-image", actor="finder")
        self.assertEqual(headers.get_content_type(), "image/jpeg")
        self.assertIn("no-store", headers["Cache-Control"])
        with Image.open(BytesIO(content)) as image:
            self.assertEqual(len(image.getexif()), 0)
        own = next(row for row in self.request("/api/my/items", actor="finder") if row["item_id"] == item_id)
        self.assertEqual(own["image_kind"], "uploaded")

        edit = {**item, "kind": "lost", "status": "searching", "consent_to_publish": True}
        self.request(owner_path, actor="finder", method="PUT", body=edit)
        registered = next(row for row in self.request(board) if row["item_id"] == item_id)
        self.assertEqual(registered["image_kind"], "uploaded")
        self.assertEqual(self.request(public_path)[0], content)
        self.request(owner_path, actor="finder", method="PUT", body={**edit, "consent_to_publish": False})
        self.request(public_path, code=404)
        self.request(f"{owner_path}/lost-image", actor="finder", method="DELETE")
        self.request(f"{owner_path}/lost-image", actor="finder", code=404)
        self.request(owner_path, actor="finder", method="DELETE")
        self.request("/api/lost-items/demo-found-01/image", code=404)

        illustration = attach({**item, "title": "초록 모자 참고 이미지 테스트", "consent_to_publish": True}, "illustration")
        picture_id = illustration["item_id"]
        public_post = next(row for row in self.request(board) if row["item_id"] == picture_id)
        self.assertEqual(public_post["image_kind"], "illustration")
        self.request(f"/api/my/items/{picture_id}", actor="finder", method="DELETE")
        self.request(f"/api/lost-items/{picture_id}/image", code=404)

    def test_catalog_search_accepts_korean_aliases_and_neighborhood_filters(self):
        for query in ("검정 우산", "검은 우산", "검은색 우산", "까만 우산", "흑색 우산", "블랙 우산",
                      "BLACK 우산", "검은접이식우산"):
            with self.subTest(query=query):
                encoded = quote(query)
                posts = self.request(f"/api/lost-items?q={encoded}&location_id=mapo-sangam")
                self.assertEqual([post["item_id"] for post in posts], ["demo-lost-03"])
                self.assertEqual(self.request(f"/api/lost-items?q={encoded}&location_id=mapo-yeonnam"), [])
        aliases = [
            ("하얀 블루투스 이어폰", "demo-lost-01"),
            ("IVORY 이어폰", "demo-lost-01"),
            ("WHITE 이어폰", "demo-lost-01"),
            ("BROWN 장지갑", "demo-lost-02"),
            ("민트 교통카드", "demo-lost-04"),
            ("퍼플 배낭", "demo-lost-05"),
            ("GREY 목도리", "demo-lost-06"),
            ("회색 넥 워머", "demo-lost-06"),
            ("브라운 월렛", "demo-lost-02"),
            ("흰색 이어버드", "demo-lost-01"),
            ("보라색 책가방", "demo-lost-05"),
        ]
        for query, expected in aliases:
            with self.subTest(query=query):
                posts = self.request("/api/lost-items?q=" + quote(query))
                self.assertEqual([post["item_id"] for post in posts], [expected])
        self.assertEqual(self.request("/api/lost-items?q=" + quote("빨간 우산")), [])

    def test_catalog_color_aliases_keep_unrelated_words_searchable(self):
        public = {
            "location_id": "mapo-sangam", "category": "electronics", "title": "남성용 블루투스 스피커",
            "event_date": "2026-01-01", "consent_to_publish": True,
        }
        art = {**public, "category": "other", "title": "검정 색연필 세트"}
        for item in (public, art):
            row = self.request("/api/lost-items", actor="finder", body=item, method="POST", code=201)
            self.addCleanup(self.request, f"/api/my/items/{row['item_id']}", actor="finder", method="DELETE")
        path = "/api/lost-items?q="
        self.assertEqual(self.request(path + quote("NAVY 스피커")), [])
        self.assertEqual(self.request(path + quote("파랑 스피커")), [])
        self.assertEqual(self.request(path + quote("남성용 블루투스"))[0]["title"], public["title"])
        self.assertEqual(self.request(path + quote("BLACK 색연필"))[0]["title"], art["title"])

    def test_catalog_photo_search_ranks_only_visible_images_and_uses_keyword_aliases(self):
        location = "mapo-sangam"
        draft = {"location_id": location, "category": "accessory", "event_date": "2026-01-01"}
        green = test_photo(color="green")
        red = test_photo(color="red")
        blue = test_photo(color="blue")

        def register_lost(title, photo, *, public=True):
            item = {**draft, "title": title, "consent_to_publish": public}
            row = self.request("/api/lost-items/with-image", actor="finder", method="POST",
                               body=photo, media="image/jpeg", code=201, extra_headers={
                                   "X-Lost-Item": quote(json.dumps(item, ensure_ascii=False), safe=""),
                                   "X-Image-Kind": "uploaded",
                               })
            self.addCleanup(self.request, f"/api/my/items/{row['item_id']}", actor="finder", method="DELETE")
            return row["item_id"]

        def register_found(actor, photo):
            item = {**draft, "title": "사진 검색 습득물", "features": "공개되지 않는 일련번호"}
            row = self.request("/api/found-items", actor=actor, method="POST", body=item, code=201)
            path = f"/api/my/items/{row['item_id']}"
            self.addCleanup(self.request, path, actor=actor, method="DELETE")
            self.request(path + "/photos", actor=actor, method="POST", body=photo, media="image/jpeg", code=201)
            return row["item_id"]

        bottle = register_lost("초록 물병 검색 점검", green)
        umbrella = register_lost("빨간 우산 검색 점검", red)
        register_lost("공개하지 않은 물병", green, public=False)
        own = register_found("finder", blue)
        register_found("other", green)
        text_query = self.request("/api/lost-items?include_examples=false&q=" + quote("텀블러"))
        self.assertEqual([(row["item_id"], row["title"]) for row in text_query], [(bottle, "초록 물병 검색 점검")])

        endpoint = "/api/catalog/image-search"
        upload = {"method": "POST", "media": "image/jpeg", "body": green}
        lost_path = f"{endpoint}?view=lost&location_id={location}"
        visible = self.request(lost_path, **upload)
        self.assertEqual([row["item_id"] for row in visible], [bottle, umbrella])
        self.assertEqual([row["item_id"] for row in self.request(lost_path + "&q=" + quote("텀블러"), **upload)], [bottle])
        self.assertEqual(self.request(endpoint + "?view=lost&location_id=mapo-yeonnam", **upload), [])
        self.request(endpoint + "?view=found", code=401, **upload)
        owned, = self.request(endpoint + "?view=found", actor="finder", **upload)
        self.assertEqual(owned["item_id"], own)
        self.assertEqual(owned["kind"], "found")
        self.assertNotIn("features", owned)
        self.assertNotIn("photo_positions", owned)
        guest_home = self.request(endpoint + "?view=all", **upload)
        self.assertNotIn(own, [row["item_id"] for row in guest_home])
        self.assertIn("demo-lost-03", [row["item_id"] for row in guest_home])
        signed_in_home = self.request(endpoint + "?view=all", actor="finder", **{**upload, "body": blue})
        self.assertEqual(signed_in_home[0]["item_id"], own)
        self.request(endpoint, method="POST", body=b"broken photo", media="image/jpeg", code=422)

    def test_published_photo_search_uses_only_approved_public_thumbnails(self):
        rows = (
            ("public-red", "police:red", "Red bag", "bag", "서울", "2026-11-01"),
            ("public-green", "police:green", "Green umbrella", "accessory", "서울", "2026-11-01"),
            ("private-photo", "police:private", "Hidden bag", "bag", "서울", "2026-11-01"),
        )
        red, green = test_photo(color="red"), test_photo(color="green")
        with closing(connect(self.db_path)) as db, db:
            db.executemany("INSERT INTO reference_found_items VALUES (?, ?, ?, ?, ?, ?)", rows)
            db.executemany(
                "INSERT INTO reference_found_photos (item_id, content, clear_thumbnail) VALUES (?, ?, ?)",
                (("public-red", red, 1), ("public-green", green, 1), ("private-photo", red, 0)),
            )
            db.execute("INSERT INTO catalog_settings VALUES ('publish_public_data')")
        try:
            self.assertTrue(self.request("/api/auth/session")["public_found_image_search_available"])
            path = "/api/catalog/image-search"
            upload = {"method": "POST", "media": "image/jpeg", "body": red}
            found = self.request(path + "?view=found", **upload)
            self.assertEqual([row["item_id"] for row in found], ["public-red", "public-green"])
            self.assertTrue(found[0]["has_thumbnail"])
            self.assertTrue(found[0]["chat_available"])
            self.assertNotIn("features", found[0])
            home = self.request(path + "?view=all&categories=bag&region=" + quote("서울"), **upload)
            self.assertEqual([row["item_id"] for row in home], ["public-red"])
        finally:
            with closing(connect(self.db_path)) as db, db:
                db.executemany("DELETE FROM reference_found_items WHERE item_id = ?", ((row[0],) for row in rows))
                db.execute("DELETE FROM catalog_settings WHERE name = 'publish_public_data'")

    def test_found_catalog_is_owner_only_and_searches_safe_fields(self):
        draft = {
            "location_id": "mapo-sangam", "category": "electronics", "title": "검정색 휴대폰 검색 테스트",
            "event_date": "2026-01-01", "features": "비공개일련번호567",
        }
        item = self.request("/api/found-items", actor="finder", body=draft, method="POST", code=201)
        item_id = item["item_id"]
        self.addCleanup(self.request, f"/api/my/items/{item_id}", actor="finder", method="DELETE")
        query = "?q=" + quote("검은 스마트폰") + "&location_id=mapo-sangam"
        self.assertEqual(self.request("/api/lost-items" + query, actor="finder"), [])
        endpoint = "/api/my/found-items"
        self.request(endpoint + query, code=401)
        self.assertEqual(self.request(endpoint + query, actor="other"), [])
        self.assertEqual(self.request(endpoint + query, actor="reviewer"), [])
        match, = self.request(endpoint + query, actor="finder")
        self.assertEqual(match["item_id"], item_id)
        self.assertEqual(match["kind"], "found")
        self.assertEqual(set(match), {"kind", "item_id", "title", "category", "location", "event_date", "status", "chat_available"})
        self.assertFalse(match["chat_available"])
        self.assertEqual(self.request(endpoint + "?q=" + quote("BLACK 휴대전화"), actor="finder"), [match])
        self.assertEqual(self.request(endpoint + "?q=" + quote(draft["features"]), actor="finder"), [])

    def test_public_found_board_shows_different_authors_and_only_public_summaries(self):
        draft = {
            "location_id": "mapo-sangam", "category": "accessory", "title": "초록 물병 공개 검증",
            "event_date": "2026-01-01", "features": "공개하면 안 되는 각인",
        }
        endpoint = "/api/found-items"

        def register(actor, **overrides):
            row = self.request(endpoint, actor=actor, method="POST", body={**draft, **overrides}, code=201)
            path = f"/api/my/items/{row['item_id']}"
            self.addCleanup(self.request, path, actor=actor, method="DELETE")
            return row["item_id"], path

        first, first_path = register("finder", consent_to_publish=True)
        second, _ = register("other", consent_to_publish=True, title="파란 물병 공개 검증")
        private, private_path = register("finder", title="비공개 물병 검증")
        self.request(first_path + "/photos", actor="finder", method="POST", body=test_photo(), media="image/jpeg", code=201)

        query = endpoint + "?q=" + quote("텀블러") + "&location_id=mapo-sangam"
        rows = self.request(query)
        self.assertEqual(self.request(query, actor="claimant"), rows)
        self.assertEqual({row["item_id"] for row in rows}, {first, second})
        for row in rows:
            self.assertEqual(set(row), {"kind", "item_id", "title", "category", "location", "event_date", "status", "chat_available"})
            self.assertTrue(row["chat_available"])
        self.request(first_path + "/photos/0", code=401)
        self.request(first_path + "/photos/0", actor="claimant", code=404)
        self.request(f"/api/lost-items/{first}/image", code=404)
        self.assertEqual(self.request(endpoint + "?q=" + quote(draft["features"])), [])
        self.assertTrue(next(row for row in self.request("/api/my/items", actor="finder") if row["item_id"] == first)["consent_to_publish"])

        self.request(first_path, actor="finder", method="PUT", body={**draft, "kind": "found"})
        self.assertEqual({row["item_id"] for row in self.request(query)}, {first, second})
        self.request(first_path, actor="finder", method="PUT", body={**draft, "kind": "found", "consent_to_publish": False})
        self.request(private_path, actor="finder", method="PUT", body={
            **draft, "kind": "found", "title": "공개로 전환한 물병", "consent_to_publish": True,
        })
        self.assertEqual({row["item_id"] for row in self.request(query)}, {second, private})

    def test_consent_edit_and_delete(self):
        item = {"location_id": "mapo-seongsan", "category": "bag", "title": "공개 동의 테스트 가방",
                "event_date": "2026-01-01", "consent_to_publish": False}
        result = self.request("/api/lost-items", actor="finder", method="POST", body=item, code=201)
        item_id = result["item_id"]
        self.assertNotIn(item_id, {row["item_id"] for row in self.request("/api/lost-items")})
        path = f"/api/my/items/{item_id}"
        edit = {**item, "consent_to_publish": True, "kind": "lost", "status": "returned"}
        self.request(path, actor="finder", method="PUT", body=edit)
        public = next(row for row in self.request("/api/lost-items") if row["item_id"] == item_id)
        self.assertEqual(public["status"], "returned")
        self.assertIsNone(public["example_source"])
        self.assertNotIn("owner_id", public)
        self.request(path, actor="finder", method="DELETE")
        self.assertNotIn(item_id, {row["item_id"] for row in self.request("/api/lost-items")})

    def test_lost_detail_keeps_description_with_an_image_and_respects_visibility(self):
        draft = {"location_id": "mapo-seongsan", "category": "bag", "title": "보라색 가방",
                 "event_date": "2026-01-01", "consent_to_publish": True}
        note = "가방 안쪽에 작은 별 모양 장식이 있어요.\n지퍼 옆에 파란 끈이 달려 있어요. ⭐"
        item = self.request("/api/lost-items/with-image", actor="finder", method="POST", code=201,
                            media="image/jpeg", body=test_photo(), extra_headers={
                                "X-Lost-Item": quote(json.dumps(draft, ensure_ascii=False), safe=""),
                                "X-Image-Kind": "uploaded",
                                "X-Lost-Description": b64encode(note.encode()).decode(),
                            })
        item_id = item["item_id"]
        owner_path = f"/api/my/items/{item_id}"
        self.addCleanup(self.request, owner_path, actor="finder", method="DELETE")
        path = f"/api/lost-items/{item_id}"
        detail = self.request(path)
        self.assertEqual(detail["description"], note)
        self.assertTrue(detail["chat_available"])
        self.assertNotIn("owner_id", detail)
        self.assertEqual(detail["image_kind"], "uploaded")
        self.assertEqual(self.request("/api/lost-items/demo-lost-01")["description"], "")
        self.assertFalse(self.request("/api/lost-items/demo-lost-01")["chat_available"])
        edit = {**draft, "kind": "lost", "status": "searching"}
        self.request(owner_path, actor="finder", method="PUT", body=edit)
        self.assertEqual(self.request(path)["description"], note)
        self.request(owner_path, actor="finder", method="PUT", body={**edit, "description": "설명 수정"})
        self.assertEqual(self.request(path)["description"], "설명 수정")
        self.request(owner_path, actor="finder", method="PUT", body={**edit, "consent_to_publish": False})
        self.request(path, code=404)

    def test_chats_allow_only_participants_and_preserve_history_on_post_deletion(self):
        draft = {"location_id": "mapo-seongsan", "category": "bag", "title": "채팅용 분실 가방",
                 "event_date": "2026-01-01", "consent_to_publish": True, "description": "별 장식"}
        item_id = self.request("/api/lost-items", actor="finder", method="POST", body=draft, code=201)["item_id"]
        start = f"/api/lost-items/{item_id}/chat"
        message = {"body": "가방을 본 것 같아요.\n어디에서 만나면 될까요?", "client_id": str(uuid4())}
        self.request(start, code=401)
        self.request(start, actor="finder", code=409)
        self.request(start, method="POST", body=message, code=401)
        self.request(start, actor="finder", method="POST", body=message, code=409)
        self.request(start, actor="claimant", method="POST", body=message, code=403, origin="http://elsewhere.test")
        self.request(start, actor="claimant", method="POST", body={}, code=422)
        self.request(start, actor="claimant", method="POST", body={**message, "body": "   "}, code=422)
        self.assertEqual(self.request(start, actor="claimant"), {"chat_id": None})
        legacy_id = str(uuid4())
        with closing(connect(self.db_path)) as db, db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM chats WHERE item_id = ?", (item_id,)).fetchone()[0], 0)
            db.execute(
                """INSERT INTO chats (chat_id, item_id, item_title, owner_id, visitor_id, updated_at)
                   SELECT ?, item_id, title, owner_id, (SELECT user_id FROM users WHERE google_sub = 'other'), ?
                   FROM items WHERE item_id = ?""",
                (legacy_id, "2026-01-01T00:00:00+00:00", item_id),
            )
        self.assertEqual(self.request("/api/chats", actor="finder"), [])
        self.assertEqual(self.request("/api/chats", actor="other"), [])
        self.assertEqual(self.request(start, actor="other"), {"chat_id": None})
        room = self.request(start, actor="claimant", method="POST", body=message, code=201)
        self.assertEqual(self.request(start, actor="claimant", method="POST", body=message, code=201), room)
        self.assertEqual(self.request(start, actor="claimant"), room)
        path = f"/api/chats/{room['chat_id']}"
        self.request(path, actor="reviewer", code=404)
        self.request(path, code=401)
        self.request(path + "/messages", actor="reviewer", method="POST", body=message, code=404)
        sent, = self.request(path, actor="claimant")["messages"]
        self.assertEqual(self.request(path + "/messages", actor="claimant", method="POST", body=message, code=201), sent)
        self.assertEqual(sent["body"], message["body"])
        self.assertTrue(sent["mine"])
        inbox, = self.request("/api/chats", actor="finder")
        self.assertEqual(inbox["latest_message"], message["body"])
        self.assertEqual(inbox["public_item_id"], item_id)
        self.assertEqual(inbox["public_item_kind"], "lost")
        first, = self.request(path, actor="finder")["messages"]
        self.assertFalse(first["mine"])
        reply = {"body": "메시지 감사합니다!", "client_id": str(uuid4())}
        second = self.request(path + "/messages", actor="finder", method="POST", body=reply, code=201)
        received, = self.request(f"{path}?after={sent['message_id']}", actor="claimant")["messages"]
        self.assertEqual(received["message_id"], second["message_id"])
        self.assertFalse(received["mine"])
        self.assertEqual(len(self.request(f"{path}?before={second['message_id']}", actor="finder")["messages"]), 1)
        self.request(f"/api/my/items/{item_id}", actor="finder", method="PUT", body={**draft, "kind": "lost", "status": "returned"})
        self.assertTrue(self.request(f"/api/lost-items/{item_id}")["chat_available"])
        self.assertEqual(self.request(start, actor="other", method="POST", body=message, code=201), {"chat_id": legacy_id})
        self.request(f"/api/my/items/{item_id}", actor="finder", method="DELETE")
        past = self.request(path, actor="claimant")
        self.assertIsNone(past["chat"]["public_item_id"])
        self.assertFalse(past["chat"]["can_send"])
        self.assertEqual(len(past["messages"]), 2)
        self.request(path + "/messages", actor="claimant", method="POST",
                     body={"body": "새 메시지", "client_id": str(uuid4())}, code=409)

    def test_public_found_post_can_start_a_participant_only_chat(self):
        draft = {
            "location_id": "mapo-sangam", "category": "accessory", "title": "채팅용 공개 습득글",
            "event_date": "2026-01-01", "features": "비공개 각인", "consent_to_publish": True,
        }
        item_id = self.request("/api/found-items", actor="other", method="POST", body=draft, code=201)["item_id"]
        owner_path = f"/api/my/items/{item_id}"
        self.addCleanup(self.request, owner_path, actor="other", method="DELETE")
        start = f"/api/found-items/{item_id}/chat"
        message = {"body": "습득한 물건에 대해 문의드려요.", "client_id": str(uuid4())}
        self.request(start, method="POST", body=message, code=401)
        self.request(start, actor="other", method="POST", body=message, code=409)
        self.request(f"/api/lost-items/{item_id}/chat", actor="claimant", code=404)
        self.request("/api/found-items/demo-found-01/chat", actor="claimant", code=404)
        self.assertEqual(self.request(start, actor="claimant"), {"chat_id": None})
        with closing(connect(self.db_path)) as db, db:
            db.execute("UPDATE items SET status = 'returned' WHERE item_id = ?", (item_id,))
        room = self.request(start, actor="claimant", method="POST", body=message, code=201)
        path = f"/api/chats/{room['chat_id']}"
        self.request(path, actor="reviewer", code=404)
        thread = self.request(path, actor="other")
        self.assertEqual(thread["chat"]["public_item_kind"], "found")
        self.assertEqual(thread["chat"]["public_item_id"], item_id)
        first, = thread["messages"]
        self.assertEqual(first["body"], message["body"])
        self.request(owner_path, actor="other", method="PUT",
                     body={**draft, "kind": "found", "consent_to_publish": False})
        self.request(start, actor="finder", method="POST", body=message, code=404)
        self.assertIsNone(self.request(path, actor="claimant")["chat"]["public_item_id"])


    def test_published_reference_posts_have_distinct_virtual_chat_authors(self):
        items = {"umbrella-ref": 1, "wallet-ref": 1, "hidden-ref": 0}
        photo = test_photo()
        with closing(connect(self.db_path)) as db, db:
            db.executemany(
                "INSERT INTO reference_found_items VALUES (?, ?, ?, ?, ?, ?)",
                ((item_id, f"chat:{item_id}", item_id, "other", "서울", "2026-11-01") for item_id in items),
            )
            db.executemany(
                "INSERT INTO reference_found_photos VALUES (?, ?, ?)",
                ((item_id, photo, approved) for item_id, approved in items.items()),
            )
            db.execute("INSERT INTO catalog_settings VALUES ('publish_public_data')")

        try:
            message = {"body": "우산을 어디에서 찾을 수 있나요?", "client_id": str(uuid4())}
            post = {"method": "POST", "body": message}
            umbrella = "/api/found-items/umbrella-ref"
            wallet = "/api/found-items/wallet-ref"
            start = umbrella + "/chat"
            self.assertTrue(self.request(umbrella)["chat_available"])
            self.assertTrue(self.request(wallet)["chat_available"])
            self.assertEqual(self.request(start, actor="claimant"), {"chat_id": None})
            with closing(connect(self.db_path)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM chats WHERE reference_item_id = ?", ("umbrella-ref",)).fetchone()[0], 0)
                self.assertIsNone(db.execute("SELECT 1 FROM users WHERE google_sub = ?", (f"{auth.REFERENCE_AUTHOR_PREFIX}umbrella-ref",)).fetchone())
            self.request(start, **post, code=401)
            self.request("/api/found-items/hidden-ref/chat", actor="claimant", **post, code=404)
            self.request("/api/lost-items/umbrella-ref/chat", actor="claimant", **post, code=404)

            room = self.request(start, actor="claimant", **post, code=201)
            self.assertEqual(self.request(start, actor="claimant", **post, code=201), room)
            self.assertEqual(self.request(start, actor="claimant"), room)
            wallet_room = self.request(wallet + "/chat", actor="claimant", **post, code=201)
            other_room = self.request(start, actor="other", **post, code=201)
            self.assertEqual(len({room["chat_id"], wallet_room["chat_id"], other_room["chat_id"]}), 3)

            path = f"/api/chats/{room['chat_id']}"
            summary = self.request(path, actor="claimant")["chat"]
            self.request(path, actor="other", code=404)
            self.request(path + "/messages", actor="other", method="POST", body=message, code=404)
            self.assertEqual(summary["public_item_id"], "umbrella-ref")
            self.assertEqual(summary["public_item_kind"], "found")
            self.assertIsNone(summary["item_status"])
            self.assertIsNone(summary["completion"])
            self.assertTrue(summary["can_send"])
            self.assertTrue(summary["peer_name"].startswith("가상 작성자 "))
            wallet_summary = self.request(f"/api/chats/{wallet_room['chat_id']}", actor="claimant")["chat"]
            other_summary = self.request(f"/api/chats/{other_room['chat_id']}", actor="other")["chat"]
            self.assertNotEqual(summary["peer_name"], wallet_summary["peer_name"])
            self.assertEqual(summary["peer_name"], other_summary["peer_name"])

            sent, = self.request(path, actor="claimant")["messages"]
            self.assertEqual(sent["body"], message["body"])
            inbox = {entry["chat_id"]: entry for entry in self.request("/api/chats", actor="claimant")}
            self.assertEqual(inbox[room["chat_id"]]["latest_message"], message["body"])
            with closing(connect(self.db_path)) as db, db:
                db.execute("UPDATE reference_found_photos SET clear_thumbnail = 0 WHERE item_id = 'umbrella-ref'")
                owners = db.execute(
                    "SELECT COUNT(DISTINCT owner_id) FROM chats WHERE reference_item_id IN (?, ?)",
                    ("umbrella-ref", "wallet-ref"),
                ).fetchone()[0]
                self.assertEqual(owners, 2)
            self.request(start, actor="claimant", **post, code=404)
            self.request(path + "/messages", actor="claimant", method="POST", body={**message, "client_id": str(uuid4())}, code=409)
            thread = self.request(path, actor="claimant")
            self.assertFalse(thread["chat"]["can_send"])
            self.assertIsNone(thread["chat"]["public_item_id"])
            self.assertEqual(thread["messages"], [sent])
        finally:
            with closing(connect(self.db_path)) as db, db:
                db.executemany("DELETE FROM users WHERE google_sub = ?", ((f"{auth.REFERENCE_AUTHOR_PREFIX}{item_id}",) for item_id in items))
                db.executemany("DELETE FROM reference_found_items WHERE item_id = ?", ((item_id,) for item_id in items))
                db.execute("DELETE FROM catalog_settings WHERE name = 'publish_public_data'")


class TeamData(unittest.TestCase):
    def test_refreshing_demo_posts_keeps_visibility_and_other_posts(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        db_path = root / "demo.sqlite3"
        initialize(db_path)
        with closing(connect(db_path)) as db, db:
            db.execute("UPDATE items SET title = '검정색 반지갑', consent_to_publish = 0 WHERE item_id = 'demo-lost-02'")
            db.execute("""
                INSERT INTO items (item_id, kind, location_id, category, title, event_date, consent_to_publish, status)
                VALUES ('other-lost', 'lost', 'mapo-yeonnam', 'wallet', '분실 지갑', '2026-11-20', 1, 'searching')
            """)
        initialize(db_path)
        with closing(connect(db_path)) as db:
            rows = db.execute("""
                SELECT title, consent_to_publish FROM items
                WHERE item_id IN ('demo-lost-02', 'other-lost') ORDER BY item_id
            """).fetchall()
            self.assertEqual([tuple(row) for row in rows], [("갈색 장지갑", 0), ("분실 지갑", 1)])

    def test_old_sqlite_keeps_items_and_photos(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        db_path = root / "old.sqlite3"
        with closing(connect(db_path)) as db:
            db.executescript("""
                CREATE TABLE locations (location_id TEXT PRIMARY KEY, region TEXT NOT NULL, place TEXT NOT NULL);
                CREATE TABLE items (
                    item_id TEXT PRIMARY KEY, kind TEXT, location_id TEXT REFERENCES locations(location_id),
                    category TEXT, title TEXT, event_date TEXT, features TEXT, consent_to_publish INTEGER DEFAULT 0,
                    status TEXT
                );
                CREATE TABLE item_photos (
                    item_id TEXT REFERENCES items(item_id) ON DELETE CASCADE, position INTEGER,
                    content_type TEXT, content BLOB, PRIMARY KEY (item_id, position)
                );
                INSERT INTO locations VALUES ('haeon-west-library', '기존 지역', '기존 장소');
                INSERT INTO items VALUES (
                    'old-found', 'found', 'haeon-west-library', 'accessory', '우산', '2026-01-01',
                    '손잡이 표식', 0, 'held'
                );
            """)
            db.execute("INSERT INTO item_photos VALUES ('old-found', 0, 'image/jpeg', ?)", (test_photo(),))
            db.commit()
        initialize(db_path, with_demo=False)
        initialize(db_path, with_demo=False)
        with closing(connect(db_path)) as db:
            rows = db.execute("SELECT item_id, location_id, owner_id, found_summary_public FROM items").fetchall()
            self.assertEqual([tuple(row) for row in rows], [("old-found", "mapo-yeonnam", None, 0)])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM item_photos").fetchone()[0], 1)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_old_claim_scope_keeps_claims_and_candidate_links(self):
        db_path = Path(self.enterContext(TemporaryDirectory())) / "old-claims.sqlite3"
        initialize(db_path)
        with closing(connect(db_path)) as db, db:
            db.executescript("""
                DROP TABLE claims;
                CREATE TABLE claims (
                    claim_id TEXT PRIMARY KEY NOT NULL,
                    claimant_id TEXT NOT NULL REFERENCES users(user_id),
                    location_id TEXT NOT NULL REFERENCES locations(location_id),
                    category TEXT NOT NULL, features TEXT NOT NULL, proof TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL,
                    approved_item_id TEXT REFERENCES items(item_id), reviewer_id TEXT REFERENCES users(user_id), reply TEXT
                );
                INSERT INTO users VALUES ('saved-claimant', 'saved-claimant', 'Claimant');
                INSERT INTO claims (claim_id, claimant_id, location_id, category, features, proof, status, created_at, approved_item_id)
                VALUES ('saved-claim', 'saved-claimant', 'mapo-seongsan', 'accessory', '별 스티커', '소유 확인 설명', 'approved',
                        '2026-12-01T00:00:00+00:00', 'demo-found-01');
                INSERT INTO claim_candidates VALUES ('saved-claim', 'demo-found-01');
            """)
        initialize(db_path)
        initialize(db_path)
        with closing(connect(db_path)) as db:
            claim = db.execute("SELECT location_id, region, status, approved_item_id FROM claims WHERE claim_id = 'saved-claim'").fetchone()
            self.assertEqual(tuple(claim), ("mapo-seongsan", None, "approved", "demo-found-01"))
            link = db.execute("SELECT claim_id, item_id FROM claim_candidates").fetchone()
            self.assertEqual(tuple(link), ("saved-claim", "demo-found-01"))
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_team_export_respects_excluded_items(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        items = {"items": [
            {"id": "found", "record_type": "found", "item_name": "우산", "image": "images/item.jpg"},
            {"id": "lost", "record_type": "lost", "item_name": "우산"},
        ]}
        cases = {"cases": [
            {"case_id": "positive", "query": {"text": "우산"}, "answer_item_ids": ["found"], "exclude_item_ids": []},
            {"case_id": "held-out", "query": {"text": "우산"}, "answer_item_ids": [], "exclude_item_ids": ["found"]},
            {"case_id": "photo-only", "query": {"image": "images/query.jpg"}},
        ]}
        (root / "items.json").write_text(json.dumps(items), encoding="utf8")
        (root / "eval_cases.json").write_text(json.dumps(cases), encoding="utf8")
        result = evaluate_team_export(root)
        self.assertEqual(result["found_items"], 1)
        self.assertEqual(result["skipped_photo_only_cases"], 1)
        self.assertEqual(result["metrics"]["keyword"]["top_5_hits"], 1)
        self.assertEqual(result["metrics"]["keyword"]["negative_with_candidate"], 0)

    def test_import_and_evaluate(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        db_path = root / "clean.sqlite3"
        initialize(db_path, with_demo=False)
        db = self.enterContext(closing(connect(db_path)))
        (root / "image.jpg").write_bytes(test_photo())
        item = {"record_id": "umbrella", "kind": "found", "location_code": "TEAM-SEONGSAN",
                "category": "accessory", "title": "우산", "event_date": "2026-01-01", "features": FEATURES,
                "image_paths": ["image.jpg"]}
        source = root / "items.json"
        source.write_text(json.dumps([item]), encoding="utf8")
        mapping = {"TEAM-SEONGSAN": "mapo-seongsan"}
        self.assertEqual(import_dataset(db, root, "test", mapping), 1)
        item_id = db.execute("SELECT item_id FROM items").fetchone()["item_id"]
        self.assertEqual(import_dataset(db, root, "test", mapping), 1)
        self.assertEqual([row["item_id"] for row in db.execute("SELECT item_id FROM items")], [item_id])
        self.assertEqual(db.execute("SELECT COUNT(*) FROM item_photos").fetchone()[0], 1)

        query = {"location_code": "TEAM-SEONGSAN", "category": "accessory", "features": QUERY["features"]}
        cases = [
            {"case_id": "reordered", "query": query, "expected_found_record_ids": ["umbrella"]},
            {"case_id": "wrong-dong", "query": {**query, "location_code": "mapo-yeonnam"},
             "expected_found_record_ids": []},
        ]
        (root / "eval_cases.json").write_text(json.dumps(cases), encoding="utf8")
        summary = evaluate_dataset(db, root, "test", mapping)
        self.assertEqual(summary["exact"]["misses"], 1)
        self.assertEqual(summary["similarity"]["hits"], 1)
        self.assertEqual(summary["similarity"]["false_positives"], 0)

        bad_photo = {**item, "record_id": "bad", "image_paths": ["../outside.jpg"]}
        source.write_text(json.dumps([{**item, "title": "롤백되는 수정"}, bad_photo]), encoding="utf8")
        with self.assertRaises(ValueError):
            import_dataset(db, root, "test", mapping)
        self.assertEqual(db.execute("SELECT title FROM items").fetchone()["title"], item["title"])
