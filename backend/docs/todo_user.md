# TODO(USER) — 결정이 필요한 항목

코드의 `TODO(USER)` 와 단계별 보고에서 나온 미결 사항을 모두 모은 목록. 값을 정하면 해당 위치(대부분 `.env` 로 덮어쓸 수 있음)를
고치고 이 표에서 지운다. `tests/test_todo_user_sync.py` 가 코드의 `TODO(USER)` 설정값이 여기 빠짐없이 있는지 확인한다.

- **임시값**: 동작하도록 넣어 둔 출발점. 근거가 없으므로 다시 정해야 한다.
- **미정**: 비어 있거나 기능이 없다.
- 위치의 `config.py` = `app/core/config.py` (값은 `.env` 로 바꿀 수 있다)

최종 정리: 2026-11-26 (제출 전 점검)

> ### 검증 상태 — 먼저 읽을 것
> - 판정 규칙(정렬·GOP·재녹음·오류 유형·점수)과 기준값은 대부분 **Mock 모델**(정답 0.9 / 나머지 ≈0.0026, blank 거의 없음)로 만들었다.
> - 공개 모델(`public`, 실제 CTC 모델)로 합성 음성(Windows SAPI) 6개를 돌린 결과(`configs/thresholds_report.md`):
>   **`MIN_ALIGN_CONFIDENCE`(-3.0)로는 다른 문장을 하나도 걸러내지 못했다(6/6 통과).** 맞는 문장 -0.14 ~ -0.19, 다른 문장 -0.78 ~ -2.32.
>   실제 모델은 프레임의 약 79%가 blank 라 Mock 과 분포가 크게 다르다.
> - 억양은 합성 음성(지정한 F0 곡선을 따르는 하모닉 신호)으로만 검증했다.
> - 외부 API(사전, Google TTS, 구글 로그인)는 모킹으로만 테스트했다.
> - 따라서 아래 **임시값 대부분은 학습 팀 모델 + 실제 녹음(원어민·한국인 학습자, 정상·오류 발음)으로 다시 정해야 한다.**
>   재측정 도구: `python -m scripts.check_model --backend custom --samples <녹음 폴더>`

---

## 0. 우선순위 높음

| 항목 | 현재 | 위치 | 필요한 판단 | 결정에 필요한 정보 |
|---|---|---|---|---|
| 정렬 신뢰도 기준 `MIN_ALIGN_CONFIDENCE` (→ `text_mismatch`) | **임시값** -0.85 (2026-11-28, -3.0 에서 변경). **실제 녹음 3개와 합성 음성 기준의 임시값 — 녹음을 종류별로 더 모아 다시 정할 것** | `config.py`, `app/services/validity.py` | 기준값. 신뢰도 계산을 blank 를 뺀 음소 프레임만으로 바꿀지도 | 학습 모델 기준 사용자 녹음: 맞게 읽음 -0.22 / TH→S -0.41 / 다른 문장 -1.03. 합성 음성: 맞는 문장 최저 -0.75(한국어 억양), 다른 문장 최고 -0.72 → 일부 겹침. 종류별(정상·오류·다른 문장) 5개 이상씩 모아 `check_model.py` 로 재측정 |
| 멜 전처리 세부값 `MEL_N_FFT`(400), `MEL_CENTER`(True), `MEL_F_MIN`(0), `MEL_F_MAX`(None), `MEL_LOG_EPS`(1e-6), `MEL_NORM_EPS`(1e-5), 윈도우(hann) | **임시값** (torchaudio 기본값) | `config.py`, `app/core/constants.py`, `docs/model_contract.md` 2절 | 학습 코드와 같은 값으로 맞추기 (다르면 모델이 정상이어도 결과가 크게 나빠짐) | 학습 팀 전처리 코드. `MEL_CENTER` 는 프레임 수 T 를 바꾼다 |
| 학습 팀 체크포인트 (`MODEL_BACKEND=custom`) | 어댑터 구현됨 (멜·**원본 파형** 입력), 학습 스모크 내보내기로 연결 확인. **실제 학습 체크포인트 없음** | `app/models/custom.py`, `MODEL_CHECKPOINT_PATH`, `CUSTOM_MODEL_INPUT` | 받아서 연결 | export 폴더(`phoneme_model.pt` + `export_info.json` + `vocab.json`)를 통째로 받아 `check_model.py` 로 확인 |
| 학습 쪽 `export_info.json` 에 `"input_type": "waveform"` 추가 (제안) | 지금은 `"input"` 설명 문자열의 첫 단어(`waveform …`)로 판별 | 학습 `phoneme_training/export.py` | 키를 추가할지 (백엔드는 키가 있으면 우선 사용, 없어도 동작) | 설명 문구가 바뀌면 판별이 깨질 수 있음 → 기계용 키가 안전. `"sample_rate": 16000` 도 같이 넣으면 검사함 |
| 구글 로그인 설정 `GOOGLE_CLIENT_IDS`, `JWT_SECRET` | **미정** (비어 있음 → 로그인 503) | `.env` | 값 발급·생성. **안드로이드 우선**: 웹 클라이언트 ID(앱의 `serverClientId` 와 같은 값, 토큰 `aud` 에 주로 찍힘) + 안드로이드 클라이언트 ID. **iOS 는 나중에** iOS 클라이언트 ID 만 목록에 추가하고 서버 재시작 (코드 수정 없음) | Google Cloud 콘솔 OAuth 클라이언트 ID — Web, Android(패키지명 + debug·release 키 SHA-1 둘 다), 나중에 iOS(번들 ID). 클라이언트 Secret 은 쓰지 않음 / `JWT_SECRET`: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |

