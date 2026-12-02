from dataclasses import dataclass
from datetime import date, datetime
from io import BytesIO
from struct import error as StructError

from fastapi import HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from PIL import ExifTags, Image, ImageFilter, ImageOps, UnidentifiedImageError

from .models import today_in_korea


MAX_PHOTO_BYTES = 8 * 1024 * 1024
MAX_PHOTOS = 4
MAX_PIXELS = 24_000_000
PHOTO_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}


@dataclass(frozen=True)
class PreparedPhoto:
    content: bytes
    captured_on: date | None


def _capture_date(source: Image.Image) -> date | None:
    try:
        exif = source.getexif()
        tag = ExifTags.Base.DateTimeOriginal
        recorded = exif.get_ifd(ExifTags.IFD.Exif).get(tag) or exif.get(tag)
        if not isinstance(recorded, str):
            return None
        captured_on = datetime.strptime(recorded.strip(" \0"), "%Y:%m:%d %H:%M:%S").date()
    except (ValueError, TypeError, SyntaxError, OSError, StructError):
        return None
    return captured_on if captured_on <= today_in_korea() else None


def _prepare_photo(data: bytes, declared_type: str | None = None, *, read_capture_date: bool = False) -> PreparedPhoto:
    if not data or len(data) > MAX_PHOTO_BYTES:
        raise ValueError("사진은 장당 8MB 이하로 올려 주세요.")
    try:
        with Image.open(BytesIO(data), formats=list(PHOTO_TYPES)) as source:
            actual_type = PHOTO_TYPES.get(source.format or "")
            if actual_type is None or (declared_type and actual_type != declared_type):
                raise ValueError("JPEG, PNG 또는 WebP 사진을 선택해 주세요.")
            if source.width * source.height > MAX_PIXELS or getattr(source, "is_animated", False):
                raise ValueError("2,400만 화소 이하의 정지 사진을 선택해 주세요.")
            oriented = ImageOps.exif_transpose(source).convert("RGBA")
            captured_on = _capture_date(source) if read_capture_date else None
            oriented.thumbnail((2000, 2000))
            clean = Image.new("RGB", oriented.size, "white")
            clean.paste(oriented, mask=oriented.getchannel("A"))
            output = BytesIO()
            clean.save(output, format="JPEG", quality=86, optimize=True)
            return PreparedPhoto(output.getvalue(), captured_on)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError("사진을 읽을 수 없어요. JPEG, PNG 또는 WebP 사진을 선택해 주세요.") from error


def sanitize_photo(data: bytes, declared_type: str | None = None) -> bytes:
    return _prepare_photo(data, declared_type).content


def demo_found_thumbnail(data: bytes, *, sensitive_category: bool) -> bytes:
    # Shrink and blur before encoding so the preview carries only coarse colors and shapes.
    side = 14 if sensitive_category else 40
    with Image.open(BytesIO(data)) as source:
        reduced = ImageOps.contain(source.convert("RGB"), (side, side), Image.Resampling.BOX)
        thumbnail = reduced.filter(ImageFilter.GaussianBlur(radius=1.6))
        thumbnail.info.clear()
        with BytesIO() as output:
            thumbnail.save(output, format="PNG")
            return output.getvalue()


def public_data_thumbnail(data: bytes) -> bytes:
    with Image.open(BytesIO(data)) as source, BytesIO() as output:
        thumbnail = source.convert("RGB")
        thumbnail.thumbnail((360, 360), Image.Resampling.LANCZOS)
        thumbnail.info.clear()
        thumbnail.save(output, format="JPEG", quality=90, optimize=True)
        return output.getvalue()


def photo_response(content: bytes, content_type: str = "image/jpeg") -> Response:
    return Response(
        content=content, media_type=content_type,
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": "inline",
            "Cross-Origin-Resource-Policy": "same-origin",
            "X-Content-Type-Options": "nosniff",
        },
    )


async def read_uploaded_photo(request: Request, *, read_capture_date: bool = False) -> PreparedPhoto:
    content_type = request.headers.get("content-type", "").partition(";")[0].lower()
    if content_type not in PHOTO_TYPES.values():
        raise HTTPException(status_code=415, detail="JPEG, PNG 또는 WebP 사진을 선택해 주세요.")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_PHOTO_BYTES:
            raise HTTPException(status_code=413, detail="사진은 장당 8MB 이하로 올려 주세요.")
        raw.extend(chunk)
    try:
        return await run_in_threadpool(_prepare_photo, bytes(raw), content_type, read_capture_date=read_capture_date)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
