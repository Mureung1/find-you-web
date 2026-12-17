import json
import re
import unicodedata
from pathlib import Path


# kgu0209-jnu/find-you, dc6323cb, findyou/data/normalize.py (COLOR_SYNONYMS)
# The upstream catch-all "기타" groups patterns as well as colors.
COLOR_SYNONYMS = {
    "검정": ("검정", "검은", "검", "블랙", "black", "흑"),
    "흰색": ("흰", "하양", "하얀", "백", "화이트", "white", "아이보리", "ivory", "크림"),
    "회색": ("회", "그레이", "gray", "grey", "쥐"),
    "빨강": ("빨강", "빨간", "적", "레드", "red", "와인", "버건디", "알리자린", "홍"),
    "주황": ("주황", "오렌지", "orange"),
    "노랑": ("노랑", "노란", "황", "옐로", "옐로우", "yellow"),
    "초록": ("초록", "녹", "그린", "green", "연두", "올리브", "민트", "샤르트뢰즈", "역녹", "에메랄드", "선녹", "라임"),
    "파랑": ("파랑", "파란", "청", "블루", "blue", "코발트", "짙은청록", "청록"),
    "하늘": ("하늘", "스카이", "sky", "터키오이스", "터쿼이즈", "옥"),
    "남색": ("남", "네이비", "navy", "곤"),
    "보라": ("보라", "자주", "퍼플", "purple", "바이올렛"),
    "분홍": ("분홍", "핑크", "pink", "코럴", "산호", "퓨시아", "마젠타", "자홍"),
    "갈색": ("갈", "브라운", "brown", "밤", "고동", "카멜"),
    "베이지": ("베이지", "beige", "황토"),
    "카키": ("카키", "khaki"),
    "금색": ("금", "골드", "gold"),
    "은색": ("은", "실버", "silver"),
    "투명": ("투명", "clear"),
}
SEARCH_COLOR_VARIANTS = {
    "검정": ("까만", "까맣게", "까맣다", "시커먼"),
    "흰색": ("하얗게", "하얗다"),
    "회색": ("잿빛", "은회색"),
    "빨강": ("붉은",),
    "초록": ("푸른 초록",),
    "파랑": ("푸른",),
    "하늘": ("sky blue",),
    "남색": ("navy blue",),
}
GROUPS = json.loads(Path(__file__).with_name("fixtures").joinpath("item-synonyms.json").read_text("utf-8"))
ALIASES = {term: group for group, terms in GROUPS.items() for term in terms}
# Protect words containing shorter names, as in the team's synonyms.py.
ALIASES.update({word: word for word in ("키보드", "바지락", "도서관")})
ITEM_TERMS = re.compile("|".join(
    r"\s*".join(map(re.escape, term)) for term in sorted(ALIASES, key=len, reverse=True)
))


def _color_term(spelling: str) -> str:
    term = re.escape(spelling)
    suffix = r"(?:색상?|빛|\s+(?:색상?|빛)(?!\w))"
    if len(spelling) == 1 and spelling != "흰":
        # A single syllable often belongs to an unrelated word, such as '남성용'.
        return rf"(?<!\w){term}(?:{suffix}|(?!\w))"
    if spelling.isascii():
        term = rf"(?<![a-z]){term}(?![a-z])"
    elif spelling == "블루":
        term += r"(?!투스)"
    return rf"{term}(?:{suffix})?"


def _color_group(color: str, synonyms: tuple[str, ...]) -> str:
    spellings = {color, *synonyms, *SEARCH_COLOR_VARIANTS.get(color, ())}
    ordered = sorted(spellings, key=lambda spelling: (-len(spelling), spelling))
    alternatives = "|".join(_color_term(spelling) for spelling in ordered)
    return f"(?P<{color}>{alternatives})"


COLOR_TERMS = re.compile("|".join(
    _color_group(color, synonyms) for color, synonyms in COLOR_SYNONYMS.items()
))


def normalize_text(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def normalize_catalog_text(value: str) -> str:
    items = ITEM_TERMS.sub(lambda match: ALIASES["".join(match.group().split())], normalize_text(value))
    return COLOR_TERMS.sub(lambda match: match.lastgroup or match.group(), items)