## 1. 모델 / 학습 팀

| 항목 | 현재 | 위치 | 필요한 판단 | 결정에 필요한 정보 |
|---|---|---|---|---|
| torch 버전 `torch==2.11.0` | **임시값** (torchaudio 2.11 이 마지막 릴리스라 고정) | `pyproject.toml`, `Dockerfile` | 이대로 둘지 | 학습 팀의 torch 버전과 체크포인트 로딩 호환 |
| 공개 모델 `PUBLIC_MODEL_NAME` (동작 확인용) | **임시값** `facebook/wav2vec2-lv-60-espeak-cv-ft` | `config.py`, `data/phoneme_map_public.json` | 확인용으로 계속 쓸지. 바꾸면 매핑 표를 다시 만들어야 함 | 후보 모델의 음소 표기·라이선스·크기 |
| 모델 장치 `MODEL_DEVICE` | auto | `config.py` | 운영 서버에 GPU 를 둘지 | 서버 사양, 요청량 (CPU 추론 ~0.2초/문장, public 기준) |
| 사용자 녹음의 weather 인식 | 두 녹음 모두 `L EH T ER` 로 인식 (W·DH 0점, 2026-11-28) | — | 실제 발음 차이인지 모델 오인식인지 | 해당 녹음(`samples_local/per_test/01…`)을 직접 들어 보기, 다른 화자의 weather 녹음 |
| 학습된 점수 보정 모델 (`CALIBRATOR_BACKEND=model`) | **미정** (미구현 → 503) | `app/models/factory.py` | 만들지, 언제 | 사람이 매긴 점수가 붙은 녹음 데이터. 어댑터는 `score_source='calibration_model'` 로 내면 됨 |

## 2. 재녹음 판정

