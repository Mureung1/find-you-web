# Find you

동네를 기준으로 분실물과 습득물을 연결하는 웹서비스입니다. 공개 분실·습득글 검색, Google 로그인, 분실·습득 등록, 내 글 관리, 비공개 습득물 사진, 소유 확인 요청과 반환을 지원합니다.

홈에서 ‘전체’, ‘습득했어요’, ‘분실했어요’ 게시판을 열 수 있습니다. 작성자가 공개한 글은 로그인 없이 볼 수 있습니다. 습득글은 공개할 때 물건 이름·종류·동네·날짜·상태를 게시하며 사진과 식별 특징은 비공개로 관리합니다. 분실글을 등록할 때 사진을 첨부하거나, 물건 이름·종류·색상으로 참고 이미지를 만들 수 있습니다.

분실글 작성자는 물건 설명과 특징을 추가할 수 있습니다. 공개 글을 열면 로그인한 사용자가 분실글이나 습득글의 작성자에게 1:1 채팅을 보낼 수 있습니다. 참여자는 ‘채팅’ 메뉴에서 이전 대화를 다시 볼 수 있습니다.

## Windows PowerShell에서 실행

Node.js 24와 Windows용 CPython 3.12가 필요합니다. `py -3.12`가 없으면 설치한 Python 3.12 실행 파일 경로로 바꿔 주세요. PATH의 `python`을 쓸 때는 Windows용 CPython 3.12인지 확인하세요.

```powershell
node --version
py -3.12 --version
npm.cmd ci
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
```

터미널 두 개에서 다음 명령을 각각 실행합니다.

