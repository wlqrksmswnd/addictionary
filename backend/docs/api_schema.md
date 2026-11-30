# API 스키마 — `/evaluate`, `/words`, `/tts`, `/auth`, `/me`, `/game/speak` (초안 v0.14)

> 앱 팀 전달용 문서. 백엔드의 모든 `/evaluate` 응답은 이 스키마를 따른다.
> 스키마가 바뀌면 이 문서, 예시 JSON(`docs/examples/`), 서버 코드(`app/schemas/evaluate.py`)를 함께 수정한다.
> 상태: **초안** — "미정"으로 표시된 항목은 확정 전 변경될 수 있다.

- 엔드포인트: `POST /evaluate`
- 응답 본문: `application/json`, UTF-8
- 서버는 실제 평가 파이프라인(전처리 → G2P → 음소 모델 → 정렬 → GOP → 오류 판별 → 억양 → 점수)으로 응답한다. 음소 모델은 서버 설정을 따르며 지금은 **`mock`**(가짜 음소 모델)이다 → `meta.model_backend`로 구분. `docs/examples/evaluate_ok.json`은 형식 예시(고정 가짜 응답, `model_backend="fake"`)로 남겨 둔다.
- 모든 키는 **항상 존재**한다. 값이 없으면 키를 생략하지 않고 `null`을 넣는다.
- 시간 단위는 초(`*_sec`, `t`), 점수는 0~100 실수(소수점 표시 여부는 앱에서 결정).

예시 파일
- 정상 응답: [`examples/evaluate_ok.json`](examples/evaluate_ok.json)
- 재녹음 요청: [`examples/evaluate_retry.json`](examples/evaluate_retry.json)
- 에러: [`examples/error_missing_audio.json`](examples/error_missing_audio.json)
- 단어 사전: [`examples/word_hello.json`](examples/word_hello.json), TTS: [`examples/tts_response.json`](examples/tts_response.json)
- 로그인: [`examples/login_response.json`](examples/login_response.json), 자주 틀리는 소리: [`examples/weak_phonemes.json`](examples/weak_phonemes.json)
- 말하기 게임 판정: [`examples/game_speak_ok.json`](examples/game_speak_ok.json) (13절)

---

## 0. 요청

**로그인(선택):** `Authorization: Bearer <access_token>` 헤더를 붙이면(12절) 평가 결과가 내 기록에 저장된다.
헤더 없이도 평가는 되지만 기록은 남지 않는다. **헤더가 있는데 토큰이 잘못됐거나 만료되면 401 `unauthorized`** (조용히 비로그인 처리하지 않음 → 앱은 다시 로그인).


`POST /evaluate`, `Content-Type: multipart/form-data`

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `audio` | file | 예 | 녹음 파일. 지원 형식: **wav, m4a(mp4/AAC), webm, mp3**. 길이 0.3~30초(발화 기준, 서버 설정). 비어 있으면 에러(400). 형식이 맞지 않거나 길이가 벗어나면 200 + `status: "retry"`. |
| `text` | string | 예 | 평가할 영어 문장. 공백만 있거나 영어 단어가 없으면 에러(`missing_text`). |
| `reference_audio` | file | 아니오 | 원어민 기준 음성. 있으면 억양을 이 음성과 비교(`intonation.reference="native"`, 총점 반영), 없으면 같은 문장의 TTS 음성과 비교(`"tts"`, 총점 미반영). 파일이 비었거나 읽을 수 없으면 `intonation`만 `null`. |

```bash
curl -F "audio=@recording.wav" -F "text=I really like it." http://localhost:8000/evaluate
```

React Native(fetch) 예시:

```js
const form = new FormData();
form.append("audio", { uri: fileUri, name: "recording.m4a", type: "audio/m4a" });
form.append("text", "I really like it.");
const res = await fetch(`${API}/evaluate`, { method: "POST", body: form });
const body = await res.json();
if (!res.ok) { /* body = { code, message } — 7절 참고 */ }
else if (body.status === "retry") { /* 재녹음 안내 */ }
else { /* 결과 표시 */ }
```

HTTP 상태 코드: `200` = 평가 응답(`status`가 `ok` 또는 `retry`), `4xx/5xx` = 에러 응답(7절).
`retry`는 에러가 아니라 **정상 처리된 결과**이므로 200으로 온다.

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

### `retry_reason` 코드

> `too_noisy`, `clipping`은 판정 기준 미정으로 아직 나오지 않는다. 나머지는 모두 판정한다.

