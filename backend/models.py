from datetime import date, datetime, timedelta, timezone
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator


class Category(StrEnum):
    ELECTRONICS = "electronics"
    WALLET = "wallet"
    CARD = "card"
    ACCESSORY = "accessory"
    CLOTHING = "clothing"
    BAG = "bag"
    OTHER = "other"


CATEGORY_LABELS = {
    Category.ELECTRONICS: "전자기기",
    Category.WALLET: "지갑",
    Category.CARD: "카드·신분증",
    Category.ACCESSORY: "생활용품",
    Category.CLOTHING: "의류·잡화",
    Category.BAG: "가방",
    Category.OTHER: "기타",
}

LocationID = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
LostImageKind = Literal["uploaded", "illustration"]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
Features = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]
LostDescription = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


def today_in_korea() -> date:
    return datetime.now(timezone(timedelta(hours=9))).date()


class Location(BaseModel):
    location_id: str
    region: str
    dong: str


class Coordinates(BaseModel):
    model_config = ConfigDict(extra="forbid")

    latitude: Annotated[float, Field(strict=True, ge=-90, le=90)]
    longitude: Annotated[float, Field(strict=True, ge=-180, le=180)]


class CandidateQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: LocationID | None = None
    region: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)] | None = None
    category: Category
    features: Features

    @model_validator(mode="after")
    def validate_scope(self) -> Self:
        if (self.location_id is None) == (self.region is None):
            raise ValueError("동네 또는 지역 중 한 가지를 선택해 주세요.")
        return self


class CandidateResult(BaseModel):
    has_candidate: bool


class PhotoDescription(BaseModel):
    title: Title | None
    description: Features
    category: Category | None


class PhotoAnalysis(PhotoDescription):
    captured_on: date | None


class Registration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: LocationID
    category: Category
    title: Title
    event_date: date

    @field_validator("event_date")
    @classmethod
    def validate_event_date(cls, event_date: date) -> date:
        if event_date > today_in_korea():
            raise ValueError("날짜는 오늘 또는 이전이어야 합니다.")
        return event_date


class LostRegistration(Registration):
    consent_to_publish: bool = False
    description: LostDescription = ""


class FoundRegistration(Registration):
    features: Features
    consent_to_publish: bool = False


class RegistrationResult(BaseModel):
    item_id: str


class PublicExampleSource(BaseModel):
    name: str
    url: str
    found_on: date


class PublicLostItem(BaseModel):
    item_id: str
    title: str
    category: Category
    location: Location
    event_date: date
    status: Literal["searching", "returned"]
    example_source: PublicExampleSource | None = None
    image_kind: LostImageKind | None = None


class PublicLostDetail(PublicLostItem):
    description: str
    chat_available: bool
    is_author: Literal[True] | None = Field(default=None, exclude_if=lambda value: value is None)


class FoundSummary(BaseModel):
    kind: Literal["found"] = "found"
    item_id: str
    title: str
    category: Category
    location: Location
    event_date: date
    status: Literal["held", "returned", "reference"]
    chat_available: bool
    has_thumbnail: Literal[True] | None = Field(default=None, exclude_if=lambda value: value is None)
    is_author: Literal[True] | None = Field(default=None, exclude_if=lambda value: value is None)
