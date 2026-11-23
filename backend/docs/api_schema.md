# `/evaluate` 응답 스키마 (초안 v0.1)

> 앱 팀 전달용 문서. 백엔드의 모든 `/evaluate` 응답은 이 스키마를 따른다.
> 스키마가 바뀌면 이 문서, 예시 JSON(`docs/examples/`), 서버 코드(`app/schemas/evaluate.py`)를 함께 수정한다.
> 상태: **초안** — "미정"으로 표시된 항목은 확정 전 변경될 수 있다.

- 엔드포인트: `POST /evaluate` (요청 형식은 별도 문서에서 확정 예정 — 녹음 파일 + 목표 문장 텍스트)
- 응답 본문: `application/json`, UTF-8
- 모든 키는 **항상 존재**한다. 값이 없으면 키를 생략하지 않고 `null`을 넣는다.
- 시간 단위는 초(`*_sec`, `t`), 점수는 0~100 실수(소수점 표시 여부는 앱에서 결정).

예시 파일
- 정상 응답: [`examples/evaluate_ok.json`](examples/evaluate_ok.json)
- 재녹음 요청: [`examples/evaluate_retry.json`](examples/evaluate_retry.json)

---

## 1. 최상위

| 필드 | 타입 | 설명 |
|---|---|---|
| `status` | `"ok"` \| `"retry"` | `ok`: 평가 성공. `retry`: 녹음 품질 문제로 평가 불가 → 앱은 재녹음을 안내한다. |
| `retry_reason` | string \| null | `status="retry"`일 때만 값이 있다. 아래 코드 표 참고. `ok`이면 `null`. |
| `sentence` | object \| null | 문장 전체 결과. `retry`이면 `null`. |
| `words` | array \| null | 단어별 결과(문장 순서대로). `retry`이면 `null`. |
| `intonation` | object \| null | 억양 비교 결과. `retry`이거나 억양 분석이 불가능한 경우(참조 음성 없음 등) `null`. |
| `meta` | object | 항상 존재. 디버깅·모니터링용 정보. |

### `retry_reason` 코드 (미정 — 판정 기준은 추후 확정)

| 코드 | 의미 | 앱 안내 문구 예시 |
|---|---|---|
| `no_speech` | 음성이 감지되지 않음 | "목소리가 들리지 않아요. 다시 녹음해 주세요." |
| `too_short` | 발화가 너무 짧음 | "문장을 끝까지 읽어 주세요." |
| `too_long` | 녹음이 허용 길이를 초과 | "조금 더 짧게 녹음해 주세요." |
| `too_noisy` | 배경 소음이 너무 큼 | "조용한 곳에서 다시 녹음해 주세요." |
| `clipping` | 입력 음량이 너무 커서 소리가 찌그러짐 | "마이크에서 조금 떨어져서 녹음해 주세요." |

앱은 모르는 코드를 받으면 일반 재녹음 문구를 보여주도록 구현해 둔다(코드가 추가될 수 있음).

---

## 2. `sentence`

| 필드 | 타입 | 설명 |
|---|---|---|
| `text` | string | 평가 대상 문장(요청에서 받은 목표 문장 그대로). |
| `score` | number (0~100) | 문장 종합 발음 점수. 높을수록 좋다. |
| `score_source` | `"formula"` \| `"calibration_model"` | 점수 산출 방식. `formula`: 보정 모델 없이 수식으로 계산(초기). `calibration_model`: 학습된 보정 모델 사용. 앱 표시에는 영향 없음, 분석·디버깅용. |

`intonation.counts_toward_total`이 `true`면 억양 점수가 `sentence.score`에 반영된 것이고, `false`면 발음 점수만으로 계산된 것이다.

---

## 3. `words[]`

| 필드 | 타입 | 설명 |
|---|---|---|
| `word` | string | 단어(문장부호 제거, 원래 대소문자 유지). |
| `score` | number (0~100) | 단어 발음 점수. |
| `error_prob` | number (0~1) | 이 단어에 발음 오류가 있을 확률. 앱은 이 값으로 단어 하이라이트(예: 빨강/노랑)를 결정할 수 있다. 하이라이트 기준값은 미정. |
| `phonemes` | array | 단어를 구성하는 음소별 결과(발음 순서대로). 삽입 오류 음소도 해당 위치에 포함된다. |