| 코드 | 의미 | 앱 안내 문구 예시 |
|---|---|---|
| `unsupported_format` | 지원하지 않는 형식이거나 손상되어 디코딩할 수 없는 파일 | "녹음 파일을 읽을 수 없어요. 다시 녹음해 주세요." |
| `no_speech` | 음성이 감지되지 않음(무음만 있음) | "목소리가 들리지 않아요. 다시 녹음해 주세요." |
| `too_short` | 앞뒤 무음을 뺀 발화가 최소 길이(기본 0.3초) 미만이거나, 문장 길이에 비해 너무 짧음(문장을 다 읽지 않음) | "문장을 끝까지 읽어 주세요." |
| `too_long` | 녹음이 최대 길이(기본 30초) 초과 | "조금 더 짧게 녹음해 주세요." |
| `too_slow` | 문장 길이에 비해 발화가 너무 김(지나치게 느리거나 중간에 오래 멈춤) | "조금 더 자연스러운 속도로 읽어 주세요." |
| `text_mismatch` | 녹음 내용이 목표 문장과 맞지 않음(다른 문장을 읽었거나 알아들을 수 없음) | "화면의 문장을 그대로 읽어 주세요." |
| `too_noisy` | 배경 소음이 너무 큼 | "조용한 곳에서 다시 녹음해 주세요." |
| `clipping` | 입력 음량이 너무 커서 소리가 찌그러짐 | "마이크에서 조금 떨어져서 녹음해 주세요." |

앱은 모르는 코드를 받으면 일반 재녹음 문구를 보여주도록 구현해 둔다(코드가 추가될 수 있음).

---

## 2. `sentence`

| 필드 | 타입 | 설명 |
|---|---|---|
| `text` | string | 평가 대상 문장(요청에서 받은 목표 문장 그대로). |
| `score` | number (0~100) | 문장 종합 점수. 높을수록 좋다. `formula`일 때: 발음 점수 = 0.9×(음소 점수 평균) + 0.1×(음소 점수 최솟값) − (삽입 1개당 감점 × 삽입 수 ÷ 단어 수) (음소 점수에는 삽입 음소 제외, 가중치·감점은 서버 설정·임시값). **삽입 음소가 하나라도 있으면 100이 되지 않는다.** `intonation.counts_toward_total`이 `true`면 0.8×발음 + 0.2×억양. |
| `score_source` | `"formula"` \| `"calibration_model"` | 점수 산출 방식. `formula`: 보정 모델 없이 수식으로 계산(초기). `calibration_model`: 학습된 보정 모델 사용. 앱 표시에는 영향 없음, 분석·디버깅용. |

`intonation.counts_toward_total`이 `true`면 억양 점수가 `sentence.score`에 반영된 것이고, `false`면 발음 점수만으로 계산된 것이다.

---

## 3. `words[]`

| 필드 | 타입 | 설명 |
|---|---|---|
| `word` | string | 단어(문장부호 제거, 원래 대소문자 유지). |
| `score` | number (0~100) | 단어 발음 점수 = 단어 안 정답 음소들의 `score` 집계(평균 또는 최솟값, 서버 설정) − **삽입 1개당 감점**(서버 설정 `INSERTION_PENALTY`). 0 미만은 0. 삽입(`insertion`) 음소가 있는 단어는 **100점이 되지 않는다**. |
| `error_prob` | number (0~1) | 이 단어에 발음 오류가 있을 확률. 앱은 이 값으로 단어 하이라이트(예: 빨강/노랑)를 결정할 수 있다. 하이라이트 기준값은 미정. 현재는 임시 계산(`1 − score/100`)이므로 삽입이 있는 단어는 0이 되지 않는다. |
| `phonemes` | array | 단어를 구성하는 음소별 결과(발음 순서대로). 삽입 오류 음소도 시간 순서대로 해당 위치에 포함된다. 단어와 단어 사이(또는 문장 끝)에 끼어든 모음은 **앞 단어**의 마지막에 붙는다. |

---

## 4. `phonemes[]`

