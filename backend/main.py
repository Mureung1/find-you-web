import os
from asyncio import Semaphore
from contextlib import asynccontextmanager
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

from . import auth, claims, management, matching
from .db import initialize, owned_found_items, public_lost_items
from .dependencies import DB, require_location
from .images import photo_response, read_uploaded_photo
from .image_search import ImageRanker, catalog_photos
from .models import (
    CandidateQuery, CandidateResult, Category, Coordinates, FoundRegistration, Location,
    LostImageKind, LostRegistration, OwnedFoundSummary, PhotoAnalysis, PublicLostItem, RegistrationResult,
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
    user = auth.current_user(db, request.cookies.get(auth.SESSION_COOKIE)) if login else None
    account = {**dict(user), "is_admin": auth.is_admin(request, user["user_id"])} if user else None
    return {
        "google_client_id": login.client_id if login else None,
        "origin": login.origin if login else None,
        "user": account,
        "demo_mode": request.app.state.demo_mode,
        "photo_description_available": request.app.state.photo_describer is not None,
    }


@app.post("/api/auth/google")
async def google_login(request: Request, db: DB) -> RedirectResponse:
    login = request.app.state.google_login
    if login is None:
        raise HTTPException(status_code=503, detail="Google 로그인 설정을 준비 중입니다.")
    credential = await auth.google_credential(request)
    headers = {"Cache-Control": "no-store"}
    try:
        subject, name = await run_in_threadpool(auth.verify_google_identity, credential, login.client_id)
    except (ValueError, GoogleAuthError):
        return RedirectResponse("/login?error=google", status_code=303, headers=headers)

    token = auth.start_session(db, subject, name, request.cookies.get(auth.SESSION_COOKIE))
    response = RedirectResponse("/", status_code=303, headers=headers)
    response.set_cookie(
        auth.SESSION_COOKIE, token, max_age=auth.SESSION_SECONDS,
        httponly=True, secure=login.secure_cookie, samesite="lax",
    )
    return response


@app.post("/api/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: DB) -> None:
    login = request.app.state.google_login
    if login is None:
        return
    auth.require_same_origin(request, login)
    token = request.cookies.get(auth.SESSION_COOKIE)
    if token:
        with db:
            auth.end_session(db, token)
    response.delete_cookie(auth.SESSION_COOKIE, httponly=True, secure=login.secure_cookie, samesite="lax")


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


@app.get("/api/my/found-items")
def list_my_found_items(
    request: Request, db: DB,
    q: Annotated[str, Query(max_length=100)] = "",
    region: Annotated[str | None, Query(max_length=80)] = None,
    location_id: Annotated[str | None, Query(max_length=80)] = None,
    category: Category | None = None,
) -> list[OwnedFoundSummary]:
    owner_id = auth.require_user(request, db)["user_id"]
    return [owned_found_post(row) for row in owned_found_items(db, owner_id, q, region, location_id, category)]


def owned_found_post(row: Row) -> OwnedFoundSummary:
    return OwnedFoundSummary(
        item_id=row["item_id"], title=row["title"], category=row["category"],
        location=Location(**dict(row)), event_date=row["event_date"], status=row["status"],
    )


@app.post("/api/catalog/image-search")
async def search_catalog_by_image(
    request: Request, db: DB,
    view: Literal["all", "lost", "found"] = "all",
    q: Annotated[str, Query(max_length=100)] = "",
    region: Annotated[str | None, Query(max_length=80)] = None,
    location_id: Annotated[str | None, Query(max_length=80)] = None,
    category: Category | None = None,
) -> list[OwnedFoundSummary | PublicLostItem]:
    owner_id = None
    if view == "found":
        owner_id = auth.require_user(request, db)["user_id"]
    elif view == "all" and request.app.state.google_login:
        user = auth.current_user(db, request.cookies.get(auth.SESSION_COOKIE))
        if user is not None:
            owner_id = user["user_id"]
    photo = await read_uploaded_photo(request)
    ranker: ImageRanker = request.app.state.image_ranker

    def catalog_rows() -> tuple[list[Row], list[Row]]:
        lost = [] if view == "found" else public_lost_items(
            db, q, region, location_id, category, include_examples=view == "all",
        )
        found = owned_found_items(db, owner_id, q, region, location_id, category) if owner_id is not None else []
        return lost, found

    def ranked_posts() -> list[OwnedFoundSummary | PublicLostItem]:
        lost, found = catalog_rows()
        order = ranker.rank(photo.content, catalog_photos(db, lost, found, owner_id))
        if not order:
            return []
        # Read the published status again after inference in case a post was hidden or removed.
        lost, found = catalog_rows()
        posts: dict[str, OwnedFoundSummary | PublicLostItem] = {row["item_id"]: public_lost_post(row) for row in lost}
        posts.update((row["item_id"], owned_found_post(row)) for row in found)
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
) -> RegistrationResult:
    owner_id = auth.registration_owner(request, db)
    try:
        item = LostRegistration.model_validate_json(unquote(x_lost_item, errors="strict"))
    except (ValidationError, UnicodeError) as error:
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
            INSERT INTO items (item_id, kind, location_id, category, title, event_date, consent_to_publish, status, owner_id)
            VALUES (?, 'lost', ?, ?, ?, ?, ?, 'searching', ?)
            """,
            (item_id, item.location_id, item.category, item.title, item.event_date.isoformat(), item.consent_to_publish, owner_id),
        )
        if image is not None:
            db.execute(
                "INSERT INTO lost_item_images (item_id, kind, content) VALUES (?, ?, ?)",
                (item_id, *image),
            )
    return RegistrationResult(item_id=item_id)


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
            INSERT INTO items (item_id, kind, location_id, category, title, event_date, features, status, owner_id)
            VALUES (?, 'found', ?, ?, ?, ?, ?, 'held', ?)
            """,
            (item_id, item.location_id, item.category, item.title, item.event_date.isoformat(), item.features, owner_id),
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
    require_location(db, query.location_id)
    return CandidateResult(has_candidate=matching.has_candidate(db, query, encoder=request.app.state.text_encoder))