---

## 4. `phonemes[]`

| 필드 | 타입 | 설명 |
|---|---|---|
| `expected` | string \| null | 정답 음소(ARPAbet, 강세 숫자 없음, 예: `"R"`). `error_type="insertion"`이면 `null`. |
| `heard` | string \| null | 실제로 인식된 음소. `error_type="deletion"`이면 `null`. 정상 발음이면 `expected`와 같다. |
| `start_sec` | number | 녹음 시작 기준 음소 시작 시각(초). 앱에서 해당 구간 재생에 사용 가능. |
| `end_sec` | number | 음소 끝 시각(초). `end_sec >= start_sec`. 시간 해상도는 20ms. |
| `gop` | number \| null | GOP(Goodness of Pronunciation) 원점수. 정답 음소 로그확률 기반으로 **0 이하**이며 0에 가까울수록 좋다. 화면 표시용이 아닌 분석용. `insertion`이면 `null`. |
| `score` | number (0~100) | 음소 점수(`gop`를 0~100으로 변환한 값). 화면에는 이 값을 사용. |
| `error_type` | `null` \| `"substitution"` \| `"deletion"` \| `"insertion"` | `null`: 정상. `substitution`: 다른 음소로 발음(예: R→L). `deletion`: 음소를 빠뜨림. `insertion`: 없는 음소를 덧붙임(예: 단어 끝 '으'). |
| `tip` | string \| null | 한국어 교정 팁. 오류가 있고 교정법 표에 해당 항목이 있을 때만 값이 있다. 정상이면 `null`. |

### 필드 조합 규칙

| `error_type` | `expected` | `heard` | `gop` |
|---|---|---|---|
| `null` | 음소 | `expected`와 동일 | 숫자 |
| `substitution` | 음소 | `expected`와 다른 음소 | 숫자 |
| `deletion` | 음소 | `null` | 숫자 |
| `insertion` | `null` | 음소 | `null` |

### 음소 집합 (39개)

`AA AE AH AO AW AY B CH D DH EH ER EY F G HH IH IY JH K L M N NG OW OY P R S SH T TH UH UW V W Y Z ZH`

앱에서 음소를 IPA나 한글 표기로 보여주려면 이 39개에 대한 매핑 표를 사용한다(백엔드는 ARPAbet만 보낸다).

---

## 5. `intonation`

| 필드 | 타입 | 설명 |
|---|---|---|
| `score` | number (0~100) | 억양 유사도 점수. |
| `reference` | `"native"` \| `"tts"` | 비교 기준 음성. `native`: 원어민 녹음. `tts`: 원어민 녹음이 없어 TTS 음성 사용. |
| `counts_toward_total` | boolean | 억양 점수가 `sentence.score`에 반영되었는지 여부. TTS 기준일 때는 반영하지 않는 것을 기본으로 한다(미정). |
| `distance` | number (≥0) | 사용자와 기준 pitch 곡선 사이의 DTW 거리. 작을수록 비슷하다. 분석용. |
| `user_curve` | array of `{t, f0}` | 사용자 pitch 곡선. |
| `ref_curve` | array of `{t, f0}` | 기준 음성 pitch 곡선. |

### pitch 곡선 점 `{t, f0}`

| 필드 | 타입 | 설명 |
|---|---|---|
| `t` | number | 각 곡선의 녹음 시작 기준 시각(초). 두 곡선은 길이·시간축이 다를 수 있다. |
| `f0` | number \| null | 기본 주파수(Hz). 무성 구간(자음, 쉼)은 `null` → 앱은 선을 끊어서 그린다. |

미정: 곡선 샘플 간격, 화자 간 비교를 위한 정규화 방식(Hz 그대로 vs 반음 단위 변환), 그래프에서 두 곡선의 시간축 맞추기 방식.

---

## 6. `meta`

| 필드 | 타입 | 설명 |
|---|---|---|
| `model_backend` | `"mock"` \| `"public"` \| `"custom"` | 사용된 음소 인식 모델 종류. `mock`이면 가짜 결과이므로 앱 개발·테스트용. |
| `latency_ms` | number | 서버 처리 시간(밀리초). |

---

## 변경 이력

| 버전 | 날짜 | 내용 |
|---|---|---|
| v0.1 | 2026-11-23 | 초안 |