| 필드 | 타입 | 설명 |
|---|---|---|
| `expected` | string \| null | 정답 음소(ARPAbet, 강세 숫자 없음, 예: `"R"`). `error_type="insertion"`이면 `null`. |
| `heard` | string \| null | 실제로 인식된 음소. `error_type="deletion"`이면 `null`. `substitution`이면 한국인 혼동 후보 목록(`data/confusions.json`) 중 들린 음소. 정상 발음이거나 판정하지 않은 경우 `expected`와 같다. |
| `start_sec` | number | 녹음 시작 기준 음소 시작 시각(초). 앱에서 해당 구간 재생에 사용 가능. 같은 단어 안의 음소 구간은 빈틈없이 이어진다(음소 사이 짧은 쉼은 양쪽에 반씩 포함). |
| `end_sec` | number | 음소 끝 시각(초). `end_sec >= start_sec`. 시간 해상도는 20ms. |
| `gop` | number \| null | GOP(Goodness of Pronunciation) 원점수 = 구간 평균(정답 음소 로그확률) − 구간 평균(프레임마다 가장 높은 음소 로그확률). **0 이하**이며 0이면 정답 음소가 가장 유력하게 들렸다는 뜻. 화면 표시용이 아닌 분석용. `insertion`이면 `null`. |
| `score` | number (0~100) | 음소 점수(`gop`를 0~100으로 변환한 값). 화면에는 이 값을 사용. `insertion`은 항상 0. |
| `error_type` | `null` \| `"substitution"` \| `"deletion"` \| `"insertion"` | `null`: 오류로 판정하지 않음. `substitution`: 혼동 후보 음소로 발음(예: R→L, TH→S). `deletion`: 음소를 빠뜨림(주로 단어 끝 자음). `insertion`: 없는 모음을 덧붙임(예: 단어 끝 '으'). **점수가 낮아도 `null`일 수 있다** — 혼동 후보 목록 밖의 음소로 들린 경우 오판을 막기 위해 유형을 판정하지 않는다. 앱은 `error_type`이 `null`이어도 낮은 `score`는 표시하는 것을 권장. |
| `tip` | string \| null | 한국어 교정 팁. (1) 오류가 있고 교정 문구 표(`data/corrections.json`, 검토 중인 초안)에 해당 조합이 있으면 그 문구. (2) `error_type`이 `null`이지만 `score`가 낮으면(서버 설정 `LOW_SCORE_TIP_THRESHOLD` 미만, 현재 50) **일반 안내 문구**. 그 외에는 `null`. 즉 `error_type`이 `null`이어도 `tip`이 있을 수 있다. 문구는 서버 배포 없이 바뀔 수 있으므로 앱에 하드코딩하지 않는다. |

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

pitch(목소리 높낮이) 곡선을 기준 음성과 DTW로 비교한 결과. 음소 평가와 독립이다.
사용자나 기준 음성에서 유성음이 거의 없거나(전부 무성음) 너무 짧으면 **`intonation`은 `null`**이다(에러로 처리하지 않음).

| 필드 | 타입 | 설명 |
|---|---|---|
| `score` | number (0~100) | 억양 유사도 점수. 정렬 경로 1스텝당 평균 반음 차이를 서버 기준값으로 환산(기준값은 임시). |
| `reference` | `"native"` \| `"tts"` | 비교 기준 음성. `native`: 원어민 녹음. `tts`: 원어민 녹음이 없어 TTS 음성 사용. |
| `counts_toward_total` | boolean | 억양 점수가 `sentence.score`에 반영되는지. **`native`이면 `true`, `tts`이면 `false`** (TTS 억양은 참고용). |
| `distance` | number (≥0) | 사용자와 기준 곡선 사이의 DTW 거리(반음 차이 합). 작을수록 비슷하다. 분석용. |
| `user_curve` | array of `{t, semitone}` | 사용자 억양 곡선. 최대 100개 점. |
| `ref_curve` | array of `{t, semitone}` | 기준 억양 곡선. **`user_curve`와 길이가 같고, i번째 점끼리 서로 대응한다**(DTW로 말 속도 차이를 맞춘 결과). |

### 억양 곡선 점 `{t, semitone}`

| 필드 | 타입 | 설명 |
|---|---|---|
| `t` | number | **그 곡선 자신의** 녹음 시작 기준 시각(초). 말 속도가 다르면 같은 i번째 점이라도 두 곡선의 `t`가 다르다. 시간 순서는 되돌아가지 않는다. |
| `semitone` | number | 목소리 높이를 반음 단위로 나타낸 값. **그 사람의 평균 높이 = 0**(높은 목소리/낮은 목소리 차이는 빠져 있음). +면 평균보다 높게, −면 낮게 말한 부분. 무성 구간(자음, 쉼)은 앞뒤 유성음 사이를 이어서 채우므로 `null`은 없다. |

앱 그래프 권장: x축을 점 번호(0~N−1, 두 곡선 공통)로 두고 두 곡선을 겹쳐 그리면 말 속도와 상관없이 억양 모양을 비교할 수 있다. 실제 시간 축이 필요하면 각 곡선의 `t`를 쓴다.


---

## 6. `meta`

| 필드 | 타입 | 설명 |
|---|---|---|
| `model_backend` | `"fake"` \| `"mock"` \| `"public"` \| `"custom"` | 결과를 만든 음소 모델. `mock`: 가짜 음소 모델로 실제 파이프라인을 돌린 결과(현재, 개발용 — 녹음 내용과 무관하게 문장을 정확히 읽은 것으로 가정). `public`/`custom`: 실제 모델. `fake`: 문서 예시용 고정 응답(서버는 더 이상 내지 않음). 앱은 `fake`/`mock`일 때 "테스트 결과" 표시를 권장. |
| `latency_ms` | number | 서버 처리 시간(밀리초, 업로드부터 응답 조립·저장까지). 단계별 시간은 서버 로그에 남는다. |

