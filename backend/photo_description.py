"""Describe newly uploaded items with the team's OpenCLIP prompts, without its search index."""

from __future__ import annotations

from hashlib import file_digest
from io import BytesIO
from pathlib import Path
from typing import TYPE_CHECKING

from PIL import Image, ImageOps

from .models import Category, PhotoDescription

if TYPE_CHECKING:
    from torch import Tensor


# Prompts and Korean labels adapted from findyou/matching/{analyzer,describer}.py in the team repository.
ITEMS = {
    "우산": (Category.ACCESSORY, ("an umbrella", "a folding umbrella", "a long umbrella")),
    "텀블러": (Category.ACCESSORY, ("a tumbler", "a reusable water bottle", "a thermos flask")),
    "안경": (Category.CLOTHING, ("a pair of eyeglasses", "a glasses case")),
    "선글라스": (Category.CLOTHING, ("a pair of sunglasses",)),
    "열쇠": (Category.ACCESSORY, ("a metal key", "a bunch of keys")),
    "자동차 열쇠": (Category.ACCESSORY, ("a car key", "a car key fob")),
    "파우치": (Category.BAG, ("a small pouch", "a cosmetic pouch")),
    "목도리": (Category.CLOTHING, ("a scarf", "a muffler")),
    "담요": (Category.ACCESSORY, ("a blanket",)),
    "화장품": (Category.ACCESSORY, ("a cosmetic product", "a tube of facial cleanser", "a lipstick")),
    "인형": (Category.ACCESSORY, ("a stuffed toy", "a doll", "a keychain toy")),
    "모자": (Category.CLOTHING, ("a hat", "a baseball cap", "a beanie")),
    "옷": (Category.CLOTHING, ("a jacket", "a padded coat", "a sweater", "a hoodie", "a shirt", "pants", "a skirt")),
    "장갑": (Category.CLOTHING, ("a pair of gloves",)),
    "신발": (Category.CLOTHING, ("a pair of shoes", "sneakers", "boots", "slippers", "sandals")),
    "귀금속": (Category.CLOTHING, ("a necklace", "a ring", "earrings", "a bracelet")),
    "필통": (Category.ACCESSORY, ("a pencil case",)),
    "무선 이어폰": (Category.ELECTRONICS, ("wireless earbuds", "an earbud charging case", "a single wireless earbud")),
    "보조배터리": (Category.ELECTRONICS, ("a portable power bank", "a battery pack")),
    "스마트워치": (Category.ELECTRONICS, ("a smartwatch",)),
    "헤드폰": (Category.ELECTRONICS, ("headphones",)),
    "충전기": (Category.ELECTRONICS, ("a phone charger", "a charging cable")),
    "태블릿": (Category.ELECTRONICS, ("a tablet computer", "an ipad")),
    "노트북": (Category.ELECTRONICS, ("a laptop computer",)),
    "휴대폰": (Category.ELECTRONICS, ("a smartphone", "a mobile phone")),
    "카드": (Category.CARD, ("a bank card", "a transportation card", "an identity card")),
    "지갑": (Category.WALLET, ("a wallet", "a leather wallet", "a card wallet")),
    "가방": (Category.BAG, ("a bag", "a backpack", "a handbag", "a tote bag", "a shoulder bag")),
    "쇼핑백": (Category.BAG, ("a shopping bag", "a paper bag", "a plastic bag with items")),
    "서류": (Category.OTHER, ("documents", "papers", "an envelope")),
    "책": (Category.OTHER, ("a book", "a notebook")),
    "운동용품": (Category.OTHER, ("a ball", "a golf club", "a tennis racket", "sports equipment")),
    "현금": (Category.OTHER, ("cash", "banknotes")),
    "상품권": (Category.OTHER, ("a gift certificate", "a gift voucher")),
    "판단 어려움": (None, ("an unidentifiable object", "an empty background", "a landscape with no item")),
}
SUBTYPES = {
    "우산": {
        "장우산": ("a long straight umbrella", "a stick umbrella"),
        "접이식 우산": ("a compact folding umbrella", "a short folded umbrella"),
        "투명 비닐우산": ("a clear plastic umbrella", "a transparent umbrella"),
    },
    "지갑": {
        "반지갑": ("a bifold wallet",),
        "장지갑": ("a long wallet", "a long zip wallet"),
        "카드지갑": ("a slim card holder", "a card case"),
        "동전지갑": ("a small coin purse",),
    },
    "가방": {
        "백팩": ("a backpack",),
        "숄더백": ("a shoulder bag", "a handbag"),
        "토트백": ("a tote bag", "an eco bag"),
        "크로스백": ("a crossbody bag", "a messenger bag"),
        "캐리어": ("a suitcase", "a rolling luggage"),
        "파우치형 가방": ("a small pouch bag",),
    },
    "무선 이어폰": {
        "이어폰 충전 케이스": ("an earbuds charging case", "an airpods case"),
        "이어폰 한쪽": ("a single wireless earbud",),
    },
    "모자": {
        "야구모자": ("a baseball cap",),
        "비니": ("a knitted beanie",),
        "버킷햇": ("a bucket hat",),
    },
    "옷": {
        "패딩": ("a puffer jacket", "a padded coat"),
        "코트": ("a long wool coat",),
        "후드티": ("a hoodie",),
        "니트": ("a knit sweater",),
        "셔츠": ("a shirt",),
        "바지": ("pants", "trousers"),
    },
    "휴대폰": {
        "아이폰": ("an iphone",),
        "갤럭시 휴대폰": ("a samsung galaxy phone",),
        "폴더블폰": ("a foldable flip phone",),
    },
    "카드": {
        "신용·체크카드": ("a credit card", "a bank card"),
        "교통카드": ("a transportation card", "a t-money card"),
        "신분증": ("an id card", "a driver's license", "a student id card"),
    },
    "열쇠": {"열쇠": ("a metal key", "a bunch of keys"), "열쇠고리": ("a keychain",)},
    "텀블러": {
        "텀블러": ("a tumbler with a lid",),
        "물병": ("a plastic water bottle",),
        "보온병": ("a thermos flask",),
    },
}
COLORS = {
    "검정색": ("black",), "흰색": ("white",), "회색": ("gray",), "빨간색": ("red",),
    "주황색": ("orange",), "노란색": ("yellow",), "초록색": ("green",), "파란색": ("blue",),
    "하늘색": ("light blue",), "남색": ("navy blue",), "보라색": ("purple",), "분홍색": ("pink",),
    "갈색": ("brown",), "베이지색": ("beige",), "카키색": ("khaki",), "금색": ("gold",), "은색": ("silver",),
}
MATERIALS = {
    "가죽": ("leather",), "천": ("fabric", "cloth"), "플라스틱": ("plastic",),
    "금속": ("metal",), "종이": ("paper",), "비닐": ("vinyl", "a plastic bag material"),
}
PATTERNS = {
    "무늬 없음": ("plain solid color", "no pattern"),
    "체크무늬": ("plaid", "checkered pattern"),
    "줄무늬": ("striped pattern",), "꽃무늬": ("floral pattern",),
    "캐릭터 그림": ("a cartoon character print",), "로고·글자": ("a brand logo", "printed text"),
}
ITEM_TEMPLATES = ("a photo of {}.", "a close-up photo of {}.")
COLOR_TEMPLATES = ("a photo of a {} object.", "a {} colored item.")


