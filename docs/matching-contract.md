# Find you 매칭 모듈 계약

서비스는 동네 목록, 등록, 공개 조회, 비공개 저장 및 반환 상태를 관리합니다. 팀 모듈은 원본 자료 정제, 특징 추출, 검색 인덱스, 후보 순위 및 품질 평가를 담당합니다.

## 신규 등록 사진의 설명

등록 양식에서 사진을 선택하면 `POST /api/photo-description`으로 JPEG·PNG·WebP 사진 한 장(8MB 이하)을 요청 본문에 보냅니다. 사이트의 등록 권한을 확인한 뒤 서버의 OpenCLIP 모델이 물건 이름, 서비스 물건 종류, 한국어 설명을 반환합니다. 응답 예시는 `{ "title": "검정색 장우산", "category": "accessory", "description": "검정색 장우산으로 보입니다.", "captured_on": "2026-11-21" }`입니다. 종류를 판단하기 어려우면 `title`과 `category`는 `null`입니다. 원본 EXIF의 `DateTimeOriginal`이 없거나 올바른 과거·오늘 날짜가 아니면 `captured_on`은 `null`입니다. `GET /api/auth/session`의 `photo_description_available`이 참일 때 기능을 표시합니다.

[팀원의 사진 분석 코드](https://github.com/kgu0209-jnu/find-you/tree/dc6323cb5a6702a84d0e7b9c481bd87c1a02e549/findyou/matching)에서 물건·색상·재질·무늬를 판별하는 프롬프트와 문장 생성을 가져왔습니다. 신규 사진은 OpenCLIP의 텍스트 라벨과 비교하며 팀 이미지 인덱스, 동네, 보관 상태 없이 처리합니다. 사진을 분석할 때만 촬영일을 읽고 모델에는 메타데이터를 제거한 사진을 보냅니다. 양식은 이름과 종류를 자동으로 입력하고, 분실물에 한해 촬영일을 분실일로 제안합니다. 사용자가 확인하고 수정한 값은 기존 등록 API로 저장됩니다.

## 팀의 2026-11-23 자료

팀 ZIP의 `data/export`에는 포털기관·경찰관서 습득물 23,255건, 개인정보를 가린 사진 6,448장과 합성 평가 509건이 있습니다. 원본 API 응답, 정제한 레코드와 텍스트·사진 벡터 인덱스는 ZIP의 별도 디렉터리에 있습니다. 가리기 전 원본 사진은 팀 ZIP에 포함되지 않습니다. 팀은 사전학습 모델인 ko-sroberta-multitask와 OpenCLIP으로 글과 사진을 벡터로 변환했습니다.

팀 자료의 `items.json`은 `items`를 포함하는 객체이고, `eval_cases.json`은 `cases`를 포함하는 객체입니다. 법정동 코드와 현재 보관 상태가 없어 서비스의 소유 확인·반환용 DB에는 직접 넣지 않습니다. 아래 명령은 답이 없는 사례의 `exclude_item_ids`를 적용해 전체 자료의 텍스트 검색을 평가합니다. 텍스트가 있는 409건을 사용하고 사진 전용 100건은 건너뜁니다. 이 결과는 동네 필터가 적용된 서비스의 정확도와 구분해 해석합니다.

```powershell
& .\.venv\Scripts\python.exe -m backend.team_evaluation --source temp/team-export
& .\.venv\Scripts\python.exe -m backend.team_evaluation --source temp/team-export --text-model temp/team-text-model
```

두 번째 명령에는 CPU용 PyTorch와 Sentence Transformers가 필요합니다. 고정 버전의 토크나이저, 모듈 설정, `model.safetensors`를 준비합니다. [한국어 모델의 고정 버전](https://huggingface.co/jhgan/ko-sroberta-multitask/tree/8fca7c9c98c26599be0e14b9916b11a756a26f19)

같은 폴더를 FastAPI의 `FIND_YOU_TEXT_MODEL_PATH`에 지정하면 서비스 DB에서 선택한 지역 범위와 물건 종류에 해당하는 습득물의 텍스트 의미 비교를 시험할 수 있습니다. 모델은 서버에서 한 번 로드하고 텍스트는 로컬에서 처리합니다. 시험 임계값은 0.90입니다. 기본 실행에서는 어절 순서와 문자열 유사도를 비교합니다.

```powershell
& .\.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cpu 'torch>=2.6,<3'
& .\.venv\Scripts\python.exe -m pip install 'sentence-transformers>=5.1,<6'
```

전체 자료의 정답 있는 300건 중 상위 5개에 정답을 포함한 건수는 키워드 96건, 의미 모델 91건이었습니다. 후보 반환 기준을 적용하면 키워드는 정답 없는 109건 중 106건에 후보를 반환했고, 의미 모델은 1건에 후보를 반환했습니다. 의미 모델은 정답이 있는 경우에도 300건 중 1건에만 후보를 반환해 미리보기의 기본 설정은 유지했습니다.

공공데이터 게시판으로 설정된 DB에는 `data.zip`에서 유효한 사진이 있고 `pii_masked`가 `false`이며 `image_masked_regions`가 `0`인 습득물을 원자료 제목으로 게시합니다. 이 DB에서는 기본 예시 글을 만들지 않습니다. 원자료에 법정동이 없으므로 광역 지역과 습득일을 사용하고 동네는 `동네 미상`으로 표시합니다. 지역도 확인할 수 없으면 `지역 미상`으로 표시합니다. 공개 자료의 상태는 `reference`이고 원본 사진은 서버의 비공개 저장소에서 관리합니다. 소유 확인 후보와 반환에는 사용자 작성 습득글을 사용합니다.

## 공개 분실글의 공공데이터 예시

시연 모드에서는 팀이 수집한 경찰청의 2026년 11월 1~7일 습득물 데이터에서 물건 이름·종류·색상을 골라 공개 분실글 예시 6건으로 제공합니다. 동네·분실일·상태는 시연용입니다. 목록과 상세 화면의 사진은 물건을 설명하기 위해 생성한 참고 이미지입니다. 상세의 ‘출처 및 사진 정보’에서 원자료 습득일과 제공 기관 링크를 확인할 수 있습니다. [경찰청 포털기관 습득물정보 조회 서비스](https://www.data.go.kr/data/15057670/openapi.do)와 [경찰청 습득물정보 조회 서비스](https://www.data.go.kr/data/15058696/openapi.do)를 사용했습니다.

`GET /api/lost-items`의 예시 글에는 `example_source`로 출처 이름(`name`), 공공데이터포털 주소(`url`), 원자료의 습득일(`found_on`)을 반환합니다. 일반 공개 글은 이 값이 `null`입니다. 원자료의 관리 번호, 보관 장소, 사진과 식별 특징은 공개 예시에 사용하지 않습니다.

## 게시판 검색과 첨부 이미지

### 게시판 동의어와 문장 검색

- `backend/fixtures/item-synonyms.json`은 팀의 `findyou/matching/synonyms.py`에서 내보낸 사전과 서비스의 추가 표현을 담습니다. 게시판과 API는 긴 물품명부터 띄어쓰기를 무시하고 같은 개념으로 바꿉니다. 공개 요약과 물건 이름을 검색하며 게시글 자체는 변경하지 않습니다.
- 동의어와 일반 검색으로 찾지 못한 한국어 설명은 `public/text-worker-v1.mjs`에서 처리합니다. 첫 의미 검색에서 [ko-sroberta-multitask](https://huggingface.co/jhgan/ko-sroberta-multitask/tree/8fca7c9c98c26599be0e14b9916b11a756a26f19)의 INT8 ONNX 모델, 단어장과 WASM 약 123MB를 브라우저로 받아 해시를 검증하고 캐시합니다. 모델 제공자에게 검색어를 보내지 않습니다. 기존 게시판 API는 검색어와 해석한 품목을 받습니다.
- WordPiece로 입력을 나누고 토큰 벡터의 평균을 정규화해 `public/text-intents-v1.json`에 있는 물품 설명 벡터와 코사인 유사도를 구합니다. 품목별 최고점이 0.65 이상이고 다음 품목과 0.04 이상 차이 나야 그 품목으로 다시 검색합니다. 색상, 동네, 분실·습득 구분, 카테고리 필터를 유지합니다. 모델이 없는 경우 동의어 검색은 계속 작동합니다.
- 사전이나 물품 설명이 바뀌면 Sentence Transformers와 CPU용 torch가 설치된 환경에서 `python scripts/index-text-search.py <synonyms.py 경로> <로컬 모델 폴더>`를 실행합니다. 벡터는 768차원이며 각 원소를 500배 하고 반올림합니다. 서버의 소유 확인과 비공개 특징 검색은 이 색인을 사용하지 않습니다.

### 브라우저 사진 검색

- 홈과 두 게시판의 사진 목록은 `backend/fixtures/photo-gallery.json`에 있는 486건(분실 241건, 습득 245건)으로 구성합니다. 경찰청 공공데이터 중 공개 허용된 사진의 축소본만 사용하고 지역·날짜·상황은 가상입니다. [포털기관](https://www.data.go.kr/data/15057670/openapi.do)과 [경찰관서](https://www.data.go.kr/data/15058696/openapi.do)가 출처입니다. 테스트용 검정색 헤드폰 사진은 포털기관 자료이며 게시물과 인덱스에서 제외합니다.
- 로그인 없이 사진을 고르면 기기에서 정사각형으로 흰 여백을 넣고 224×224로 축소합니다. Web Worker가 OpenCLIP ViT-B/32 INT8 모델로 정규화한 512차원 벡터를 만듭니다. `POST /photo-match`는 JSON 객체 `{ "vector": [...], "shade": 50 }`를 받아 공개 게시물 ID만 유사도 내림차순으로 반환합니다. 선택값 `shade`는 224×224 입력의 중앙 134×134 영역에서 밝기((77R + 150G + 29B) >> 8)의 20번째 백분위수인 0~255 정수입니다. 코사인 유사도에서 두 사진의 밝기 차이 × 0.16 / 255를 뺍니다. 기존 클라이언트처럼 이 값을 생략하면 코사인 유사도만 사용합니다. 모델을 불러오지 못하면 10×10 색상 표본의 64구간 빈도 `{ "colors": [...] }`를 보내 히스토그램 교집합으로 순위를 매깁니다. 요청은 24KiB 이내이며 파일, ID, 점수, 비공개 정보는 입력하지 않습니다.
- 예시 인덱스는 `src/lib/photo-signatures.json`에 저장합니다. 모델과 같은 전처리를 거친 L2 정규화 벡터의 각 값을 100,000배 해서 반올림한 정수, 밝기와 색상 빈도를 사용합니다. 모델 체크섬과 파일 출처는 `public/photo-worker-v1.mjs`에 있습니다. 사진을 교체할 때는 Pillow, NumPy, ONNX Runtime이 설치된 로컬 환경에서 `python scripts/index-photo-gallery.py <모델 조각 폴더>`로 다시 생성합니다. 모델을 교체하면 워커와 인덱서의 체크섬도 함께 갱신합니다.
- 실제 등록글까지 검색하는 버튼을 누른 경우에만 별도 FastAPI 사진 검색으로 원본을 전송합니다. 기존 권한 검사와 소유 확인 API의 응답은 그대로 유지합니다.

### 실제 등록글

- 홈의 ‘전체’에는 공개 분실글과 공개 습득글이 표시됩니다. ‘습득했어요’의 공개 목록 `GET /api/found-items`는 게시글 ID, 유형, 물건 이름·종류, 동네, 습득일, 상태와 `chat_available`을 반환합니다. `GET /api/my/found-items`는 로그인한 작성자에게 같은 형식으로 본인 글을 반환합니다. 사진과 식별 특징은 소유 확인 절차와 권한을 적용해 관리합니다.
- 공개 습득글 API는 `limit`(1~101)과 `offset`으로 페이지를 나눕니다. 한 그룹에 속한 여러 물건 종류는 `categories` 값을 반복해서 요청할 수 있습니다. 페이지가 지정되지 않으면 전체 검색 결과를 배열로 반환합니다.
- 홈, 분실물 목록, 습득물 목록과 사진 검색 결과의 게시글은 `/lost/{itemId}` 또는 `/found/{itemId}` 상세페이지로 연결됩니다. `GET /api/found-items/{item_id}`는 공개 요약과 동일한 형식으로 응답합니다. 비공개 습득글의 요약은 로그인한 작성자에게만 표시됩니다.
- 썸네일을 제공하는 공공데이터와 시연 모드의 지정된 습득물 예시에는 `has_thumbnail: true`가 포함됩니다. 공공데이터 게시판의 `GET /api/found-items/{item_id}/thumbnail`은 마스킹되지 않은 것으로 확인한 사진을 긴 변 360px 이하로 축소한 JPEG를 제공합니다. 시연 모드 예시의 썸네일에는 흐림 처리를 적용합니다. 일반 사용자 게시물의 이 경로는 404를 반환합니다.
- `POST /api/found-items`와 습득글의 수정 요청에서 `consent_to_publish`가 참이면 요약을 공개합니다. 기존 습득글은 비공개 상태로 유지되며 작성자가 ‘내 글’에서 공개 여부를 변경할 수 있습니다. 시연 모드에서는 접이식 우산의 공개 요약을 기본으로 제공합니다.
- 두 검색 API는 제목, 물건 종류, 지역과 동네 이름을 조회합니다. 검색어와 게시글에 팀원의 색상 동의어 사전을 적용합니다. 예를 들어 ‘검은·BLACK·흑색’, ‘흰색·아이보리·WHITE’, ‘초록·민트·녹색’을 같은 색으로 검색합니다. ‘남’과 ‘금’ 같은 한 글자 별칭은 독립된 단어이거나 ‘색’ 등의 표시가 붙을 때 인식합니다. ‘휴대폰·스마트폰·휴대전화’와 ‘무선 이어폰·블루투스 이어폰’ 같은 기존 물건 검색 규칙도 이용합니다. [팀 저장소의 normalize.py](https://github.com/kgu0209-jnu/find-you/blob/dc6323cb5a6702a84d0e7b9c481bd87c1a02e549/findyou/data/normalize.py#L58-L82)
- 등록한 제목은 그대로 저장하며, 검색할 때 ‘물병·텀블러·보온병·물통’과 ‘목도리·머플러’ 등의 관련 표기를 맞춥니다. [팀 저장소의 물품 동의어 사전](https://github.com/kgu0209-jnu/find-you/blob/dc6323cb5a6702a84d0e7b9c481bd87c1a02e549/findyou/matching/synonyms.py)
- `POST /api/catalog/image-search`는 8MB 이하의 JPEG·PNG·WebP 사진 본문과 `view`(`all`, `lost`, `found`), 검색어, 동네와 물건 종류 필터를 받습니다. `categories`를 반복해서 물건 종류를 묶어 검색할 수 있습니다. OpenCLIP 모델을 설정하면 이미지 벡터를 쓰고, 기본 환경에서는 색 분포와 화면 구성을 비교합니다. 업로드한 검색 사진은 저장하지 않습니다.
- 공개 분실글, 로그인한 작성자 본인의 습득글, 게시가 허용된 공공데이터의 공개 썸네일을 검색합니다. 홈과 습득물 목록에서는 로그인 없이 공개 썸네일을 검색할 수 있습니다. 썸네일이 후보에 포함되면 전체 결과를 유사도순으로 최대 48건 반환합니다. `GET /api/auth/session`의 `public_found_image_search_available`로 공개 썸네일 검색 지원 여부를 확인합니다. 습득물 원본 사진과 식별 특징은 서버 내부에서 관리합니다.
- `python -m backend.index_public_photos --db <SQLite 파일> --model <OpenCLIP 모델 폴더>`로 공개 썸네일의 특징을 미리 계산합니다. 검색 서버와 같은 모델의 특징을 재사용하며, 사진이 바뀌면 해당 항목의 저장된 특징을 지웁니다.

- `/lost`는 `GET /api/lost-items?include_examples=false`로 예시를 제외한 공개 분실글을 불러옵니다. 첨부 유형은 `image_kind`에 담기며, 직접 올린 사진은 `uploaded`, 브라우저에서 만든 참고 이미지는 `illustration`, 첨부가 없으면 `null`입니다. 참고 이미지는 양식의 이름, 종류, 선택한 색상으로 만든 일러스트입니다.
- 기존 JSON 등록 요청 `POST /api/lost-items`는 그대로 사용할 수 있습니다. 이미지와 함께 등록할 때는 `POST /api/lost-items/with-image`의 본문에 8MB 이하의 JPEG·PNG·WebP를 보냅니다. `X-Lost-Item`은 기존 등록 JSON을 UTF-8로 퍼센트 인코딩한 값이고, `X-Image-Kind`는 첨부 유형입니다. 서버는 포맷을 확인하고 EXIF 등 메타데이터를 제거한 JPEG를 게시글과 한 트랜잭션에서 저장합니다.
- `GET /api/lost-items/{item_id}/image`는 해당 분실글이 공개 상태일 때 이미지를 반환합니다. `GET /api/my/items/{item_id}/lost-image`와 같은 경로의 `DELETE`는 작성자만 사용할 수 있습니다. 이미지 응답은 캐시하지 않습니다. 습득물 사진과 분실글 이미지는 별도 테이블에서 관리합니다.
- 분실글의 설명 `description`은 선택이며 최대 1,000자입니다. JSON 등록·수정은 `description` 필드를 사용하고, 사진이 포함된 요청은 UTF-8 본문을 Base64로 변환해 `X-Lost-Description`에 실을 수 있습니다. 공개 상세 `GET /api/lost-items/{item_id}`에 설명과 `chat_available`이 포함됩니다. 기존 글의 설명은 빈 문자열로 초기화됩니다. 습득글의 비공개 식별 특징에는 이 변경을 적용하지 않습니다.

### 게시글 1:1 채팅

- 사진 게시글은 회원 게시글과 같은 상세 주소와 채팅 API를 사용합니다. 서버는 등록된 사진 글 ID와 종류, 활성 여부를 확인합니다. `gallery_id`와 방문자별로 대화를 분리합니다. 문의자의 채팅 목록과 대화방에는 게시글 제목을 표시하고, 수신 계정에서는 문의자의 이름도 확인할 수 있습니다. 담당자가 로그인하기 전에는 로그인할 수 없는 임시 수신함으로 문의를 받습니다. 서버가 Google ID 토큰의 서명과 대상, 확인된 Gmail 주소를 검사한 뒤 지정된 계정의 최초 로그인 시 Google 계정 고유 식별자와 연결된 사용자에게 이관합니다.
- `GET /api/auth/session`의 `gallery_chat_available`은 사진 게시글 채팅 사용 가능 여부이며 해당 담당자에게만 `user.is_gallery_contact`가 참입니다. 소유 확인, 회원 글 관리, 비공개 사진 권한에는 영향을 주지 않습니다.
- 공공데이터 사진 글의 문의자에게는 채팅 목록과 대화 내역에서 `peer_name`을 `null`로 반환합니다. 이때 화면에는 물건 제목만 표시합니다. 수신자와 일반 회원 글의 대화에는 상대방의 표시 이름을 반환합니다.

- 로그인한 사용자가 `GET /api/lost-items/{item_id}/chat` 또는 `GET /api/found-items/{item_id}/chat`을 호출하면 이전 메시지가 있는 채팅의 `chat_id`를 조회합니다. 처음 문의하는 글에서는 `chat_id`가 `null`이며 상세 화면에서 메시지를 작성할 수 있습니다.
- 같은 경로의 `POST`는 비어 있지 않은 `body`와 UUID `client_id`를 받습니다. 메시지를 저장하면서 글과 문의자당 채팅방 하나를 만듭니다. 기존 방이 있으면 재사용하며 같은 `client_id`의 재전송을 중복 저장하지 않습니다. 공개 게시글에서 분실·습득 상태와 관계없이 대화를 시작할 수 있습니다.
- 승인된 썸네일과 함께 게시된 가져온 습득글은 글마다 고유한 가상 작성자를 사용합니다. 문의자가 처음 메시지를 보낼 때 가상 작성자를 저장합니다. Google 로그인 사용자는 메시지를 보낼 수 있으며, 가상 작성자는 로그인하거나 답장할 수 없습니다. 공개 승인이 취소되면 이전 메시지를 읽을 수 있고 새 메시지 전송은 중단됩니다.
- 분실글과 습득글 상세에서 문의자는 1:1 채팅을 시작하고 작성자는 채팅 목록으로 이동해 답장합니다. 상세 API의 `is_author`는 로그인한 조회자가 작성자일 때만 `true`로 제공됩니다.
- `GET /api/chats`는 참여자에게 메시지가 하나 이상 있는 대화만 보여줍니다. `GET /api/chats/{chat_id}`는 참여자에게 대화 기록을 제공합니다. 메시지는 `after` 또는 `before`에 메시지 번호를 보내 이어서 조회할 수 있습니다. `POST /api/chats/{chat_id}/messages`는 최대 1,000자의 `body`와 재시도 중복을 막는 UUID `client_id`를 받습니다.
- 채팅은 SQLite에 저장됩니다. `public_item_id`와 `public_item_kind`는 현재 공개된 글로 돌아가는 링크에 사용합니다. 게시글 공개를 철회하면 링크가 사라지며, 글을 삭제하면 참여자는 이전 채팅을 계속 읽을 수 있습니다.

## 서비스에 가져올 데이터 형식

내부 보관 상태와 정확한 동네를 확인한 데이터를 다음 형식으로 준비합니다. `temp` 아래 별도 DB를 쓰면 기존 서비스 DB와 분리할 수 있습니다.

```powershell
& .\.venv\Scripts\python.exe -m backend.team_data import --db temp/match-qa.sqlite3 --dataset qa --source temp/service-data
& .\.venv\Scripts\python.exe -m backend.team_data evaluate --db temp/match-qa.sqlite3 --dataset qa --source temp/service-data
```

### items.json

UTF-8 JSON 배열입니다. 원본 레코드마다 한 객체를 전달합니다. `record_id`는 데이터셋 안에서 고유하고 재전달할 때 유지합니다. `image_paths`는 상대 경로 배열이며 사진이 없으면 빈 배열입니다. `event_date`는 한국 기준 `YYYY-MM-DD`입니다.

```json
[
  {
    "record_id": "source-found-001",
    "kind": "found",
    "location_code": "MAPO-SEONGSAN",
    "category": "accessory",
    "title": "접이식 우산",
    "event_date": "2026-11-21",
    "features": "손잡이에 별 스티커",
    "image_paths": ["images/source-found-001/01.jpg"]
  }
]
```

`kind`는 `lost` 또는 `found`입니다. `category`는 `electronics`, `wallet`, `card`, `accessory`, `clothing`, `bag`, `other` 중 하나입니다. 서비스 가져오기 시 원본 분실글의 공개 동의는 별도로 확인합니다. 가져온 습득글은 비공개로 저장합니다.

### images/

`items.json`과 같은 루트에 둡니다. 레코드별 하위 폴더를 권장하며, `image_paths`의 순서를 사진 순서로 사용합니다. JPEG·PNG·WebP를 전달하고 실제 파일 형식과 확장자를 일치시킵니다. 서비스는 루트 내부의 참조만 허용하고 습득물 사진은 접근 제한 저장소에서 관리합니다.

### eval_cases.json

UTF-8 JSON 배열입니다. 테스트 질의는 원본 공간의 `location_code`를, 정답은 원본 습득물 `record_id`를 사용합니다. 빈 정답 배열은 후보가 없는 사례입니다. 학습·튜닝에 사용한 데이터와 평가 케이스를 구분합니다.

```json
[
  {
    "case_id": "umbrella-seongsan-hit",
    "query": { "location_code": "MAPO-SEONGSAN", "category": "accessory", "features": "손잡이에 별 스티커" },
    "expected_found_record_ids": ["source-found-001"]
  },
  {
    "case_id": "umbrella-yeonnam-miss",
    "query": { "location_code": "MAPO-YEONNAM", "category": "accessory", "features": "손잡이에 별 스티커" },
    "expected_found_record_ids": []
  }
]
```

## 동네와 물건 ID 연결

- 서비스 동네의 기준 키는 `location_id`입니다. 모든 동네는 상위 지역명 `region`과 동 이름 `dong`을 가집니다. 같은 동 이름이라도 상위 지역이 다르면 별도의 ID를 부여합니다.
- 전국 법정 읍·면·동은 행정표준코드의 10자리 문자열을 키로 사용합니다. 기존 서울 데모 동네 5곳은 저장된 게시글과의 호환성을 위해 기존 키를 유지합니다. `POST /api/locations/nearby`는 브라우저가 허용한 위도·경도로 일치하는 동네를 찾고 `location_id`, `region`, `dong`을 반환합니다. GPS 좌표는 매칭 모듈에 전달하거나 저장하지 않습니다.
- 가져오기는 법정동 코드와 기존 가상 예시 코드 `MAPO-SEONGSAN`, `MAPO-YEONNAM`, `MAPO-SANGAM`을 인식합니다. 팀에서 별도 코드를 쓰면 `--location-map`으로 코드와 서비스 `location_id`를 연결하는 JSON 객체를 지정합니다. 알 수 없는 코드가 있으면 가져오기 전체가 취소됩니다.
- 최초 가져오기에서 서비스가 `item_id`를 발급하고 `(dataset_id, record_id) → item_id`를 내부 매핑에 저장합니다. 같은 데이터셋·원본 ID를 다시 받으면 기존 행을 갱신합니다. 평가 때도 이 매핑으로 정답 ID를 변환합니다. 검색 인덱스와 내부 호출에는 서비스 `item_id`를 사용합니다.

## 내부 검색 호출

`POST /api/candidates/check`와 `POST /api/claims`는 `category`, `features`와 함께 읍·면·동 키 `location_id` 또는 지역명 `region` 중 하나를 받습니다. 지역명은 `/api/locations`의 `region` 값이나 공백 단위로 일치하는 상위 행정구역입니다. 예를 들어 `서울 마포구`는 마포구의 모든 동을, `경기도 수원시`는 수원시 산하 구와 동을 포함합니다. 소유 확인 요청에는 선택한 범위를 저장하며, 지역 단위 요청 조회의 `dong`은 `null`입니다. 게시글에는 정확한 동네 키를 저장합니다.

검색 범위는 선택한 지역과 물건 종류의 보관 중 습득물입니다. 소유 확인 승인으로 반환을 기다리는 물건은 제외합니다. 내부 상위 후보는 최대 5건입니다. 아래 형식은 별도 매칭 서버를 연결할 때 사용할 내부 호출 예시입니다.

```json
{
  "location_id": "mapo-seongsan",
  "category": "accessory",
  "features": "손잡이에 별 스티커",
  "eligible_found_item_ids": ["demo-found-01"],
  "top_k": 5
}
```

팀 모듈은 범위 안의 서비스 습득물 ID와 점수를 높은 점수순으로 반환합니다. 점수는 유한한 0~1 값이며, 동률은 `item_id` 오름차순으로 정렬하는 초안입니다.

```json
{
  "candidates": [{ "found_item_id": "demo-found-01", "score": 0.92 }]
}
```

서비스는 현재 보관 상태를 확인하고 임계값을 적용합니다. 웹의 후보 조회는 `{ "has_candidate": true }` 또는 `{ "has_candidate": false }`만 반환합니다. 후보 ID, 점수, 사진, 식별 특징은 내부 데이터입니다. 로그인한 사용자가 제출한 소유 확인 설명과 실제 후보는 담당자가 검토합니다. 매칭 진입점은 `backend/matching.py`의 `has_candidate`입니다.

## 인덱스 갱신 시점

현재 사이트는 조회 시 SQLite에서 대상과 상태를 읽습니다. 별도 인덱스를 연결할 때는 습득물 신규 등록, 위치·종류·특징·사진 변경, 반환·삭제가 커밋된 뒤 해당 `item_id`를 갱신합니다. 보관 중인 행은 추가·수정하고 반환·삭제된 행은 제거합니다. 최신 데이터 버전을 확인하고 대량 가져오기나 모델 변경 뒤에는 전체 인덱스를 다시 구성합니다.