---

## 7. 에러 응답

요청이 잘못되었거나 서버 오류가 나면 HTTP 4xx/5xx와 함께 아래 형식으로 응답한다(FastAPI 기본 422 형식은 쓰지 않는다).

```json
{ "code": "missing_audio", "message": "audio 파일이 필요합니다." }
```

| 필드 | 타입 | 설명 |
|---|---|---|
| `code` | string | 기계가 읽는 에러 코드. 앱은 이 값으로 분기한다. |
| `message` | string | 사람이 읽는 한국어 설명. 디버깅용이며 그대로 사용자에게 보여줘도 되지만 문구는 바뀔 수 있다. |

| HTTP | `code` | 의미 |
|---|---|---|
| 400 | `missing_audio` | `audio` 파일 필드가 없음(파일이 아닌 문자열로 보낸 경우 포함). `audio`, `text` 둘 다 없으면 이 코드가 우선. |
| 400 | `empty_audio` | `audio` 파일이 0바이트 |
| 400 | `missing_text` | `text`가 없거나 공백뿐 (`/evaluate`, `/tts`) |
| 400 | `invalid_request` | 그 밖의 요청 형식 오류. `/game/speak`: `target`·`alternative`가 없거나 영어 단어 하나가 아님, 두 단어 발음이 같음 |
| 400 | `invalid_word` | `/words/{word}`: 영어 단어 하나가 아님(공백·숫자·특수문자, 64자 초과) |
| 400 | `text_too_long` | `/tts`: 문장이 최대 단어 수(서버 설정 `MAX_SENTENCE_WORDS`, 현재 20) 초과 |
| 404 | `word_not_found` | `/words/{word}`: 사전에 없는 단어 |
| 429 | `tts_daily_limit` | `/tts`: 서버의 하루 음성 생성 한도 도달(과금 방지). 이미 만든 음성(캐시)은 계속 받을 수 있다 |
| 502 | `tts_failed` | `/tts`: 음성 생성 서비스(Google) 호출 실패 |
| 503 | `dictionary_unavailable` | `/words/{word}`: 사전 서비스에 연결할 수 없음(재시도 후에도 실패) |
| 503 | `service_unavailable` | `/evaluate`, `/game/speak`: 서버 쪽 준비 문제(음성 변환 도구, 발음 사전, 음소 모델·점수 보정 모델 미준비). 원인은 서버 로그에 남는다 |
| 401 | `unauthorized` | 로그인 필요: `Authorization` 헤더가 없거나, 토큰이 잘못됨·만료됨·사용자 없음. 응답 헤더 `WWW-Authenticate: Bearer`. 앱은 다시 로그인한다 |
| 401 | `login_failed` | `/auth/login`: 구글 토큰 검증 실패(만료, 다른 앱용 토큰, 위조 등) |
| 503 | `auth_not_configured` | 서버에 로그인 설정(구글 클라이언트 ID, 토큰 서명 키)이 없음 |
| 503 | `tts_not_configured` | `/tts`: 서버에 음성 생성(TTS)이 설정되지 않음 |
| 413 | `file_too_large` | 업로드 최대 크기 초과(서버 설정 `MAX_UPLOAD_BYTES`, 현재 미설정) |
| 404 | `not_found` | 없는 경로 |
| 405 | `method_not_allowed` | 허용되지 않은 HTTP 메서드 |
| 500 | `internal_error` | 서버 내부 오류 |

앱은 모르는 `code`를 받으면 일반 오류 문구를 보여주도록 구현해 둔다(코드가 추가될 수 있음).

---

## 8. `GET /words/{word}` — 단어 뜻·발음기호·예시 음성