def _particle(word: str, with_final: str, without_final: str) -> str:
    final = (ord(word[-1]) - ord("가")) % 28
    if with_final == "으로" and final == 8:
        final = 0
    return word + (with_final if final else without_final)


def _top(
    image: Tensor, labels: tuple[str, ...], vectors: Tensor, count: int = 1, scale: float = 50,
) -> list[tuple[str, float]]:
    scores, indices = ((vectors @ image) * scale).softmax(dim=0).topk(count)
    return [(labels[index], score) for index, score in zip(indices.tolist(), scores.tolist(), strict=True)]


class PhotoDescriber:
    def __init__(self, model_dir: Path):
        for filename in ("open_clip_config.json", "open_clip_model.safetensors"):
            if not (model_dir / filename).is_file():
                raise ValueError(f"FIND_YOU_PHOTO_MODEL_PATH is missing {filename}")

        with (model_dir / "open_clip_model.safetensors").open("rb") as weights:
            fingerprint = file_digest(weights, "sha256")
        fingerprint.update((model_dir / "open_clip_config.json").read_bytes())
        self.model_key = fingerprint.hexdigest()

        import open_clip
        import torch

        self.torch = torch
        self.model, _, self.preprocess = open_clip.create_model_and_transforms(
            f"local-dir:{model_dir.resolve()}", require_pretrained=True,
        )
        self.model.eval()
        self.tokenize = open_clip.get_tokenizer("ViT-B-32")
        with torch.inference_mode():
            self.items = self._encode_labels({name: prompts for name, (_, prompts) in ITEMS.items()}, ITEM_TEMPLATES)
            self.subtypes = {item: self._encode_labels(labels, ITEM_TEMPLATES) for item, labels in SUBTYPES.items()}
            self.colors = self._encode_labels(COLORS, COLOR_TEMPLATES)
            self.materials = self._encode_labels(MATERIALS, ("an object made of {}.",))
            self.patterns = self._encode_labels(PATTERNS, ("an object with {}.",))

    def _encode_labels(
        self, labels: dict[str, tuple[str, ...]], templates: tuple[str, ...],
    ) -> tuple[tuple[str, ...], Tensor]:
        groups = [[template.format(prompt) for prompt in prompts for template in templates] for prompts in labels.values()]
        tokens = self.tokenize([prompt for group in groups for prompt in group])
        vectors = self.torch.cat([self.model.encode_text(batch, normalize=True) for batch in tokens.split(32)])
        means = self.torch.stack([vectors.mean(dim=0) for vectors in vectors.split([len(group) for group in groups])])
        return tuple(labels), self.torch.nn.functional.normalize(means)

    def _pixels(self, photo: bytes) -> Tensor:
        with Image.open(BytesIO(photo)) as source:
            side = max(source.size)
            square = ImageOps.pad(source.convert("RGB"), (side, side), color="white")
            return self.preprocess(square)

    def image_vectors(self, photos: list[bytes]) -> list[list[float]]:
        with self.torch.inference_mode():
            pixels = self.torch.stack([self._pixels(photo) for photo in photos])
            return self.model.encode_image(pixels, normalize=True).tolist()

    def describe(self, photo: bytes) -> PhotoDescription:
        with self.torch.inference_mode():
            vector = self.model.encode_image(self._pixels(photo).unsqueeze(0), normalize=True)[0]
            (item, confidence), (alternative, _) = _top(vector, *self.items, count=2, scale=100)
            category = ITEMS[item][0]
            if category is None or confidence < 0.35:
                return PhotoDescription(
                    title=None, category=None,
                    description="물건 종류를 확실히 판단하기 어려워요. 사진을 다시 고르거나 직접 입력해 주세요.",
                )

            if item in self.subtypes:
                [(subtype, score)] = _top(vector, *self.subtypes[item])
                if score >= 0.5:
                    item = subtype
            (color, color_score), (second_color, second_score) = _top(vector, *self.colors, count=2, scale=100)
            [(material, material_score)] = _top(vector, *self.materials)
            [(pattern, pattern_score)] = _top(vector, *self.patterns)

        clear_color = color_score - second_score >= 0.15
        title = f"{color} {item}" if clear_color else item
        visual = title if clear_color else f"{color} 또는 {second_color}의 {item}"
        description = f"{_particle(visual, '으로', '로')} 보입니다."
        if confidence < 0.6 and alternative != "판단 어려움":
            description += f" {alternative}일 수도 있습니다."
        if material_score >= 0.6:
            description += f" 재질은 {_particle(material, '으로', '로')} 추정됩니다."
        if pattern_score >= 0.6 and pattern != "무늬 없음":
            description += f" {_particle(pattern, '이', '가')} 보입니다."
        return PhotoDescription(title=title, category=category, description=description)
