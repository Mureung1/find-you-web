import json
import os
import re
from asyncio import Semaphore
from base64 import b64decode
from binascii import Error as Base64Error
from contextlib import asynccontextmanager
from itertools import chain
from pathlib import Path
from sqlite3 import Connection, Row
from typing import Annotated, Literal
from urllib.parse import unquote
from uuid import uuid4

from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from google.auth.exceptions import GoogleAuthError
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import auth, chat, claims, gallery, management, matching
from .db import found_catalog_items, initialize, public_data_published, public_lost_item, public_lost_items
from .dependencies import DB, require_candidate_scope, require_location
from .images import demo_found_thumbnail, photo_response, public_data_thumbnail, read_uploaded_photo
from .image_search import REFERENCE_SEARCH_LIMIT, ImageRanker, catalog_photos, reference_catalog_photos
from .models import (
    CandidateQuery, CandidateResult, Category, Coordinates, FoundRegistration, FoundSummary, Location,
    LostImageKind, LostRegistration, PhotoAnalysis, PublicLostDetail, PublicLostItem, RegistrationResult,
)
from .neighborhoods import neighborhood_at
from .photo_description import PhotoDescriber
from .seed import public_example_source
from .semantic import TextEncoder


@asynccontextmanager
async def lifespan(app: FastAPI):
    default_path = Path(__file__).parent / "data" / "find-you.sqlite3"
    app.state.db_path = Path(os.environ.get("FIND_YOU_DB_PATH", str(default_path)))
    app.state.google_login = auth.configure_google_login()
    app.state.admin_user_ids = {
        value.strip() for value in os.environ.get("FIND_YOU_ADMIN_USER_IDS", "").split(",") if value.strip()
    }
    live = os.environ.get("FIND_YOU_LIVE") == "1"
    app.state.demo_mode = not live
    if live and (app.state.google_login is None or not app.state.google_login.secure_cookie):
        raise ValueError("FIND_YOU_LIVE=1 requires Google login and an HTTPS origin")
    initialize(app.state.db_path, with_demo=not live)
    text_model_path = os.environ.get("FIND_YOU_TEXT_MODEL_PATH", "").strip()
    app.state.text_encoder = TextEncoder(Path(text_model_path)) if text_model_path else None
    photo_model_path = os.environ.get("FIND_YOU_PHOTO_MODEL_PATH", "").strip()
    app.state.photo_describer = PhotoDescriber(Path(photo_model_path)) if photo_model_path else None
    app.state.image_ranker = ImageRanker(app.state.photo_describer)
    app.state.photo_description_slot = Semaphore(1)
    yield


app = FastAPI(title="Find you API", lifespan=lifespan)
app.include_router(management.router)
app.include_router(claims.router)
app.include_router(chat.router)


@app.exception_handler(RequestValidationError)
async def invalid_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
    fields = [{"field": error["loc"][-1], "code": error["type"]} for error in exc.errors()]
    return JSONResponse(
        status_code=422, headers={"Cache-Control": "no-store"},
        content={"detail": "입력 항목을 확인해 주세요.", "fields": fields},
    )


@app.exception_handler(StarletteHTTPException)
async def uncacheable_http_error(request: Request, exc: StarletteHTTPException) -> Response:
    response = await http_exception_handler(request, exc)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/health")
def health(db: DB) -> dict[str, str]:
    db.execute("SELECT 1 FROM locations LIMIT 1").fetchone()
    return {"status": "ok"}


@app.get("/api/auth/session")
def auth_session(request: Request, db: DB) -> dict:
    login = request.app.state.google_login
    user = auth.session_user(request, db)
    account = {**dict(user), "is_admin": auth.is_admin(request, user["user_id"])} if user else None
    if account and gallery.contact_id(db) == account["user_id"]:
        account["is_gallery_contact"] = True
    return {
        "google_client_id": login.client_id if login else None,
        "origin": auth.session_origin(request),
        "user": account,
        "demo_mode": request.app.state.demo_mode,
        "photo_description_available": request.app.state.photo_describer is not None,
        "public_found_image_search_available": public_data_published(db),
        "gallery_chat_available": login is not None,
    }