| 항목 | 현재 | 위치 | 필요한 판단 | 결정에 필요한 정보 |
|---|---|---|---|---|
| 초/음소 하한 `MIN_SEC_PER_PHONEME` (→ `too_short`) | **임시값** 0.03 | `config.py` | 기준값 | 문장을 중간까지만 읽은 녹음의 분포. 합성 음성은 0.09~0.13 |
| 초/음소 상한 `MAX_SEC_PER_PHONEME` (→ `too_slow`) | **임시값** 0.5 | `config.py` | 기준값 | 아주 느리게 / 중간에 오래 멈춘 녹음의 분포 |
| 최소 발화 길이 `AUDIO_MIN_SEC` | **임시값** 0.3초 | `config.py` | 0.3초 유지 또는 1초 | 짧은 단어 연습을 허용할지 (기획) |
| 최대 녹음 길이 `AUDIO_MAX_SEC` | **임시값** 30초 | `config.py` | 기준값 | 연습 문장 최대 길이, 처리 시간 |
| `too_noisy` 판정 `min_snr_db` | **미정** (판정 미구현) | `configs/thresholds.yaml` | 구현할지, 기준값 | 소음 환경 녹음의 SNR 분포 |
| `clipping` 판정 `max_clipping_ratio` | **미정** (판정 미구현) | `configs/thresholds.yaml` | 구현할지, 기준값 | 실제 녹음의 클리핑 비율 |
| 재녹음 안내 문구 (`too_slow`, `text_mismatch` 등) | 코드 확정, **문구는 임시** | `docs/api_schema.md` 1절 | 앱 표시 문구 | 앱 팀 협의 |

## 3. 점수

| 항목 | 현재 | 위치 | 필요한 판단 | 결정에 필요한 정보 |
|---|---|---|---|---|
| GOP 0~100 환산 `GOP_SCORE_FLOOR` / `GOP_SCORE_CEIL` | **임시값** -10.0(0점) / 0.0(100점) (2026-11-28 조합 B, 이전 -5.0) | `config.py` | 기준값 | 실제 모델의 정상·오류 발음 GOP 분포. 맞게 읽으면 거의 모두 0 이었음(리포트 3절) |
| 단어 점수 집계 `WORD_SCORE_AGG` | **임시값** mean | `config.py` | mean / min | 사람이 매긴 단어 점수와 비교 |
| 문장 점수 가중치 `SENTENCE_SCORE_W_MEAN` / `SENTENCE_SCORE_W_MIN` | **임시값** 0.9 / 0.1 (2026-11-28 조합 B, 이전 0.7 / 0.3) | `config.py` | 가중치 | 사람이 매긴 문장 점수와 비교 (최솟값 비중이 크면 한 음소 실수에 민감) |
| 문장 점수의 억양 비중 `INTONATION_WEIGHT` (native 기준일 때만) | **임시값** 0.2 | `config.py` | 비중 | 기획 + 사용자 평가 |
| 삽입 감점 `INSERTION_PENALTY` (삽입 1개당) | **임시값** 10점 (1~100) | `config.py` | 감점 크기 | 사람 평가와 비교 |
| 문장 점수의 삽입 감점 방식 | **임시** 단어별 감점의 평균(감점×삽입 수÷단어 수), 삽입이 있으면 최대 99.9 | `app/models/calibrator_formula.py` | 방식 | 긴 문장일수록 감점이 작아지는 것이 괜찮은지 |
| 낮은 점수 안내 기준 `LOW_SCORE_TIP_THRESHOLD` | **임시값** 50점 | `config.py` | 기준값 | GOP 환산 확정 후 '틀렸다'고 느끼는 점수대 |
| 단어 `error_prob` | **임시 계산** `1 − 단어 점수/100` (확률이 아님) | `app/services/scoring.py` | 실제 정의 | 보정 모델 또는 오류 라벨이 붙은 데이터 |
| 단어 하이라이트 기준 `word_highlight_error_prob` | **미정** | `configs/thresholds.yaml` | 앱 표시 기준 | 앱 팀 협의 (`error_prob` 자체가 임시) |

## 4. 오류 유형 판별