영어 단어 하나의 뜻, 발음기호, 예시 음성 URL. 사전 정보는 서버에 캐시되므로 같은 단어는 빠르게 돌아온다.
사전([Free Dictionary API](https://dictionaryapi.dev/))에 음성이 없으면 **TTS 음성으로 대체**한다.

```bash
curl http://localhost:8000/words/hello
```

```json
{
  "word": "hello",
  "phonetic": "/həˈləʊ/",
  "meanings": [
    {"part_of_speech": "noun", "definitions": [{"definition": "\"Hello!\" or an equivalent greeting.", "example": null}]},
    {"part_of_speech": "verb", "definitions": [{"definition": "To greet with \"hello\".", "example": null}]}
  ],
  "audio_url": "https://api.dictionaryapi.dev/media/pronunciations/en/hello-us.mp3",
  "audio_source": "dictionary",
  "audio_error": null,
  "cached": false
}
```

| 필드 | 타입 | 설명 |
|---|---|---|
| `word` | string | 소문자로 정규화한 단어 |
| `phonetic` | string \| null | 발음기호(IPA). 사전에 없으면 `null` |
| `meanings` | array | 품사별 뜻. `[{part_of_speech, definitions: [{definition, example}]}]`. 품사마다 최대 3개(서버 설정). `example`은 없으면 `null` |
| `part_of_speech` | string | (`meanings[]` 안) 품사. 예: `noun`, `verb` |
| `definitions` | array | (`meanings[]` 안) 이 품사의 뜻 목록 |
| `definition` | string | (`definitions[]` 안) 뜻 |
| `example` | string \| null | (`definitions[]` 안) 예문. 없으면 `null` |
| `audio_url` | string \| null | 예시 음성 URL. 사전 음성(mp3 등, 외부 URL) 또는 TTS 음성(이 서버의 `/audio/tts/…wav`). 둘 다 없으면 `null` |
| `audio_source` | `"dictionary"` \| `"tts"` \| `null` | 음성 출처. `null`이면 음성 없음 |
| `audio_error` | string \| null | TTS 대체에 실패한 이유(에러 코드, 예: `tts_not_configured`, `tts_daily_limit`, `tts_failed`). **이 경우에도 응답은 200**이고 뜻은 들어 있다 |
| `cached` | boolean | 사전 정보가 서버 캐시에서 나왔는지(디버깅용) |

에러: `invalid_word`(400), `word_not_found`(404), `dictionary_unavailable`(503). 형식은 7절.

## 9. `POST /tts` — 문장을 음성으로

```bash
curl -X POST http://localhost:8000/tts -H "Content-Type: application/json"      -d '{"text": "How are you today?", "voice": "female"}'
```

요청 (JSON)

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `text` | string | 예 | 영어 문장. 최대 20단어(서버 설정). 앞뒤·중복 공백은 정리된다 |
| `voice` | `"male"` \| `"female"` | 아니오 | 목소리. 생략하면 서버 기본값(`female`) |
| `speed` | number | 아니오 | 말하기 속도 0.25~2.0 (1.0 = 보통, 예: 0.7 = 느리게). 생략하면 1.0. 소수 둘째 자리로 반올림. Google TTS 가 음높이를 유지한 채 속도만 바꾼다. 범위 밖이면 400 `invalid_request` |

응답

```json
{"text": "How are you today?", "voice": "female", "speed": 1.0, "audio_url": "http://localhost:8000/audio/tts/3f…a1.wav", "cached": false}
```

| 필드 | 타입 | 설명 |
|---|---|---|
| `text` | string | 공백을 정리한 문장 |
| `voice` | `"male"` \| `"female"` | 사용한 목소리 |
| `speed` | number | 사용한 말하기 속도 (반올림한 값) |
| `audio_url` | string | WAV 파일 URL (16kHz, 모노, 16-bit). 같은 문장·목소리·속도는 항상 같은 URL. 속도마다 따로 만들어지고, 각각 하루 한도에 1회씩 센다(캐시 재사용은 제외) |
| `cached` | boolean | 이전에 만든 음성을 재사용했는지 (재사용은 하루 한도에 포함되지 않음) |

에러: `missing_text`·`text_too_long`·`invalid_request`(400), `tts_daily_limit`(429), `tts_failed`(502), `tts_not_configured`(503).

## 10. `GET /audio/tts/{filename}` — 생성된 음성 파일

`/words`, `/tts` 응답의 `audio_url`이 가리키는 WAV 파일. `Content-Type: audio/wav`. 없는 파일은 404 `not_found`.

## 11. `POST /auth/login` — 구글 로그인

앱이 구글 로그인으로 받은 토큰을 보내면, 서버가 구글 토큰을 검증하고 **이 서비스 전용 토큰(`access_token`)**을 돌려준다.
이후 요청에는 `Authorization: Bearer <access_token>`을 붙인다. 처음 로그인하면 계정이 만들어진다.

```bash
curl -X POST http://localhost:8000/auth/login -H "Content-Type: application/json"      -d '{"provider": "google", "id_token": "<구글 ID 토큰>"}'
```

요청 (JSON)

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `provider` | `"google"` | 예 | 로그인 제공자 (현재 구글만) |
| `id_token` | string | 둘 중 하나 | 구글 로그인 결과의 **ID 토큰 (권장)**. 서버가 서명·발급자·대상 앱·만료를 직접 검증 |
| `access_token` | string | 둘 중 하나 | 구글 액세스 토큰. ID 토큰을 쓸 수 없을 때. 우리 앱의 클라이언트 ID 로 발급된 토큰이어야 한다 |

`id_token`과 `access_token`은 **정확히 하나만** 보낸다 (둘 다/둘 다 없음 → 400 `invalid_request`).
앱의 구글 로그인 설정에서 **이 서버에 등록된 클라이언트 ID**(플랫폼별 Android/iOS/Web)로 토큰을 받아야 한다 — 다른 클라이언트 ID 로 받은 토큰은 401 `login_failed`.

응답

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs…",
  "token_type": "bearer",
  "expires_in": 604800,
  "user": {"id": 1, "nickname": "Alice", "email": "alice@gmail.com", "provider": "google"},
  "is_new_user": true
}
```

| 필드 | 타입 | 설명 |
|---|---|---|
| `access_token` | string | 이 서비스 전용 토큰. 앱에 안전하게 저장(기기 보안 저장소) |
| `token_type` | `"bearer"` | 항상 bearer |
| `expires_in` | number | 유효 시간(초, 현재 7일). **갱신 토큰은 없다** — 만료되면(401) 구글 로그인을 다시 해서 새로 받는다 |
| `user` | object | `id`, `nickname`(구글 이름 또는 이메일 앞부분), `email`(구글이 확인한 이메일만, 없으면 null), `provider` |
| `is_new_user` | boolean | 이번 로그인으로 가입했는지 (첫 화면 안내 등에 사용) |

에러: `invalid_request`(400), `login_failed`(401), `auth_not_configured`(503).

## 12. `/me/*` — 내 문장·기록·약점 (로그인 필수)

모두 `Authorization: Bearer <access_token>` 필요. 없거나 잘못되면 401 `unauthorized`. 다른 사용자의 데이터는 보이지 않는다.

### `GET /me/sentences` — 내가 추가한 문장

```json
{"sentences": [{"id": 3, "text": "Thank you very much.", "created_at": "2026-11-26T05:10:00"}]}
```

| 필드 | 타입 | 설명 |
|---|---|---|
| `sentences` | array | 내 문장 목록, 최신순 |
| `id` | number | 문장 ID (삭제할 때 사용) |
| `text` | string | 문장 (공백 정리됨) |
| `created_at` | string | 추가한 시각 (ISO 8601, UTC) |

### `POST /me/sentences` — 문장 추가

요청 `{"text": "I really like it."}` → **201** + `{"id", "text", "created_at"}`.
- 앞뒤·중복 공백은 정리해서 저장한다.
- **같은 문장이 이미 있으면 새로 만들지 않고 200 + 기존 문장**을 돌려준다.
- 최대 20단어(서버 설정). 에러: `missing_text`(빈 문장·영어 단어 없음), `text_too_long`(400).
- 이 문장으로 평가할 때 억양 기준은 TTS 음성이다(`intonation.reference = "tts"`).

### `DELETE /me/sentences/{id}` — 문장 삭제

**204** (본문 없음). 없거나 내 문장이 아니면 404 `not_found`. 이 문장으로 한 평가 기록은 지워지지 않는다.

### `DELETE /me` — 회원 탈퇴

**204** (본문 없음). 계정과 그 사용자의 **내 문장·평가 기록을 모두 지운다. 되돌릴 수 없다.**
- 앱은 탈퇴 전에 확인 창을 띄우고, 204 를 받으면 기기에 저장한 `access_token` 을 지운다.
- 지운 뒤 같은 토큰으로 요청하면 401 `unauthorized` ("사용자를 찾을 수 없습니다. 다시 로그인해 주세요.").
- 같은 구글 계정으로 다시 로그인하면 **새 계정**으로 가입된다(`is_new_user: true`, 이전 기록 없음).
- 구글 쪽 연결(앱의 구글 로그인 권한)은 서버가 끊지 않는다. 필요하면 앱에서 구글 로그아웃·권한 해제를 함께 호출한다.

### `GET /me/history?limit=N` — 내 평가 기록

로그인한 상태로 `/evaluate`를 호출한 기록만 있다. 최신순, `limit` 기본 20 · 최대 100.

```json
{
  "items": [
    {"id": 12, "text": "I think so.", "status": "ok", "retry_reason": null, "score": 78.5,
     "intonation_score": null, "model_backend": "mock", "created_at": "2026-11-26T05:12:31"}
  ],
  "limit": 20
}
```

| 필드 | 설명 |
|---|---|
| `items` | 평가 기록 목록, 최신순 |
| `limit` | 실제로 적용된 최대 개수 |
| `id` | 평가 기록 ID |
| `text` | 평가한 문장 |
| `status` / `retry_reason` | 평가 응답과 같음 (`retry`면 `score`는 null) |
| `score` | 문장 점수 |
| `intonation_score` | 억양 점수 (억양을 계산하지 못했으면 null) |
| `model_backend` | 평가에 쓴 음소 모델 (`meta.model_backend`와 같음) |
| `created_at` | 평가한 시각 (ISO 8601, UTC) |

### `GET /me/weak-phonemes?limit=N` — 자주 틀리는 소리

최근 평가 기록(최대 100개, `status=ok`만)에서 음소별로 집계해 **오류(치환·탈락) 횟수가 많은 순 → 평균 GOP 가 낮은 순**으로 상위 N개(`limit` 기본 5, 최대 39). 3번 미만 나온 음소는 뺀다(서버 설정).

```json
{
  "phonemes": [
    {"phoneme": "TH", "count": 12, "error_count": 7, "error_rate": 0.583, "mean_gop": -3.42,
     "mean_score": 41.2, "common_heard": "S", "tip": "혀끝을 윗니와 아랫니 사이에 살짝 내밀고, …"}
  ],
  "evaluations_used": 18
}
```

| 필드 | 설명 |
|---|---|
| `phonemes` | 자주 틀리는 순서의 목록 |
| `phoneme` | ARPAbet 음소 |
| `count` / `error_count` / `error_rate` | 나온 횟수 / 치환·탈락으로 판정된 횟수 / 비율 |
| `mean_gop` / `mean_score` | 평균 GOP(0 이 가장 좋음) / 평균 음소 점수(0~100) |
| `common_heard` | 가장 많이 대신 들린 음소 (치환이 없으면 null) |
| `tip` | 가장 흔한 오류의 교정 문구 (없으면 null) |
| `evaluations_used` | 집계에 쓴 평가 수 |

## 13. `POST /game/speak` — 최소대립쌍 말하기 판정

'말하고 맞히기' 게임용. 사용자가 제시 단어(`target`, 예: sheep)를 말한 녹음을 보내면, 서버가 그 녹음이 `target`과
헷갈리는 짝(`alternative`, 예: ship) 중 **어느 쪽으로 들렸는지** 판정한다. 로그인과 무관하다(`Authorization` 헤더는
보내도 무시하고, 기록도 남지 않는다). `/evaluate`처럼 녹음 문제는 에러가 아니라 200 + `status: "retry"`로 온다.

```bash
curl -F "audio=@sheep.m4a" -F "target=sheep" -F "alternative=ship" http://localhost:8000/game/speak
```

```js
const form = new FormData();
form.append("audio", { uri: fileUri, name: "recording.m4a", type: "audio/m4a" });
form.append("target", "sheep");
form.append("alternative", "ship");
const res = await fetch(`${API}/game/speak`, { method: "POST", body: form });
const body = await res.json();
if (!res.ok) { /* body = { code, message } — 7절 */ }
else if (body.status === "retry") { /* 재녹음 안내 (1절 retry_reason 코드) */ }
else if (body.heard === "target") { /* 맞힘 */ }
else { /* "alternative" = 짝 단어로 들림, "unclear" = 구별하기 어려움 */ }
```

### 게임 요청 필드 (`multipart/form-data`)

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `audio` | file | 예 | 녹음 파일. 형식·길이 규칙은 `/evaluate`(0절)와 같다 |
| `target` | string | 예 | 제시 단어. 영어 단어 하나(알파벳, 아포스트로피, 하이픈, 최대 64자). 아니면 400 `invalid_request` |
| `alternative` | string | 예 | 헷갈리는 짝 단어. 규칙은 `target`과 같다. 두 단어의 발음(음소열)이 같으면 400 `invalid_request` |

### 게임 응답 필드

예시: [`examples/game_speak_ok.json`](examples/game_speak_ok.json)

```json
{
  "status": "ok",
  "retry_reason": null,
  "heard": "target",
  "target_score": 100.0,
  "alternative_score": 41.4,
  "meta": { "model_backend": "mock", "latency_ms": 42.0 }
}
```

재녹음: `{"status": "retry", "retry_reason": "no_speech", "heard": null, "target_score": null, "alternative_score": null, "meta": {…}}`

모든 키는 항상 존재한다.

| 필드 | 타입 | 설명 |
|---|---|---|
| `status` | `"ok"` \| `"retry"` | `ok`: 판정함. `retry`: 녹음 문제로 판정 불가 → 재녹음 안내 |
| `retry_reason` | string \| null | `retry`일 때만 값. 코드는 1절 표와 같다. 단어 하나라 `too_slow`는 나오지 않고, `text_mismatch`는 두 단어 어느 쪽과도 맞지 않을 때(다른 말을 함) |
| `heard` | `"target"` \| `"alternative"` \| `"unclear"` \| null | 들린 단어. 두 점수 중 높은 쪽이며, 차이가 서버 기준값보다 작으면 `unclear`. `retry`이면 `null` |
| `target_score` | number \| null | 녹음이 `target`처럼 들린 정도(0~100). `retry`이면 `null` |
| `alternative_score` | number \| null | 녹음이 `alternative`처럼 들린 정도(0~100). `retry`이면 `null` |
| `meta` | object | 6절과 같음 (`model_backend`, `latency_ms`) |

점수 계산(참고, 값은 임시): 두 단어의 음소 수가 같으면(ship/sheep) 서로 다른 위치 음소의 발음 점수(4절 `score`와 같은 GOP
환산), 다르면(card/car) 단어 전체의 정렬 신뢰도를 같은 규칙으로 0~100으로 바꾼 값이다. 앱은 `heard`로 정답 여부를
판단하고, 점수는 보조 표시로만 쓰는 것을 권장한다.

에러: `missing_audio`·`empty_audio`·`invalid_request`(400), `file_too_large`(413), `service_unavailable`(503). 형식은 7절.

## 억양 기준 음성 (참고)

사용자가 직접 추가한 문장은 원어민 녹음이 없으므로 같은 문장의 TTS 음성을 억양 비교 기준으로 쓴다. 이때 `/evaluate` 응답의 `intonation.reference = "tts"`, `counts_toward_total = false`(총점에 반영 안 함).

## 변경 이력

| 버전 | 날짜 | 내용 |
|---|---|---|
| v0.1 | 2026-11-23 | 초안 |
| v0.2 | 2026-11-23 | 요청 형식(0절), 에러 응답(7절) 추가. `meta.model_backend`에 `fake` 추가 |
| v0.3 | 2026-11-23 | `retry_reason`에 `unsupported_format` 추가, 지원 형식·길이 명시 |
| v0.4 | 2026-11-24 | `retry_reason`에 `too_slow`, `text_mismatch` 추가. `too_short` 의미 확장. `gop` 정의, `start_sec`/`end_sec` 구간 규칙 명시 |
| v0.5 | 2026-11-25 | `error_type`/`heard`/`tip` 판정 규칙 명시(혼동 후보 목록, 교정 문구 표). 삽입 음소 위치와 단어 점수 제외 규칙 명시. 형식 변경 없음 |
| v0.6 | 2026-11-25 | 필드 형식 변경 없음, **값의 의미 변경**: `words[].score`에 삽입 감점 적용(삽입 있는 단어는 100점 불가, `error_prob` > 0). `tip`은 `error_type`이 `null`이어도 점수가 낮으면 일반 안내 문구가 들어갈 수 있음 |
| v0.7 | 2026-11-25 | **형식 변경**: 억양 곡선 점 `{t, f0}` → `{t, semitone}` (Hz/무성음 null → 화자 평균 기준 반음, null 없음). `user_curve`와 `ref_curve`는 길이가 같고 i번째 점끼리 대응(DTW 정렬, 최대 100점). `counts_toward_total` 규칙 확정(native=true, tts=false). 유성음 부족 시 `intonation`=null |
| v0.8 | 2026-11-26 | `GET /words/{word}`(8절), `POST /tts`(9절), `GET /audio/tts/{filename}`(10절) 추가. 에러 코드 `invalid_word`, `word_not_found`, `dictionary_unavailable`, `text_too_long`, `tts_not_configured`, `tts_daily_limit`, `tts_failed` 추가. `/evaluate` 형식 변경 없음 |
| v0.9 | 2026-11-26 | `/evaluate`가 고정 가짜 응답 대신 실제 파이프라인으로 응답(`model_backend="mock"`). 요청에 `reference_audio`(선택) 추가. `sentence.score` 계산식 명시. 에러 코드 `service_unavailable` 추가. 응답 필드 형식 변경 없음 |
| v0.10 | 2026-11-26 | 형식 변경 없음, **값의 의미 변경**: `sentence.score`에 삽입 감점 반영(삽입이 있으면 100 불가) |
| v0.11 | 2026-11-26 | 구글 로그인 `POST /auth/login`(11절), 로그인 필수 `/me/sentences`·`/me/history`·`/me/weak-phonemes`(12절) 추가. `/evaluate`에 선택 `Authorization` 헤더(로그인 시에만 기록 저장, 잘못된 토큰은 401). 에러 코드 `unauthorized`, `login_failed`, `auth_not_configured` 추가 |
| v0.12 | 2026-11-26 | 회원 탈퇴 `DELETE /me`(12절) 추가 — 계정·내 문장·평가 기록 삭제. 다른 응답 형식 변경 없음 |
| v0.13 | 2026-11-28 | 최소대립쌍 말하기 게임 판정 `POST /game/speak`(13절) 추가. 새 에러 코드 없음(`invalid_request` 재사용). 다른 응답 형식 변경 없음 |