@app.post("/api/auth/google")
async def google_login(request: Request, db: DB) -> RedirectResponse:
    login = request.app.state.google_login
    if login is None:
        raise HTTPException(status_code=503, detail="Google 로그인 설정을 준비 중입니다.")
    credential = await auth.google_credential(request)
    headers = {"Cache-Control": "no-store"}
    try:
        subject, name, gallery_contact = await run_in_threadpool(auth.verify_google_identity, credential, login.client_id)
    except (ValueError, GoogleAuthError):
        return RedirectResponse("/login?error=google", status_code=303, headers=headers)

    token = auth.start_session(db, subject, name, request.cookies.get(auth.SESSION_COOKIE), gallery_contact=gallery_contact)
    post = request.cookies.get("find_you_post", "")
    destination = post if re.fullmatch(r"/(?:lost|found)/[a-zA-Z0-9_-]{1,120}", post) else "/"
    response = RedirectResponse(destination, status_code=303, headers=headers)
    if post:
        response.delete_cookie("find_you_post", path="/api/auth/google", secure=login.secure_cookie)
    response.set_cookie(
        auth.SESSION_COOKIE, token, max_age=auth.SESSION_SECONDS,
        httponly=True, secure=login.secure_cookie, samesite="lax",
    )
    return response


@app.post("/api/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: DB) -> None:
    origin = auth.session_origin(request)
    if origin is None:
        return
    auth.require_same_origin(request, origin)
    token = request.cookies.get(auth.SESSION_COOKIE)
    if token:
        with db:
            auth.end_session(db, token)
    response.delete_cookie(auth.SESSION_COOKIE, httponly=True, secure=origin.startswith("https://"), samesite="lax")


@app.get("/api/locations")
def locations(db: DB) -> list[Location]:
    rows = db.execute("SELECT location_id, region, dong FROM locations ORDER BY region, dong, location_id")
    return [Location(**dict(row)) for row in rows]


@app.post("/api/locations/nearby")
def nearby_location(coordinates: Coordinates, db: DB) -> Location:
    location_id = neighborhood_at(coordinates.latitude, coordinates.longitude)
    row = db.execute(
        "SELECT location_id, region, dong FROM locations WHERE location_id = ?", (location_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="현재 위치의 동네를 찾지 못했어요. 동네 이름으로 검색해 주세요.")
    return Location(**dict(row))


@app.get("/api/lost-items")
def list_lost_items(
    db: DB,
    q: Annotated[str, Query(max_length=100)] = "",
    region: Annotated[str | None, Query(max_length=80)] = None,
    location_id: Annotated[str | None, Query(max_length=80)] = None,
    category: Category | None = None,
    include_examples: bool = True,
) -> list[PublicLostItem]:
    rows = public_lost_items(db, q, region, location_id, category, include_examples=include_examples)
    return [public_lost_post(row) for row in rows]


def public_lost_post(row: Row) -> PublicLostItem:
    return PublicLostItem(
        item_id=row["item_id"], title=row["title"], category=row["category"],
        location=Location(**dict(row)), event_date=row["event_date"], status=row["status"],
        example_source=public_example_source(row["item_id"], row["title"]) if row["owner_id"] is None else None,
        image_kind=row["image_kind"],
    )


@app.post("/api/lost-items", status_code=201)
def register_lost_item(item: LostRegistration, request: Request, db: DB) -> RegistrationResult:
    owner_id = auth.registration_owner(request, db)
    return save_lost_item(db, item, owner_id)


@app.get("/api/found-items")
def list_public_found_items(
    request: Request, db: DB,
    q: Annotated[str, Query(max_length=100)] = "",
    region: Annotated[str | None, Query(max_length=80)] = None,
    location_id: Annotated[str | None, Query(max_length=80)] = None,
    category: Category | None = None,
    categories: Annotated[list[Category] | None, Query(max_length=7)] = None,
    limit: Annotated[int | None, Query(ge=1, le=101)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[FoundSummary]:
    login_enabled = auth.session_origin(request) is not None
    demo = request.app.state.demo_mode
    published = public_data_published(db)
    rows = found_catalog_items(
        db, q, region, location_id, category, include_references=demo or published,
        include_demo_thumbnails=demo, require_clear_thumbnail=published,
        categories=tuple(categories or ()), limit=limit, offset=offset,
    )
    return [found_post(row, login_enabled) for row in rows]


@app.get("/api/found-items/{item_id}/thumbnail")
def public_found_thumbnail(item_id: str, request: Request, db: DB) -> Response:
    demo = request.app.state.demo_mode
    published = public_data_published(db)
    if not demo and not published:
        raise HTTPException(status_code=404, detail="공개 썸네일을 찾을 수 없어요.")
    row = db.execute(
        """
        SELECT p.content, r.category, p.clear_thumbnail
        FROM reference_found_photos p JOIN reference_found_items r USING (item_id)
        WHERE r.item_id = ? AND (NOT ? OR p.clear_thumbnail = 1)
        UNION ALL
        SELECT p.content, i.category, 0
        FROM demo_found_thumbnail_sources t JOIN items i USING (item_id) JOIN item_photos p USING (item_id)
        WHERE i.item_id = ? AND ? AND i.kind = 'found' AND i.owner_id IS NULL AND i.found_summary_public = 1
        AND p.position = (SELECT MIN(position) FROM item_photos WHERE item_id = i.item_id)
        LIMIT 1
        """,
        (item_id, published, item_id, demo),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="공개 썸네일을 찾을 수 없어요.")
    if published and row["clear_thumbnail"]:
        return photo_response(public_data_thumbnail(row["content"]))
    content = demo_found_thumbnail(row["content"], sensitive_category=row["category"] in ("card", "wallet"))
    return photo_response(content, "image/png")


@app.get("/api/found-items/{item_id}")
def found_item_detail(item_id: str, request: Request, response: Response, db: DB) -> FoundSummary:
    login_enabled = auth.session_origin(request) is not None
    user = auth.session_user(request, db)
    demo = request.app.state.demo_mode
    published = public_data_published(db)
    rows = found_catalog_items(
        db, "", None, None, None, include_references=demo or published,
        include_demo_thumbnails=demo, require_clear_thumbnail=published, item_id=item_id,
    )
    if not rows and user is not None:
        rows = found_catalog_items(db, "", None, None, None, owner_id=user["user_id"], item_id=item_id)
    if not rows:
        raise HTTPException(status_code=404, detail="습득글을 찾을 수 없어요.")
    response.headers["Cache-Control"] = "private, no-store"
    summary = found_post(rows[0], login_enabled)
    if user is not None and rows[0]["owner_id"] == user["user_id"]:
        summary.is_author = True
    return summary


@app.get("/api/my/found-items")
def list_my_found_items(
    request: Request, db: DB,
    q: Annotated[str, Query(max_length=100)] = "",
    region: Annotated[str | None, Query(max_length=80)] = None,
    location_id: Annotated[str | None, Query(max_length=80)] = None,
    category: Category | None = None,
) -> list[FoundSummary]:
    owner_id = auth.require_user(request, db)["user_id"]
    return [found_post(row, True) for row in found_catalog_items(db, q, region, location_id, category, owner_id=owner_id)]


def found_post(row: Row, login_enabled: bool) -> FoundSummary:
    return FoundSummary(
        item_id=row["item_id"], title=row["title"], category=row["category"],
        location=Location(**dict(row)), event_date=row["event_date"], status=row["status"],
        chat_available=login_enabled and bool(row["contactable"]),
        has_thumbnail=True if row["has_thumbnail"] else None,
    )


@app.post("/api/catalog/image-search")
async def search_catalog_by_image(
    request: Request, db: DB,
    view: Literal["all", "lost", "found"] = "all",
    q: Annotated[str, Query(max_length=100)] = "",
    region: Annotated[str | None, Query(max_length=80)] = None,
    location_id: Annotated[str | None, Query(max_length=80)] = None,
    category: Category | None = None,
    categories: Annotated[list[Category] | None, Query(max_length=7)] = None,
) -> list[FoundSummary | PublicLostItem]:
    published = view != "lost" and public_data_published(db)
    if view == "found" and not published:
        user = auth.require_user(request, db)
    else:
        user = auth.session_user(request, db) if view != "lost" else None
    owner_id = user["user_id"] if user is not None else None
    photo = await read_uploaded_photo(request)
    ranker: ImageRanker = request.app.state.image_ranker
    group = tuple(categories or ())

    def catalog_rows() -> tuple[list[Row], list[Row], list[Row]]:
        lost = [] if view == "found" else public_lost_items(
            db, q, region, location_id, category, include_examples=view == "all",
        )
        if group:
            lost = [row for row in lost if row["category"] in group]
        found = found_catalog_items(
            db, q, region, location_id, category, owner_id=owner_id, categories=group,
        ) if owner_id is not None else []
        references = [row for row in found_catalog_items(
            db, q, region, location_id, category, include_references=True, require_clear_thumbnail=True, categories=group,
        ) if row["status"] == "reference"] if published else []
        return lost, found, references

    def ranked_posts() -> list[FoundSummary | PublicLostItem]:
        lost, found, references = catalog_rows()
        candidates = chain(
            catalog_photos(db, lost, found, owner_id),
            reference_catalog_photos(db, references, ranker.reference_model_key),
        )
        order = ranker.rank(photo.content, candidates, limit=REFERENCE_SEARCH_LIMIT if references else None)
        if not order:
            return []
        # Read the published status again after inference in case a post was hidden or removed.
        lost, found, references = catalog_rows()
        posts: dict[str, FoundSummary | PublicLostItem] = {row["item_id"]: public_lost_post(row) for row in lost}
        posts.update((row["item_id"], found_post(row, True)) for row in found)
        login_enabled = auth.session_origin(request) is not None
        posts.update((row["item_id"], found_post(row, login_enabled)) for row in references)
        return [posts[item_id] for item_id in order if item_id in posts]

    slot = request.app.state.photo_description_slot
    if slot.locked():
        raise HTTPException(status_code=429, detail="다른 사진을 비교하고 있어요. 잠시 뒤 다시 검색해 주세요.")
    async with slot:
        return await run_in_threadpool(ranked_posts)


@app.post("/api/lost-items/with-image", status_code=201)
async def register_lost_item_with_image(
    request: Request, db: DB,
    x_lost_item: Annotated[str, Header(max_length=2500)],
    x_image_kind: Annotated[LostImageKind, Header()],
    x_lost_description: Annotated[str | None, Header(max_length=5400)] = None,
) -> RegistrationResult:
    owner_id = auth.registration_owner(request, db)
    try:
        fields = json.loads(unquote(x_lost_item, errors="strict"))
        if isinstance(fields, dict) and x_lost_description is not None:
            fields["description"] = b64decode(x_lost_description, validate=True).decode("utf-8")
        item = LostRegistration.model_validate(fields)
    except (ValidationError, UnicodeError, json.JSONDecodeError, Base64Error) as error:
        raise HTTPException(status_code=422, detail="분실글 입력 항목을 확인해 주세요.") from error
    require_location(db, item.location_id)
    photo = await read_uploaded_photo(request)
    return await run_in_threadpool(save_lost_item, db, item, owner_id, (x_image_kind, photo.content))


def save_lost_item(
    db: Connection, item: LostRegistration, owner_id: str | None,
    image: tuple[LostImageKind, bytes] | None = None,
) -> RegistrationResult:
    require_location(db, item.location_id)
    item_id = str(uuid4())
    with db:
        db.execute(
            """
            INSERT INTO items
                (item_id, kind, location_id, category, title, event_date, consent_to_publish, status, owner_id, description)
            VALUES (?, 'lost', ?, ?, ?, ?, ?, 'searching', ?, ?)
            """,
            (item_id, item.location_id, item.category, item.title, item.event_date.isoformat(),
             item.consent_to_publish, owner_id, item.description),
        )
        if image is not None:
            db.execute(
                "INSERT INTO lost_item_images (item_id, kind, content) VALUES (?, ?, ?)",
                (item_id, *image),
            )
    return RegistrationResult(item_id=item_id)


@app.get("/api/lost-items/{item_id}")
def public_lost_detail(item_id: str, db: DB, request: Request, response: Response) -> PublicLostDetail:
    row = public_lost_item(db, item_id)
    if row is None:
        raise HTTPException(status_code=404, detail="공개 분실글을 찾을 수 없어요.")
    user = auth.session_user(request, db)
    response.headers["Cache-Control"] = "private, no-store"
    return PublicLostDetail(
        **public_lost_post(row).model_dump(),
        description=row["description"],
        chat_available=auth.session_origin(request) is not None and row["owner_id"] is not None,
        is_author=True if user is not None and row["owner_id"] == user["user_id"] else None,
    )


@app.get("/api/lost-items/{item_id}/image")
def public_lost_image(item_id: str, db: DB) -> Response:
    image = db.execute(
        """
        SELECT p.content FROM lost_item_images p JOIN items i ON i.item_id = p.item_id
        WHERE i.item_id = ? AND i.kind = 'lost' AND i.consent_to_publish = 1
        """,
        (item_id,),
    ).fetchone()
    if image is None:
        raise HTTPException(status_code=404, detail="공개 이미지를 찾을 수 없어요.")
    return photo_response(image["content"])


@app.post("/api/found-items", status_code=201)
def register_found_item(item: FoundRegistration, request: Request, db: DB) -> RegistrationResult:
    owner_id = auth.registration_owner(request, db)
    require_location(db, item.location_id)
    item_id = str(uuid4())
    with db:
        db.execute(
            """
            INSERT INTO items
                (item_id, kind, location_id, category, title, event_date, features, status, owner_id, found_summary_public)
            VALUES (?, 'found', ?, ?, ?, ?, ?, 'held', ?, ?)
            """,
            (item_id, item.location_id, item.category, item.title, item.event_date.isoformat(), item.features,
             owner_id, item.consent_to_publish),
        )
    return RegistrationResult(item_id=item_id)


@app.post("/api/photo-description")
async def describe_photo(request: Request, db: DB) -> PhotoAnalysis:
    auth.registration_owner(request, db)
    describer = request.app.state.photo_describer
    if describer is None:
        raise HTTPException(status_code=503, detail="지금은 사진 설명을 만들 수 없어요. 직접 입력해 주세요.")
    slot = request.app.state.photo_description_slot
    if slot.locked():
        raise HTTPException(status_code=429, detail="다른 사진을 분석하고 있어요. 잠시 뒤 다시 시도해 주세요.")
    async with slot:
        photo = await read_uploaded_photo(request, read_capture_date=True)
        description = await run_in_threadpool(describer.describe, photo.content)
        return PhotoAnalysis(**description.model_dump(), captured_on=photo.captured_on)


@app.post("/api/candidates/check")
def check_candidates(query: CandidateQuery, request: Request, db: DB) -> CandidateResult:
    require_candidate_scope(db, query)
    return CandidateResult(has_candidate=matching.has_candidate(db, query, encoder=request.app.state.text_encoder))