| 항목 | 현재 | 위치 | 필요한 판단 | 결정에 필요한 정보 |
|---|---|---|---|---|
| 치환 기준 `SUBSTITUTION_MIN_PROB_DIFF` | **임시값** 0.4 (2026-11-28 조합 B, 이전 0.2) | `config.py`, `app/services/errors.py` | 기준값 | 혼동 음소쌍(TH/S, R/L 등) 오류 녹음과 정상 녹음의 확률 차이 분포 |
| 탈락 기준 `DELETION_MAX_SEC` / `DELETION_MAX_PROB` | **임시값** 0.04초 / 0.3. 2026-11-28: 확률을 **blank 제외 음소 확률**로 판정하도록 변경 (맞게 낸 소리 오판 해소) | `config.py`, `app/services/errors.py` | 기준값. 실제 모델은 정렬 구간이 거의 모두 0.02~0.04초라 길이 조건은 사실상 항상 통과 → 확률 조건만 의미가 있음 | 탈락한 음소 녹음의 blank 제외 확률 분포 (design_notes '실제 모델 확인 결과') |
| 탈락 범위 `DELETION_SCOPE` | **임시값** consonant | `config.py` | 단어 끝 자음만으로 좁힐지 | 단어 중간 탈락 오판 빈도 |
| 삽입 기준 `INSERTION_MIN_PROB` / `INSERTION_MIN_SEC` | **임시값** 0.5 / 0.06초. **실제 모델에서는 사실상 동작하지 않음** — 학습 모델은 소리마다 1프레임(0.02초)만 내서 모음이 3프레임(0.06초) 이상 이어지는 일이 거의 없다 | `config.py`, `app/services/errors.py` | 판정 방식을 바꿀지 (예: 1프레임 스파이크 + blank 제외 확률, 또는 자유 디코딩(greedy) 결과와 정답 음소열 비교) | '으' 삽입 녹음 (예: "desk" → "데스크") 몇 개 |
| 문장 맨 앞 삽입을 첫 단어에 붙이는 규칙 | 결정함 — 확인 필요 | `app/services/errors.py` | 이 규칙을 유지할지 | 앱 화면 표시 방식 |
| 혼동 후보 목록 | **초안** (요청 기본 목록 + DH→D/Z, ZH→JH 추가) | `data/confusions.json` | 검토·보강 | 영어 교육 담당자 검토, 실제 오류 통계 |
| 교정 문구 (치환 17·어말 탈락 4·삽입 3·낮은 점수 일반 안내) | **초안** ('검토 필요' 표시) | `data/corrections.json` | 문구 검수. 문구 없는 혼동 6쌍(S·D·T→TH, P→F, B→V, ZH→JH)은 tip null | 영어 교육 담당자 검수 → `_상태` 를 '검토 완료'로 |
| 단어 중간 탈락 문구 `deletion.other` | **미정** (비어 있음) | `data/corrections.json` | 필요한 음소별 문구 | 실제 오류 통계 |
| AO 음소 과소평가 | **미처리** — 공개 모델은 "walk" 를 AA 로 들음(CMUdict 는 AO) | — | AO/AA 를 같은 것으로 볼지 | 학습 팀 모델에서도 같은지 확인 |

## 5. 음성 전처리 / VAD

| 항목 | 현재 | 위치 | 필요한 판단 | 결정에 필요한 정보 |
|---|---|---|---|---|
| `VAD_AGGRESSIVENESS` | **임시값** 2 | `config.py` | 기준값 | 실제 녹음(폰 마이크, 조용한/시끄러운 환경)의 앞뒤 자르기 결과 |
| `VAD_MIN_SPEECH_FRAMES` | **임시값** 3 | `config.py` | 기준값 | 잡음 튐 무시 vs 짧은 단어 보존 |
| `VAD_PADDING_SEC` | **임시값** 0.1초 (2026-11-28 측정 후 유지 결정) | `config.py` | 기준값 | 측정(원어민 10·사용자 녹음 10, PER): 0.1 → 2.8% / 47.1%, 0.2 → 3.0% / 45.7%, 0.3 → 3.1% / 46.4%, 0.5 → 3.1% / 44.3%. 차이가 표본 흔들림 수준이라 유지. 0.1초에서 문장 끝 자음이 잘린 사례 1개(big 의 K, 0.3초 이상에서 살아남) → 앞뒤 자음 문장을 더 녹음해 다시 볼 것 |
| `ENERGY_VAD_THRESHOLD_DBFS` (webrtcvad 가 없을 때만) | **임시값** -40 dBFS | `config.py` | 기준값 | 실제 녹음의 무음/발화 RMS |
| 지원 형식 `ALLOWED_AUDIO_FORMATS` | **임시값** wav, m4a, webm, mp3 | `config.py` | iOS caf, Android 3gp 를 받을지 | 앱 녹음 형식 |
| 업로드 최대 크기 `MAX_UPLOAD_BYTES` | **미정** (제한 없음) | `config.py` | 크기 | 최대 녹음 길이·형식 |

