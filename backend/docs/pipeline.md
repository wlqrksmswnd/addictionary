# 처리 흐름 (발표용)

녹음 한 개와 목표 문장이 `POST /evaluate` 로 들어와 음소별 점수·오류·교정 팁·억양 결과가 나가기까지의 단계.
코드는 `app/services/pipeline.py` 의 `run_evaluation` 한 곳에서 순서대로 호출한다.

## 1. 구조도

```mermaid
flowchart TD
    A["앱: 녹음 파일 + 목표 문장<br/>POST /evaluate"] --> B["① 업로드 저장"]
    B --> C["② 음성 전처리<br/>FFmpeg 16kHz 모노 · VAD 무음 제거 · 길이 검사"]
    C -- "형식 오류·무음·너무 짧음/김" --> R["재녹음 요청<br/>status = retry"]
    C --> D["③ G2P<br/>문장 → 단어별 ARPAbet 음소열"]
    C --> E["④ 로그 멜 스펙트로그램<br/>T × 80"]
    D --> G
    E --> F["⑤ 음소 인식 모델<br/>mock / custom / public"]
    F --> G["⑥ CTC 강제 정렬<br/>음소별 시간 구간"]
    G -- "문장 길이와 안 맞음·다른 문장" --> R
    G --> H["⑦ GOP<br/>음소별 발음 점수"]
    H --> I["⑧ 오류 유형 판별<br/>치환·탈락·삽입 + 교정 문구"]
    C --> J["⑨ 억양 비교<br/>pitch 곡선 · DTW"]
    I --> K["⑩ 점수 보정<br/>문장·단어 점수"]
    J --> K
    K --> L["⑪ 응답 조립<br/>docs/api_schema.md 형식"]
    L --> M[("⑫ DB 저장<br/>로그인한 경우만")]
    L --> N["앱: 점수·오류·팁·억양 그래프"]
    R --> N
```

## 2. 단계별 입력과 출력

| # | 단계 | 입력 | 출력 | 모듈 | 처리 시간* |
|---|---|---|---|---|---|
| ① | 업로드 저장 | multipart: 녹음 파일, 목표 문장, (기준 음성) | 요청별 임시 폴더의 파일 | `services/storage.py` | ~2ms |
| ② | 음성 전처리 | 녹음 파일 (wav·m4a·webm·mp3) | float32 파형 16kHz 모노 (앞뒤 무음 제거), 잘라낸 시작 시각 / 또는 재녹음 사유 | `services/audio.py` | ~100ms |
| ③ | G2P | 목표 문장 (영어) | 단어 목록, 전체 ARPAbet 음소열(39개, 강세 없음), 음소→단어 인덱스 | `services/g2p.py` | ~0ms (서버 시작 warm-up 에서 미리 로드, 약 7초) |
| ④ | 특징 추출 | 파형 | 로그 멜 스펙트로그램 `[T, 80]` (10ms 간격, 발화 단위 정규화) | `services/features.py` | ~2ms |
| ⑤ | 음소 인식 모델 | 로그 멜 `[T, 80]` (public·파형 입력 custom 은 16kHz 파형) | 프레임별 음소 로그확률 `[T/2, 40]` (20ms 간격, 0 = blank) | `models/` | mock ~0ms · public ~200ms |
| ⑥ | 강제 정렬 | 로그확률 + 정답 음소열 | 음소별 프레임 구간, 정렬 신뢰도 / 또는 재녹음 사유 | `services/alignment.py`, `validity.py` | ~2ms |
| ⑦ | GOP | 로그확률 + 정렬 구간 | 음소별 GOP(≤0) → 0~100 점수 | `services/gop.py` | ~1ms |
| ⑧ | 오류 판별 | 로그확률 + 정렬 + 혼동 후보 표 | 음소별 `error_type`(치환·탈락·삽입), 들린 음소, 교정 문구 | `services/errors.py` + `data/*.json` | ~2ms |
| ⑨ | 억양 비교 | 사용자 파형 + 기준 음성(원어민 녹음 또는 TTS) | 억양 점수, DTW 거리, 길이를 맞춘 두 곡선(≤100점) / 실패 시 null | `services/pitch.py`, `intonation.py` | ~300ms (첫 계산 2초) |
| ⑩ | 점수 보정 | 음소 점수, 삽입 수, 억양 점수 | 문장 점수, `score_source` | `models/calibrator_formula.py` | ~0ms |
| ⑪ | 응답 조립 | 위 결과 전부 | `status`·`sentence`·`words[].phonemes[]`·`intonation`·`meta` | `services/scoring.py`, `pipeline.py` | ~1ms |
| ⑫ | DB 저장 | 응답 + 로그인 사용자 | `evaluations` 행 (점수, 음소별 결과 JSON) | `services/pipeline.py` | ~4ms |

\* 서버 로그의 단계별 시간(`evaluate ok | total=… preprocess=… model=…`)에서 잰 대략값 (CPU, 2초 내외 녹음). 전체는 보통 0.1~0.5초.

## 3. 단계별 설명 (발표 메모)

**② 음성 전처리** — 앱마다 녹음 형식이 달라 FFmpeg 로 16kHz 모노 WAV 하나로 통일한다. WebRTC VAD 로 앞뒤 무음을 잘라
실제 발화만 남기고, 형식이 이상하거나(`unsupported_format`) 소리가 없거나(`no_speech`) 너무 짧거나 길면 바로 재녹음을 요청한다.

**③ G2P (Grapheme-to-Phoneme)** — 목표 문장을 CMU 발음 사전으로 음소열로 바꾼다. 사전에 없는 단어는 g2p_en 신경망이 예측한다.
예: `think` → `TH IH NG K`. 이 음소열이 '정답'이다.