```powershell
# 터미널 1 · FastAPI
& .\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

```powershell
# 터미널 2 · Next.js
npm.cmd run dev -- --hostname 127.0.0.1
```

- 웹은 [http://127.0.0.1:3000](http://127.0.0.1:3000)에서 열립니다.
- API 상태는 [헬스 체크](http://127.0.0.1:8000/api/health), API 명세는 [FastAPI 문서](http://127.0.0.1:8000/docs)에서 확인할 수 있습니다.
- Next.js의 `/api/*` 요청은 기본적으로 `http://127.0.0.1:8000`에 전달됩니다. 포트를 바꾸면 Next.js를 실행하기 전에 `FIND_YOU_API_ORIGIN`을 지정하세요.
- SQLite는 기본적으로 `backend/data/find-you.sqlite3`에 저장됩니다. 독립 검증용 DB를 사용하려면 API 시작 전에 `$env:FIND_YOU_DB_PATH = 'temp/demo.sqlite3'`처럼 지정하세요.
- 프론트엔드 린트, 타입 검사, 빌드를 한 번에 실행하려면 `npm.cmd run check`를 사용합니다.
- API 통합 테스트는 `& .\.venv\Scripts\python.exe -m unittest discover -s tests`로 실행합니다. 테스트는 별도 SQLite 파일에 임시 세션을 만들고 FastAPI 서버에 HTTP 요청을 보냅니다.

## Google 로그인 설정

Google Auth Platform에서 웹 애플리케이션용 OAuth Client ID를 만듭니다. 승인된 JavaScript 원본에 `http://localhost`와 `http://localhost:3000`을, 승인된 리디렉션 URI에 `http://localhost:3000/api/auth/google`을 추가합니다.

FastAPI를 시작하는 PowerShell에서 Client ID를 지정합니다. 기존 환경이라면 `pip install -r backend/requirements.txt`를 먼저 다시 실행합니다.

```powershell
$env:FIND_YOU_GOOGLE_CLIENT_ID = '발급받은 웹용 Client ID'
& .\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

[로컬 로그인 페이지](http://localhost:3000/login)에서 확인합니다. 배포할 때는 `FIND_YOU_AUTH_ORIGIN`에 Google Cloud에 등록한 HTTPS 사이트 원본을 지정하고 해당 사이트의 `/api/auth/google` 리디렉션 URI를 등록합니다. Client ID를 설정하면 분실물과 습득물 등록에는 로그인이 필요하며, 서버는 작성자 ID를 내부에 저장합니다. Client ID를 생략하면 기존 가상 데이터 데모 방식으로 실행됩니다.

## 등록 사진으로 설명 만들기

상단 검색창의 카메라 버튼에서 사진을 선택하면 브라우저가 모델과 실행 파일 약 101MB를 처음 한 번 내려받아 캐시합니다. 경찰청 사진을 바탕으로 구성한 글 32건을 이 모델로 비교합니다. [사진 검색 계약](docs/matching-contract.md#브라우저-사진-검색)

모델은 같은 저장소의 `photo-model-int8` 브랜치에 별도로 보관합니다. 로컬에서 재생성하려면 Python 환경에 numpy, onnx, safetensors를 설치하고 `python scripts/export-photo-model.py temp/team-photo-model/open_clip_model.safetensors temp/vision-assets`를 실행합니다. 이 스크립트는 이미지 인코더의 가중치를 INT8로 변환해 11개 파일로 나눕니다.

분실물·습득물 등록에서 사진 한 장을 고르면 물건 종류와 이름이 자동 입력되고 눈에 보이는 특징의 한국어 설명이 표시됩니다. 분실물은 사진의 EXIF에 원본 촬영일이 있으면 분실일에 넣습니다. 실제 분실일이 다르거나 촬영일이 없으면 직접 입력합니다. 습득물은 설명을 비공개 식별 특징에도 추가할 수 있습니다. 분석용 사진은 서버 메모리에서 처리합니다.

[팀원과 동일한 OpenCLIP 모델의 고정 버전](https://huggingface.co/laion/CLIP-ViT-B-32-laion2B-s34B-b79K/tree/1a25a446712ba5ee05982a381eed697ef9b435cf)에서 `open_clip_config.json`과 `open_clip_model.safetensors`를 `temp/team-photo-model`에 내려받습니다. CPU 환경에서는 아래와 같이 의존성을 설치하고 FastAPI를 시작합니다.

```powershell
& .\.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cpu torch torchvision
& .\.venv\Scripts\python.exe -m pip install 'open-clip-torch==3.3.0'
$env:FIND_YOU_PHOTO_MODEL_PATH = (Resolve-Path 'temp/team-photo-model').Path
& .\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

공개 습득물 썸네일을 대량으로 등록한 뒤에는 API와 같은 SQLite 파일과 모델로 사진 검색 인덱스를 만들어 두세요. 이미지 검색에서 색과 구도에 더해 OpenCLIP 이미지 벡터를 사용합니다.

```powershell
& .\.venv\Scripts\python.exe -m backend.index_public_photos --db backend/data/find-you.sqlite3 --model temp/team-photo-model
```

## 가상 데이터로 확인

동네 입력란에서는 `마포구 성산동`, `제주시 애월읍`처럼 시·군·구와 읍·면·동을 함께 검색하고 결과를 선택합니다. 모바일 분실물 등록에서 위치 권한을 허용하면, 포함된 경계에서 동네를 찾아 자동 선택합니다. **현재 위치로 동네 설정** 버튼으로 다시 시도할 수 있습니다. 휴대폰 Wi-Fi의 HTTP 데모에서는 직접 검색할 수 있으며, 모바일 GPS를 사용하려면 HTTPS 사이트가 필요합니다.

1. 홈에서 공개 분실글 전체를 확인합니다. 동네 필터에서 `서울 마포구 전체` 또는 `성산동`, `연남동` 같은 동네를 선택합니다. `이어폰`을 검색하고 물건 종류를 추가하면 검색어와 필터가 함께 적용됩니다. `망원동`에서는 결과가 비어 있으며 `검색·필터 초기화`로 전체 목록을 다시 열 수 있습니다.
2. 분실물을 각각 공개 동의와 비동의로 등록합니다. 공개에 동의한 글은 홈에서 검색할 수 있습니다.
3. 습득물 등록에서 물건 이름과 식별 특징을 입력합니다. 로그인한 작성자는 [내 글](http://localhost:3000/my-items)에서 작성한 글을 수정·삭제하고 습득물 사진을 추가할 수 있습니다. JPEG·PNG·WebP를 게시글당 4장, 장당 8MB까지 받습니다. 사진은 메타데이터를 제거한 JPEG로 SQLite에 저장하며 작성자와 담당자만 열람할 수 있습니다.
4. `특징으로 찾기`에서 `서울 마포구 성산동`, `생활용품`, `손잡이에 별 스티커`를 입력하면 **후보 있음**이 표시됩니다. 처음 생성한 DB에서 동네만 `연남동`으로 바꾸면 **후보 없음**이 표시됩니다. 후보 검색은 동네·종류가 같은 보관 중 습득물의 입력 특징을 비교합니다.
5. 후보가 나오면 로그인한 사용자가 소유 확인 설명을 제출할 수 있습니다. 담당자는 [소유 확인 검토](http://localhost:3000/claims/review)에서 비공개 사진과 요청을 확인하고 습득물을 지정해 승인하거나 요청을 종료합니다. 요청자는 내 글의 **내 소유 확인 요청**에서 상태와 수령 안내를 볼 수 있습니다. 실제 인도가 끝나면 담당자가 **반환 완료 처리**를 누릅니다.

이전 가상 장소로 등록한 글은 API를 재시작하면 해당 동네로 옮겨집니다. 기존 글과 비공개 사진은 SQLite에 보존됩니다.

전국 검색에는 [행정안전부 행정표준코드관리시스템](https://www.code.go.kr/stdcode/regCodeL.do)에서 2026-11-26 내려받은 현행 법정 읍·면·동 5,067곳을 사용합니다. GPS 경계는 [국토교통부·브이월드 전국 법정구역](https://www.data.go.kr/data/15029173/standard.do)의 2023-07-29 배포본을 가공한 [kr-admin-geojson](https://github.com/KnellBalm/kr-admin-geojson)을 현행 코드와 대조해 5,063곳에 연결했습니다. 화성시 새솔동·여울동과 병점구·동탄구 능동은 최신 경계 확인이 필요해 검색으로 선택할 수 있습니다. GPS 좌표는 동네 확인에만 사용하고 저장하지 않습니다. 데이터 갱신 시 코드 ZIP과 읍면동 GeoJSON을 `scripts/import-neighborhoods.py`에 전달해 두 서버 데이터를 다시 생성합니다.

`src/`에는 Next.js App Router·TypeScript·Tailwind 화면이, `backend/`에는 FastAPI·SQLite와 텍스트 기반 매칭이 있습니다. 팀 데이터 형식과 평가 방법은 [매칭 모듈 계약](docs/matching-contract.md)에 정리했습니다.

## 담당자 권한

사진 게시판 32건의 1:1 문의는 지정된 Google 계정으로 로그인한 뒤 **채팅** 메뉴에서 받습니다. 로그인 전에 도착한 문의도 같은 DB에 보관돼 있으면 함께 표시됩니다. 이 계정에는 소유 확인 검토 권한이 자동으로 부여되지 않습니다. 일반 회원 글은 작성자가 직접 답장합니다. 서버를 재시작한 뒤에도 메시지를 유지하려면 SQLite 파일이 영구 저장소에 있어야 합니다.

담당자가 Google 계정으로 로그인한 뒤 같은 주소의 `/api/auth/session`을 열어 자신의 `user.user_id` 값을 확인합니다. FastAPI 환경 변수 `FIND_YOU_ADMIN_USER_IDS`에 해당 값을 넣고 API를 재시작합니다. 여러 담당자는 쉼표로 구분합니다. 배포 환경에서는 해당 환경에서 발급된 ID를 등록합니다.

## HTTPS 테스트 배포

Docker Engine과 Compose가 실행되는 서버, 그 서버를 가리키는 도메인과 외부에서 접근 가능한 80·443 포트가 필요합니다. DNS를 서버에 연결하고 Google Cloud에 실제 테스트 주소를 JavaScript 원본으로 추가합니다. 그 주소의 `/api/auth/google`을 리디렉션 URI에도 등록합니다.

```powershell
$env:FIND_YOU_STAGING_DOMAIN = 'find-you.example.com'
$env:FIND_YOU_GOOGLE_CLIENT_ID = '발급받은 웹용 Client ID'
docker compose -f compose.staging.yml config --quiet
docker compose -f compose.staging.yml up -d --build
```

Caddy가 TLS 인증서를 발급받고 HTTP를 HTTPS로 전환합니다. 외부 요청은 Caddy와 Next.js를 거치며 FastAPI는 Compose 내부에 연결됩니다. SQLite와 인증서는 Docker 볼륨에 보존됩니다. 운영 테스트는 새 볼륨에서 시작하며 데모 데이터가 비활성화됩니다. 담당자 권한을 추가할 때는 `FIND_YOU_ADMIN_USER_IDS`를 설정하고 `docker compose -f compose.staging.yml up -d api`를 실행합니다. 배포 후 실제 휴대폰으로 Google 로그인과 GPS를 확인합니다. GitHub CI 설정은 `main`의 푸시와 PR에서 프론트엔드 검사와 API 통합 테스트를 실행합니다.

## 템플릿 출처

[JCodesMore/ai-website-cloner-template](https://github.com/JCodesMore/ai-website-cloner-template)에서 시작했습니다. 기준 커밋은 [`5426e0e2ec35dbc173a7a18f47a3dfe2a765313e`](https://github.com/JCodesMore/ai-website-cloner-template/commit/5426e0e2ec35dbc173a7a18f47a3dfe2a765313e)입니다. 원본 MIT 라이선스는 [LICENSE](LICENSE)에 포함되어 있습니다.