## 6. 억양

| 항목 | 현재 | 위치 | 필요한 판단 | 결정에 필요한 정보 |
|---|---|---|---|---|
| 점수 환산 `INTONATION_DIST_BEST` / `INTONATION_DIST_WORST` | **임시값** 0.5 / 2.0 (스텝당 평균 반음 차이, 2026-11-28 이전 0.2 / 1.0). 0.2 / 1.0 은 합성 신호 기준이라 실제 음성은 거의 0점이었음 | `config.py` | 기준값 | TTS 기준과의 거리: 영어 합성 0.63, 한국어 억양 합성 0.47, 사용자 녹음 1.1(Think)·1.45(Sink, 평평함). **원어민끼리** 비교한 거리 분포 / 억양이 확실히 다른 녹음의 거리 |
| 가짜 유성음 제거 `PITCH_MIN_VOICED_RUN` / `PITCH_ISOLATED_MAX_SEC` / `PITCH_ISOLATED_OUTLIER_SEMITONES` | **임시값** 5프레임 / 0.2초 / 6반음 (2026-11-28 추가) | `config.py`, `app/services/pitch.py` | 기준값 | 사용자 녹음 앞부분 잡음(65Hz, 1초 공백으로 떨어짐)이 유성음으로 잡힌 사례. 탐색 하한(65Hz) 값을 일괄로 지우면 낮은 남성 원어민의 실제 문장 끝 하강(10문장 중 최대 200프레임)까지 지워져서, **떨어져 있으면서 평소 높이에서 크게 벗어난 짧은 구간만** 지운다. 측정상 지워진 곳은 녹음 앞뒤 끝 65~67Hz 구간뿐 |
| 보간하지 않는 긴 공백 `PITCH_MAX_INTERP_GAP_SEC` | **임시값** 0.3초 (2026-11-28 추가) | `config.py`, `app/services/pitch.py` | 기준값 | 말을 멈춘 약 1초 공백을 직선으로 이어 가짜 상승 곡선이 생긴 사례. 단어 사이 자연스러운 쉼(0.1~0.3초)은 계속 보간 |
| DTW 방식 `INTONATION_DTW_METHOD` | **임시값** fastdtw | `config.py` | fastdtw / band | 실제 음성에서 두 방식의 점수 분리도와 속도 (합성 음성에서는 band 가 더 잘 구분했고 13~19배 빨랐음) |
| `INTONATION_DTW_BAND` | **임시값** 30프레임(0.3초) | `config.py` | 기준값 | 실제 음성의 지역적 말 속도 변화 |
| 최소 유성음 길이 `PITCH_MIN_VOICED_SEC` | **임시값** 0.3초 | `config.py` | 기준값 | 짧은 문장에서 억양 점수를 낼지 |
| 무성음 처리 `PITCH_UNVOICED` | interpolate | `config.py` | interpolate / drop | 실제 음성에서 두 방식 비교 |
| 억양 사유 코드(`too_short`, `no_voiced`) 응답 노출 | **미정** (지금은 `intonation`=null 만) | `docs/api_schema.md` | 노출할지 | 앱 팀 협의 |
| fastdtw C 확장 | 미설치 (순수 Python) | — | 배포 환경에서 확인 | `scripts/bench_dtw.py` 재실행 |
| 서버 시작 warm-up `WARMUP_ON_STARTUP` | **구현됨** (켜짐): G2P 약 7초 + pitch 약 8초를 백그라운드로, 모델은 로드 후 0.5초 무음 추론 1회. `/health` 의 `warmup_status`, `ready` | `app/services/warmup.py` | 앱 첫 요청 타임아웃을 몇 초로 둘지 (warm-up 끝나기 전 요청은 느림) | 앱 HTTP 타임아웃 설정, 서버 시작 후 시연까지의 시간 |