**④⑤ 특징 추출과 음소 인식** — 음성을 10ms 단위 80차원 로그 멜로 바꾸고, 모델이 20ms 마다 "지금 어떤 음소일 확률"을 40개(blank + 39)로 낸다.
모델은 교체 가능한 부품이다: 지금은 mock(정답을 그대로 들은 것처럼 내는 가짜), 학습 팀 모델이 오면 `MODEL_BACKEND=custom` 으로 교체.

**⑥ CTC 강제 정렬** — "학습자가 정답 문장을 읽었다"고 가정하고, 각 음소가 녹음의 어느 구간인지 동적 계획법(Viterbi)으로 찾는다. 학습이 필요 없다.
정렬이 잘 안 맞으면(신뢰도 낮음) 다른 문장을 읽은 것으로 보고, 말 길이가 문장에 비해 너무 짧거나 길면 재녹음을 요청한다.

**⑦ GOP (Goodness of Pronunciation)** — 각 음소 구간에서 "정답 음소의 확률"이 "가장 확률 높은 음소"에 비해 얼마나 낮은지를 본다.
정답이 가장 유력하면 0(100점), 다른 음소가 우세할수록 음수(점수 하락). 학습이 필요 없다.

**⑧ 오류 유형 판별** — 점수만으로는 "무엇이 틀렸는지" 모르므로 한국인이 자주 헷갈리는 음소쌍(TH↔S, R↔L, F↔P, V↔B …)을 비교한다.
- 치환: 정답보다 혼동 후보가 확실히 높음 → "TH 를 S 로 발음" + 교정 문구
- 탈락: 구간이 아주 짧고 소리가 없음 (특히 단어 끝 자음)
- 삽입: 음소 사이에 없던 모음이 들림 (예: 단어 끝 '으')
- 후보 목록 밖의 소리는 유형을 단정하지 않는다(오판 방지). 교정 문구는 `data/corrections.json` 만 고치면 바뀐다.

**⑨ 억양 비교** — pyin 으로 목소리 높낮이(F0)를 10ms 마다 뽑아 반음 단위로 바꾸고, 사람마다 다른 목소리 높이를 빼서 '모양'만 비교한다.
말 속도 차이는 DTW(FastDTW)로 맞춘다. 기준은 원어민 녹음(있으면) 또는 같은 문장의 TTS 음성. 억양이 실패해도 발음 결과는 그대로 나간다.

**⑩ 점수 보정** — 문장 점수 = 0.7 × 음소 점수 평균 + 0.3 × 최솟값 − 삽입 감점 (+ 원어민 기준이면 억양 20%).
보정 모델이 학습되면 같은 인터페이스로 교체한다(`score_source`: `formula` → `calibration_model`).

## 4. 재녹음(retry)으로 끝나는 지점

| 지점 | 사유 코드 | 조건 |
|---|---|---|
| ② 전처리 | `unsupported_format` | 지원하지 않는 형식이거나 손상된 파일 |
| ② 전처리 | `no_speech` | 음성이 감지되지 않음 |
| ② 전처리 | `too_short` / `too_long` | 발화 0.3초 미만 / 녹음 30초 초과 |
| ⑥ 정렬 전 | `too_short` / `too_slow` | 문장 길이에 비해 발화가 너무 짧음(덜 읽음) / 너무 김 |
| ⑥ 정렬 후 | `text_mismatch` | 정렬 신뢰도가 낮음 (다른 문장을 읽음) |

재녹음이면 ⑦~⑪(점수·억양·TTS)을 건너뛰고 `status: "retry"` 만 돌려준다.

## 5. 주변 기능

```mermaid
flowchart LR
    APP["앱"] -- "구글 로그인 토큰" --> LOGIN["POST /auth/login<br/>구글 토큰 검증 → 자체 JWT"]
    APP -- "Bearer JWT" --> EVAL["POST /evaluate<br/>로그인 시 기록 저장"]
    APP -- "Bearer JWT" --> ME["/me/history · /me/weak-phonemes<br/>/me/sentences · DELETE /me"]
    APP --> WORDS["GET /words/{단어}<br/>사전 API + DB 캐시"]
    APP --> TTS["POST /tts<br/>Google TTS + 파일 캐시"]
    WORDS -- "사전에 음성 없음" --> TTS
    EVAL -- "기준 음성 없음" --> TTS
```

- **자주 틀리는 소리** (`/me/weak-phonemes`): 내 평가 기록에서 음소별 오류 횟수와 평균 GOP 를 집계해 상위 N개.
- **단어 사전** (`/words/{단어}`): Free Dictionary API 결과를 DB 에 캐시. 음성이 없으면 TTS 로 대체.
- **TTS** (`/tts`): 같은 (문장, 목소리)는 파일 캐시로 재사용, 하루 호출 상한으로 과금 방지.

## 6. 고정 규약 (모델과의 약속)

| 항목 | 값 |
|---|---|
| 오디오 | 16kHz, 모노, float32 |
| 멜 | 25ms 창(400샘플), 10ms 홉(160샘플), 80 bins, 로그 멜, 발화 단위 정규화 |
| 모델 출력 | `[T/2, 40]` 로그확률, 20ms 간격, 0 = blank, 1~39 = ARPAbet |
| 모델 교체 | `MODEL_BACKEND=mock|public|custom` (코드 수정 없음) |

자세한 규약: [`model_contract.md`](model_contract.md) · 응답 형식: [`api_schema.md`](api_schema.md) · 구현 세부: [`design_notes.md`](design_notes.md)
