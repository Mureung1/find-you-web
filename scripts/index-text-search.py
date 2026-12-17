"""Export the team synonym dictionary and normalized Korean sentence embeddings offline."""
import argparse
import ast
import json
from pathlib import Path
import sys

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.semantic import TextEncoder


# Descriptions disambiguate short nouns in the catalog, especially after quantization.
DESCRIPTIONS = {
    "텀블러": ["물을 담아 들고 다니는 보온 용기", "음료를 담는 휴대용 컵", "커피를 담는 컵"],
    "휴대폰": ["전화하고 문자를 보내는 기기", "손에 들고 통화하는 기계"],
    "이어폰": ["귀에 꽂고 음악 듣는 작은 기기", "귀 안에 넣는 무선 음향 기기", "귀에 끼고 노래 듣는 기기"],
    "헤드폰": ["머리에 쓰고 음악을 듣는 기기", "두 귀를 덮고 노래 듣는 장치", "귀를 감싸는 큰 음향 기기"],
    "지갑": ["돈과 카드를 넣어 다니는 작은 물건", "현금과 신용카드를 보관하는 가죽 소품", "돈이나 지폐를 넣는 곳"],
    "가방": ["어깨에 메고 짐을 넣는 물건", "책이나 짐을 넣어 등에 메는 물건"],
    "외투": ["추울 때 옷 위에 걸치는 두꺼운 옷", "겨울에 입는 겉옷"],
    "신발": ["발에 신고 걷거나 뛰는 물건"],
    "귀금속": ["손목에 차는 장신구"],
    "모자": ["머리에 쓰는 햇빛 가리개", "머리에 쓰는 패션 소품"],
    "목도리": ["겨울에 목에 두르는 천", "추울 때 목을 감싸는 방한 용품"],
    "장갑": ["추울 때 손에 끼는 방한 용품", "손가락을 따뜻하게 감싸는 물건"],
    "우산": ["비가 올 때 펼쳐서 쓰는 물건", "비를 피하기 위해 쓰는 물건", "비 오는 날 비를 막아주는 도구"],
    "안경": ["눈이 나빠서 쓰는 시력 교정용 렌즈와 테", "눈에 쓰는 물건", "눈부심을 막아 주는 색이 있는 렌즈"],
    "열쇠": ["자동차 문을 여는 리모컨", "차 문을 잠그고 시동을 거는 물건"],
    "보조배터리": ["밖에서 스마트폰을 충전하는 휴대용 전원", "휴대폰 전기가 부족할 때 연결하는 충전용 배터리"],
    "충전기": ["콘센트에 꽂아 전기를 공급하는 기기", "휴대폰을 충전할 때 꽂는 줄"],
    "시계": ["손목에 차고 시간을 보는 물건", "시간을 알려주는 손목 기기", "시간을 보는 것"],
    "태블릿": ["화면에 펜으로 필기하는 휴대용 컴퓨터"],
    "인형": ["부드러운 동물 모양 봉제 장난감"],
    "마우스": ["컴퓨터 커서를 움직이고 클릭하는 장치"],
    "헬멧": ["자전거나 오토바이를 탈 때 머리를 보호하는 장비", "안전모"],
    "수건": ["물기를 닦는 천", "몸을 닦는 타월"],
    "파우치": ["화장품을 담는 작은 주머니"],
    "장난감": ["어린이가 갖고 노는 놀이 도구"],
}


def build(source: Path, model: Path):
    # Only extract data. The team's preprocessing imports pandas and other training dependencies.
    module = ast.parse(source.read_text("utf-8"))
    groups = next(ast.literal_eval(node.value) for node in module.body
                  if isinstance(node, ast.AnnAssign) and node.target.id == "SYNONYM_GROUPS")
    for name, extra in {
        "헤드폰": ["해드폰", "해드셋", "headphone", "headphones", "headset"],
        "노트북": ["랩톱"], "이어폰": ["유선이어폰"], "헬멧": ["안전모"],
        "수건": ["타월", "타올"], "마우스": [], "장난감": [],
    }.items():
        groups.setdefault(name, []).extend(extra)
    groups = {name: list(dict.fromkeys([name, *terms])) for name, terms in groups.items()}
    torch.set_num_threads(4)
    encoder = TextEncoder(model)
    labels = [(item, text) for item, phrases in DESCRIPTIONS.items() for text in phrases]
    vectors = encoder.encode([text for _, text in labels])
    index = [[item, np.rint(vector * 500).astype(int).tolist()]
             for (item, _), vector in zip(labels, vectors, strict=True)]
    (ROOT / "public/text-intents-v1.json").write_text(
        json.dumps(index, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    (ROOT / "backend/fixtures/item-synonyms.json").write_text(
        "{\n" + ",\n".join(f'  "{k}": ' + json.dumps(v, ensure_ascii=False)
                           for k, v in groups.items()) + "\n}\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("synonyms", type=Path)
    parser.add_argument("model", type=Path)
    args = parser.parse_args()
    build(args.synonyms, args.model)