## 7. G2P

| 항목 | 현재 | 위치 | 필요한 판단 | 결정에 필요한 정보 |
|---|---|---|---|---|
| 동형이의어 | g2p_en 그대로 (부정확: "I live here" → L AY V) | `app/services/g2p.py` | 문장별 정답 발음을 직접 지정할지 | 연습 문장 목록 |

## 8. 단어 사전 / TTS

| 항목 | 현재 | 위치 | 필요한 판단 | 결정에 필요한 정보 |
|---|---|---|---|---|
| TTS 목소리 `TTS_VOICE_MALE` / `TTS_VOICE_FEMALE` | **미정** (비어 있음 → 성별만 보내 Google 기본 목소리) | `.env`, `config.py` | 목소리 종류·이름 | `python -m scripts.list_voices`, 종류별 무료 한도·단가(`docs/design_notes.md` 'TTS 목소리 선택', 공식 가격표 재확인) |
| 일일 TTS 호출 상한 `TTS_DAILY_LIMIT` | **임시값** 500회 | `config.py` | 상한 | 고른 목소리 종류의 월 무료 한도 ÷ 30 ÷ 평균 문장 길이 |
| 기본 목소리 `TTS_DEFAULT_VOICE` | **임시값** female | `config.py` | 기본값 | 기획 |
| 문장 최대 단어 수 `MAX_SENTENCE_WORDS` | **임시값** 20 (`/tts`, `/me/sentences` 에 적용) | `config.py` | `/evaluate` 에도 적용할지 — 2026-11-28 적용하지 않기로 결정 (정렬 int8 버그를 고쳐 긴 문장도 처리됨: 29초·247음소 6.4초, 18초·177음소 1.0초) | TTS 기준 음성이 20단어를 넘으면 억양만 null |
| 사전 404 캐시 시간 `DICTIONARY_NOT_FOUND_TTL_HOURS` | **임시값** 24시간 | `config.py` | 기준값 | 사전 데이터 갱신 주기 |
| TTS 음성 캐시 정리 | **없음** (계속 쌓임) | `data/tts_cache/`, Docker `tts-cache` 볼륨 | 보관 기간·최대 용량 | 문장 수 증가 속도 |
| 사전 데이터 출처 표시 | **미정** | 앱 | 출처·라이선스 표시 | 뜻은 Wiktionary(CC BY-SA 3.0), 음성은 파일마다 다름 |
| 목소리 이름 미지정 시 Google 이 고르는 종류 | **미확인** | — | 단가 확인 | 키를 넣고 한 번 호출 후 결제 콘솔 확인 |

## 9. 로그인 / 사용자별 기록

| 항목 | 현재 | 위치 | 필요한 판단 | 결정에 필요한 정보 |
|---|---|---|---|---|
| 토큰 유효 시간 `JWT_EXPIRE_MINUTES` | **임시값** 7일, 갱신 토큰 없음 | `config.py` | 시간, 갱신 토큰 구현 여부 | 보안·편의 정책 |
| 실제 구글 로그인 확인 | **미확인** (가짜 검증기·테스트 서명 토큰만) | — | — | 클라이언트 ID 발급 후 앱에서 받은 실제 id_token 으로 `POST /auth/login` |
| 회원 탈퇴 `DELETE /me` | **구현됨**: 계정·문장·평가 기록 즉시 삭제 (복구 기간 없음) | `app/services/account.py` | 바로 지울지, 일정 기간 보관 후 지울지 | 개인정보 처리 방침 |
| `/evaluate` 와 내 문장(`sentence_id`) 연결 | **없음** | `app/services/pipeline.py` | 문장별 기록·진척도가 필요한지 | 앱 기획 |
| 자주 틀리는 소리 집계 `WEAK_PHONEME_WINDOW` / `WEAK_PHONEME_MIN_COUNT` | **임시값** 최근 100개 / 3회 | `config.py` | 기준값 | 실제 사용 데이터 (오류 판정 자체가 임시라 결과도 임시) |

## 10. 앱 팀 / 운영

| 항목 | 현재 | 위치 | 필요한 판단 | 결정에 필요한 정보 |
|---|---|---|---|---|
| 운영 CORS `CORS_ORIGINS` | **임시값** `["*"]` | `config.py` | 허용 origin | 배포 도메인 |
| Docker MySQL 비밀번호 | `.env.example` 의 시연용 값 | `.env` | 운영 값 | 운영 환경 |
| mock 개발용 입력 `mock_transcript` / `mock_substitutions` | 유지 (mock 일 때만, 앱 문서·Swagger 비노출). `/game/speak` 도 `mock_transcript` 를 읽는다(들린 단어) | `app/api/evaluate.py`, `app/api/game.py`, README 8절 | 실제 모델 연결 후 남길지 | 테스트·시연 필요성 |
| 단계별 처리 시간 응답 노출 | 서버 로그에만 (`meta` 는 전체 `latency_ms`) | `app/services/pipeline.py` | `meta` 에 추가할지(스키마 변경) | 앱 요구 |

## 11. 데이터

| 항목 | 현재 | 위치 | 필요한 판단 | 결정에 필요한 정보 |
|---|---|---|---|---|
| 실제 발화 샘플 | **없음** (합성 신호 `demo_voiced.wav`, `tone_440hz_1s.wav` 와 생성용 SAPI 스크립트만) | `data/samples/` | 녹음 계획 | 원어민·한국인 학습자, 정상·오류 발음. 위 임시값 대부분이 이 녹음으로 확정된다 |

## 12. 최소대립쌍 말하기 게임 (`POST /game/speak`)

| 항목 | 현재 | 위치 | 필요한 판단 | 결정에 필요한 정보 |
|---|---|---|---|---|
| 같은 길이 쌍(ship/sheep) 판정 기준 `MINIMAL_PAIR_MIN_GOP_DIFF` | **임시값** 15점 (근거 없음, 2026-11-28 추가). 두 단어의 '다른 위치 음소' GOP 점수(0~100) 평균 차이가 이보다 작으면 `unclear` | `config.py`, `app/services/minimal_pair.py` | 기준값 | 쌍마다 양쪽 단어를 또렷하게 말한 녹음 + 애매하게 말한 녹음의 두 점수 차이 분포. mock 에서는 ship↔sheep 차이 약 59점 |
| 다른 길이 쌍(card/car) 판정 기준 `MINIMAL_PAIR_MIN_CONFIDENCE_DIFF` | **임시값** 0.5점 (근거 없음, 2026-11-28 추가). 정렬 신뢰도를 GOP 환산 규칙으로 0~100 으로 바꾼 점수의 차이 | `config.py`, `app/services/minimal_pair.py` | 기준값. 방식 자체를 바꿀지 (예: 긴 단어의 끝 자음 GOP 만 보기) | 공통 음소 프레임이 섞여 차이가 작고, **짧은 단어로 들렸을 때 특히 작다**(mock: car 로 말함 → 차이 약 1점, card 로 말함 → 약 14점). 끝 자음 유무 쌍 실제 녹음으로 분포 확인 |
| 게임 단어 하나의 재녹음 판정 | 정렬 불가 → `too_short`, 두 단어 모두 정렬 신뢰도가 `MIN_ALIGN_CONFIDENCE`(mock 은 `MOCK_MIN_ALIGN_CONFIDENCE`) 미만 → `text_mismatch`. 초/음소 길이 검사(`too_slow`)는 하지 않음 | `app/services/minimal_pair.py` | 이 규칙을 유지할지 | 다른 단어를 말한 녹음, 아주 길게 끈 녹음 |
