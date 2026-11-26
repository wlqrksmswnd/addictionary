# TODO(USER) 목록

사용자(팀)가 결정해야 하는 값과 항목을 모은 문서. 코드의 `TODO(USER)` 주석과 단계별 보고에서 나온 미결 사항을 함께 정리한다.
값을 확정하면 해당 위치를 수정하고 이 문서에서 항목을 지우거나 "확정"으로 옮긴다.

- **임시값**: 동작하도록 넣어 둔 값. 근거 없이 정한 출발점이므로 반드시 다시 정해야 한다.
- **미정**: 값이 비어 있거나(`null`/`None`) 기능이 아직 없다.

최종 갱신: 2026-11-26 (9단계 완료 시점)

> ### ⚠ 8단계에서 공개 모델(실제 CTC 모델)로 확인한 결과 — **임계값 재검토 필요**
>
> `configs/thresholds_report.md` (public 모델 + Windows SAPI 합성 음성 6개, 참고값):
> - **`MIN_ALIGN_CONFIDENCE`(-3.0)로는 다른 문장을 하나도 걸러내지 못한다(6/6 통과).** 맞는 문장 -0.14 ~ -0.19, 다른 문장 -0.78 ~ -2.32 로
>   두 분포는 겹치지 않고 그 사이(약 -0.5)에 기준을 두면 구분된다. Mock 은 blank 가 거의 없지만 실제 CTC 모델은 프레임의 약 79%가 blank 라
>   다른 문장이어도 blank 구간 비용이 거의 없어 신뢰도가 높게 나온다. (실제 `/evaluate` 에서도 다른 문장이 `retry` 대신 5.7점 `ok` 로 나옴)
>   → 실제 녹음으로 다시 측정해 확정할 것. 신뢰도를 blank 를 뺀 음소 프레임만으로 계산하는 방법도 검토할 만하다.
> - 맞게 읽은 음성의 GOP 는 거의 모두 0(최소 -0.66) → 지금 GOP 환산(-5~0)에서 전부 100점. 오류 발음 녹음의 GOP 분포가 있어야 기준을 정할 수 있다.
> - blank 평균 확률 0.79 → Mock 기준으로 정한 오류 판별 값(`INSERTION_MIN_PROB` 등)은 다시 볼 것.
> - 공개 모델은 "walk" 의 모음을 AA 로 듣는다(CMUdict 는 AO) → AO 가 실제보다 낮게 평가될 수 있다.

> ### ⚠ (3~7단계) Mock 으로만 검증된 규칙 — 실제 모델로 다시 확인할 것
>
> 3~4단계의 정렬·GOP·재녹음 판정·오류 유형 판별 규칙과 모든 기준값은 **MockPhonemeModel 의 확률로만 검증**했다.
> Mock 은 정답(또는 들린) 음소에 0.9, 나머지 39개 클래스에 약 0.0026 을 주는 딱 잘린 분포이고, blank 가 거의 없다.
> 실제 CTC 모델은 대부분 프레임에서 blank 가 우세하고(peaky), 혼동 음소끼리 확률이 나뉘며, 경계가 흐리다. 따라서:
>
> - 아래 **임시값** 대부분이 실제 출력에서는 맞지 않을 가능성이 높다 (특히 GOP 환산, 치환/탈락/삽입 기준, 정렬 신뢰도).
> - 판단 규칙 자체도 다시 확인해야 한다: 목록 밖 음소는 `error_type` null(탈락으로 단정하지 않음), 이웃 모음은 삽입에서 제외,
>   치환+탈락 겹침 처리, 정확한 동점은 blank 로 정렬, 삽입 위치(앞 단어에 붙임 / 문장 맨 앞은 첫 단어에 붙임).
> - 확인 방법: 실제 모델로 정상 / 혼동(TH-S, R-L 등) / 어말 탈락 / 모음 삽입 / 다른 문장 녹음을 평가하고,
>   음소별 확률·GOP·판정 결과를 사람 판단과 비교한다(`scripts/demo_alignment.py` 와 같은 표를 실제 출력으로 만든다).

---

## 1. 모델 / 학습 팀과 맞출 것

| 항목 | 현재 | 위치 | 확정에 필요한 것 |
|---|---|---|---|
| 멜 세부값: `MEL_N_FFT`(400), `MEL_CENTER`(True), `MEL_F_MIN`(0), `MEL_F_MAX`(None), `MEL_LOG_EPS`(1e-6), `MEL_NORM_EPS`(1e-5), 윈도우 함수(hann) | **임시값** (torchaudio 기본값) | `app/core/config.py`, `app/core/constants.py` | 학습 팀(Colab) 전처리 코드의 실제 값. 특히 `MEL_CENTER`는 프레임 수 T를 바꾸므로 다르면 정렬 시각이 틀어진다 |
| torch 버전 `torch==2.11.0` | **임시값** (torchaudio 2.11이 마지막 릴리스라 맞춤) | `pyproject.toml`, `Dockerfile` | 학습 팀의 torch 버전, 체크포인트 로딩 호환 확인 |
| 공개 모델 `PUBLIC_MODEL_NAME` (public, 동작 확인용) | **임시값** `facebook/wav2vec2-lv-60-espeak-cv-ft` (어댑터 구현됨, 실제 음성으로 동작 확인) | `app/core/config.py`, `data/phoneme_map_public.json` | 확인용으로 이 모델을 계속 쓸지 결정. 바꾸면 그 모델의 음소 표기에 맞게 매핑 표를 다시 만들어야 한다 |
| 학습 팀 체크포인트 (custom) | 어댑터 구현됨, **체크포인트 없음** | `app/models/custom.py`, `docs/model_contract.md` | 학습 팀에 `docs/model_contract.md` 전달 → 체크포인트(TorchScript 권장) 받기 → `python -m scripts.check_model --backend custom` 으로 확인 |

## 2. 점수 / GOP

| 항목 | 현재 | 위치 | 확정에 필요한 것 |
|---|---|---|---|
| GOP 0~100 환산: `GOP_SCORE_FLOOR`(이 GOP 이하 0점) | **임시값** -5.0 | `app/core/config.py` | 실제 모델 출력의 GOP 분포 (정상 발음 / 오류 발음 녹음 각각). Mock 은 확률이 0.9/0.0026 으로 딱 잘려 있어 실제 분포를 대표하지 못한다 |
| GOP 0~100 환산: `GOP_SCORE_CEIL`(이 GOP 이상 100점) | **임시값** 0.0 | `app/core/config.py` | 위와 같음 |
| 단어 점수 집계 `WORD_SCORE_AGG` | **임시값** mean | `app/core/config.py` | 실제 녹음으로 mean / min 중 사람 평가와 더 잘 맞는 쪽 비교 |
| 단어 `error_prob` | **임시 계산** `1 − 단어 점수 / 100` | `app/services/scoring.py` (`build_words`) | 점수 보정 단계(7단계)의 보정 모델 또는 수식. 지금 값은 확률이 아니라 점수를 뒤집은 것일 뿐이다 |
| 문장 점수 가중치 `SENTENCE_SCORE_W_MEAN` / `SENTENCE_SCORE_W_MIN` (음소 점수 평균·최솟값) | **임시값** 0.7 / 0.3 | `app/core/config.py` | 사람이 매긴 문장 점수와 비교(실제 모델 + 녹음 필요). 최솟값 비중이 크면 한 음소 실수에 민감해진다 |
| 문장 점수에서 억양 비중 `INTONATION_WEIGHT` (native 기준일 때만) | **임시값** 0.2 | `app/core/config.py` | 기획 결정 + 사용자 평가 |
| 학습된 점수 보정 모델 (`CALIBRATOR_BACKEND=model`) | **미정** (미구현 → 503) | `app/models/factory.py` | 보정 모델 학습 후 `ScoreCalibrator` 어댑터 구현 (`score_source='calibration_model'`) |
| GOP 의 프레임별 최대에서 blank 제외 `GOP_EXCLUDE_BLANK` | 확정 (True 유지) | `app/core/config.py` | — |

## 3. 재녹음 판정

| 항목 | 현재 | 위치 | 확정에 필요한 것 |
|---|---|---|---|
| 정렬 신뢰도 하한 `MIN_ALIGN_CONFIDENCE` → `text_mismatch` | **임시값** -3.0 | `app/core/config.py` | 실제 모델로 "정답 문장 읽기 / 다른 문장 읽기 / 웅얼거림" 녹음의 신뢰도 분포 |
| 초/음소 하한 `MIN_SEC_PER_PHONEME` → `too_short` | **임시값** 0.03 | `app/core/config.py` | 실제 녹음(문장을 중간까지만 읽음)의 초/음소 분포. 보통 말하기는 약 0.08~0.12 |
| 초/음소 상한 `MAX_SEC_PER_PHONEME` → `too_slow` | **임시값** 0.5 | `app/core/config.py` | 실제 녹음(아주 느리게 / 중간에 오래 멈춤)의 초/음소 분포 |
| 최소 발화 길이 `AUDIO_MIN_SEC` | **임시값** 0.3초 | `app/core/config.py` | 0.3초 유지 또는 1초로 변경 결정 (짧은 단어 연습을 허용할지) |
| 최대 녹음 길이 `AUDIO_MAX_SEC` | **임시값** 30초 | `app/core/config.py` | 연습 문장 최대 길이, 서버 처리 시간 측정 |
| `too_noisy` 판정 SNR 기준 `retry.min_snr_db` | **미정** (`null`, 판정 미구현) | `configs/thresholds.yaml` | 실제 소음 환경 녹음의 SNR 분포 |
| `clipping` 판정 비율 `retry.max_clipping_ratio` | **미정** (`null`, 판정 미구현) | `configs/thresholds.yaml` | 실제 녹음의 클리핑 비율 분포 |
| 재녹음 사유 코드 `too_slow`, `text_mismatch` 와 안내 문구 | 코드 확정, **문구는 임시** | `docs/api_schema.md` | 앱 팀과 안내 문구 확정 |

## 3-1. 오류 유형 판별

| 항목 | 현재 | 위치 | 확정에 필요한 것 |
|---|---|---|---|
| 치환 기준 `SUBSTITUTION_MIN_PROB_DIFF` (후보 확률 − 정답 확률) | **임시값** 0.2 | `app/core/config.py` | 실제 모델로 혼동 음소쌍(TH/S, R/L 등) 녹음과 정상 녹음의 확률 차이 분포. 너무 낮으면 정상 발음을 오류로, 너무 높으면 오류를 놓친다 |
| 탈락 최대 길이 `DELETION_MAX_SEC` | **임시값** 0.04초 (2프레임) | `app/core/config.py` | 실제 모델에서 탈락한 음소와 짧게 발음된 음소의 정렬 길이 분포 |
| 탈락 최대 확률 `DELETION_MAX_PROB` | **임시값** 0.3 | `app/core/config.py` | 위와 같음 |
| 탈락 판정 범위 `DELETION_SCOPE` | **임시값** consonant (자음 전체) | `app/core/config.py` | 단어 끝 자음만 볼지(`word_final_consonant`) 결정. 단어 중간 탈락 오판이 많으면 좁힌다 |
| 삽입 최소 확률 `INSERTION_MIN_PROB` | **임시값** 0.5 | `app/core/config.py` | 실제 모델에서 '으' 삽입 녹음의 모음 확률 분포 (실제 CTC 모델은 blank 가 강해 낮출 필요가 있을 수 있음) |
| 삽입 최소 길이 `INSERTION_MIN_SEC` | **임시값** 0.06초 (3프레임) | `app/core/config.py` | 위와 같음 |
| 삽입 감점 `INSERTION_PENALTY` (삽입 1개당 단어 점수 감점) | **임시값** 10점 (설정 범위 1~100) | `app/core/config.py` | 사람 평가와 비교해 삽입 1개가 단어 점수에 주는 영향 결정. 1점 미만은 반올림으로 100점이 될 수 있어 막아 둠 |
| 낮은 점수 안내 기준 `LOW_SCORE_TIP_THRESHOLD` | **임시값** 50점 | `app/core/config.py` | 실제 모델에서 GOP 환산 기준(2절)이 정해진 뒤, 사용자가 '틀렸다'고 느끼는 점수대 확인 |
| 낮은 점수 일반 안내 문구 `low_score.general` | **초안** | `data/corrections.json` | 영어 교육 담당자 검수. 음소별 문구가 필요하면 `low_score.by_phoneme` 에 추가 |
| 혼동 후보 목록 | **초안** (요청 기본 목록 + DH→D/Z, ZH→JH 추가) | `data/confusions.json` | 영어 교육 담당자 검토. 실제 사용자 오류 통계가 쌓이면 보강 |
| 교정 문구 | **초안** ('검토 필요' 표시) — 치환 17개(혼동 후보 23쌍 중 S·D·T→TH, P→F, B→V, ZH→JH 6쌍은 문구 없음 → tip null), 어말 탈락 4개(T/D/K/P), 삽입 3개(AH/UH/IH) | `data/corrections.json` | 영어 교육 담당자 검수. 검수 후 파일 상단 `_상태`를 '검토 완료'로 변경 |
| 단어 중간 탈락 문구 `deletion.other` | **미정** (비어 있음 → tip null) | `data/corrections.json` | 필요한 음소별 문구 작성 |

## 4. 음성 전처리 / VAD

| 항목 | 현재 | 위치 | 확정에 필요한 것 |
|---|---|---|---|
| `VAD_AGGRESSIVENESS` | **임시값** 2 | `app/core/config.py` | 실제 녹음(한국인 학습자, 폰 마이크, 조용한/시끄러운 환경)으로 앞뒤 자르기 결과 확인 |
| `VAD_MIN_SPEECH_FRAMES` | **임시값** 3 | `app/core/config.py` | 위와 같음 (잡음 튐 무시 vs 짧은 단어 보존) |
| `VAD_PADDING_SEC` | **임시값** 0.1초 | `app/core/config.py` | 위와 같음 (첫/끝 자음이 잘리지 않는지) |
| `ENERGY_VAD_THRESHOLD_DBFS` (webrtcvad 없을 때 대체) | **임시값** -40 dBFS | `app/core/config.py` | 실제 녹음의 무음/발화 RMS 분포 |
| 지원 형식 `ALLOWED_AUDIO_FORMATS` | **임시값** wav, m4a, webm, mp3 | `app/core/config.py` | 앱 녹음 형식 확인. iOS 기본 caf, Android 3gp 를 받을지 |
| 업로드 최대 크기 `MAX_UPLOAD_BYTES` | **미정** (제한 없음) | `app/core/config.py` | 최대 녹음 길이·형식 확정 후 계산 |

## 5. G2P

| 항목 | 현재 | 위치 | 확정에 필요한 것 |
|---|---|---|---|
| 동형이의어 처리 | g2p_en 그대로 (부정확: "I live here" → L AY V, "I will read" → R EH D) | `app/services/g2p.py` | 연습 문장 목록. 문장별 정답 발음을 직접 지정하는 방식을 쓸지 결정 |

## 6. 억양

> 억양 비교도 **합성 음성(지정한 F0 곡선을 따르는 하모닉 신호)으로만 검증**했다. 실제 사람 목소리는 pyin 오차·떨림·
> 자연스러운 변동이 있어 같은 억양끼리도 거리가 더 크다. 원어민/학습자 녹음으로 다시 확인할 것.

| 항목 | 현재 | 위치 | 확정에 필요한 것 |
|---|---|---|---|
| 점수 환산 `INTONATION_DIST_BEST` (스텝당 평균 반음 차이 → 100점) | **임시값** 0.2 | `app/core/config.py` | **원어민 음성끼리** 비교한 거리 분포(같은 문장을 여러 원어민이 읽은 녹음). 합성 음성 기준으로는 같은 억양 변형 ≤ 0.04 |
| 점수 환산 `INTONATION_DIST_WORST` (→ 0점) | **임시값** 1.0 | `app/core/config.py` | 원어민 vs 억양이 확실히 다른 녹음(평서문↔의문문 등)의 거리 분포. 합성 기준 '끝 올림' ≈ 1.0, '계속 내림' ≈ 0.55 |
| DTW 방식 `INTONATION_DTW_METHOD` | **임시값** fastdtw (요청대로) | `app/core/config.py` | 실제 음성에서 두 방식의 점수 분리도 비교. 합성 음성에서는 band 가 다른 억양을 더 잘 구분했고(과도한 시간 늘이기 방지) 이 환경에서 13~19배 빨랐다 (README 벤치 표) |
| `INTONATION_DTW_BAND` (band 반폭) | **임시값** 30프레임(0.3초) | `app/core/config.py` | 실제 음성의 지역적 말 속도 변화 폭 |
| 최소 유성음 길이 `PITCH_MIN_VOICED_SEC` | **임시값** 0.3초 | `app/core/config.py` | 짧은 문장(한두 단어)에서 억양 점수를 낼지 결정 |
| 무성음 처리 `PITCH_UNVOICED` | interpolate (기본) | `app/core/config.py` | 실제 음성에서 interpolate / drop 결과 비교 |
| TTS 기준일 때 억양 점수를 총점에 반영할지 | 확정: 반영 안 함 (`tts` → `counts_toward_total=false`) | `app/services/intonation.py` | — |
| 억양 사유 코드(`too_short`, `no_voiced`)를 응답에 노출할지 | **미정** (지금은 `intonation`=null 만) | `docs/api_schema.md` | 앱에서 "억양을 평가할 수 없었어요" 이유를 보여줄지 앱 팀과 협의 |
| fastdtw C 확장 | **미설치** (순수 Python) | — | 배포 환경에서 C 확장 설치 여부 확인 후 `scripts/bench_dtw.py` 다시 실행 |
| pyin 첫 호출 지연(약 7초, numba 컴파일) | 대응 안 함 | — | API 연결 단계에서 서버 시작 시 미리 호출(warm-up) 여부 결정 |

## 6-1. 단어 사전 / TTS

> 외부 API(사전, Google TTS)는 **모킹으로만 테스트**했다. 실제 호출은 키를 넣고 직접 확인할 것
> (`python -m scripts.list_voices`, `POST /tts`, `GET /words/{단어}`).

| 항목 | 현재 | 위치 | 확정에 필요한 것 |
|---|---|---|---|
| TTS 목소리 이름 `TTS_VOICE_MALE` / `TTS_VOICE_FEMALE` | **미정** (비어 있음 → 성별만 보내 Google 기본 목소리) | `.env`, `app/core/config.py` | `scripts/list_voices.py` 로 실제 이름 확인 → 목소리 종류(Standard/WaveNet/Neural2/Chirp 3 HD …) 결정. 종류마다 무료 한도·단가가 다르다(README 표, 공식 가격표 재확인) |
| 일일 TTS 호출 상한 `TTS_DAILY_LIMIT` | **임시값** 500회/일 | `app/core/config.py` | 고른 목소리 종류의 월 무료 한도 ÷ 30 ÷ 평균 문장 길이 (README 계산 예) |
| 기본 목소리 `TTS_DEFAULT_VOICE` | **임시값** female | `app/core/config.py` | 기획 결정 |
| 문장 최대 단어 수 `MAX_SENTENCE_WORDS` | **임시값** 20 (요청 값) | `app/core/config.py` | 지금은 `/tts` 에만 적용. `/evaluate`·사용자 문장 추가에도 같은 제한을 걸지 결정 |
| 사전 404 캐시 시간 `DICTIONARY_NOT_FOUND_TTL_HOURS` | **임시값** 24시간 | `app/core/config.py` | 사전 데이터 갱신 주기 확인 |
| 사전 재시도 `DICTIONARY_MAX_RETRIES`(2), `DICTIONARY_TIMEOUT_SEC`(5초) | 기본값 | `app/core/config.py` | 실제 응답 시간·호출 제한(429) 빈도 관찰 후 조정 |
| TTS 음성 캐시 정리 정책 | **없음** (계속 쌓임) | `data/tts_cache/`, Docker `tts-cache` 볼륨 | 보관 기간 또는 최대 용량 결정 (같은 문장은 재사용되므로 문장 수에 비례해 증가) |
| 사전 데이터 출처 표시 | **미정** | 앱 | Free Dictionary 의 뜻은 Wiktionary(CC BY-SA 3.0), 음성은 파일마다 라이선스가 다르다. 앱에 출처·라이선스 표시가 필요한지 확인 |
| Google 기본 목소리(이름 미지정)가 어떤 종류인지 | **미확인** | — | 키를 넣고 이름 없이 한 번 호출해 결제 콘솔에서 종류 확인 (Standard 가 아니면 단가가 다를 수 있음) |

## 6-2. 평가 파이프라인

| 항목 | 현재 | 위치 | 확정에 필요한 것 |
|---|---|---|---|
| mock 개발용 입력 `mock_transcript` / `mock_substitutions` | 유지 (mock 일 때만 사용, 그 밖에는 무시. 앱 팀 문서·Swagger 비노출) | `app/api/evaluate.py`, README '개발' | 실제 모델 연결(8단계) 후 이 입력을 남길지(테스트용) 지울지 결정 |
| 문장 점수의 삽입 감점 방식 | **임시** — 단어별 감점의 평균(`INSERTION_PENALTY` × 삽입 수 ÷ 단어 수), 삽입이 있으면 최대 99.9 | `app/models/calibrator_formula.py` | 삽입 1개가 문장 점수에 주는 영향을 사람 평가와 비교해 결정 (지금은 긴 문장일수록 감점이 작다) |
| `/evaluate` 문장 최대 단어 수 | **제한 없음** (`/tts` 만 20단어) | `app/services/pipeline.py` | `MAX_SENTENCE_WORDS` 를 `/evaluate` 에도 적용할지 결정 (TTS 기준 음성이 20단어를 넘으면 억양만 null 이 된다) |
| 평가 기록의 사용자 `evaluations.user_id` | **비어 있음** (로그인 전) | `app/db/models.py` | 로그인 방식 확정 후 채우기 |
| pyin 첫 호출 지연 (약 7초) | 대응 안 함 — 서버 시작 후 첫 평가의 `intonation` 단계가 느림 | — | 서버 시작 시 미리 한 번 호출(warm-up)할지 결정. 로그의 `intonation=` 시간으로 확인 가능 |
| 단계별 시간 응답 노출 | 로그에만 (`meta` 에는 전체 `latency_ms` 만) | `app/services/pipeline.py` | 앱에서 단계별 시간이 필요하면 `meta` 에 추가(스키마 변경) |

## 7. 앱 팀 / 기획 / 운영

| 항목 | 현재 | 위치 | 확정에 필요한 것 |
|---|---|---|---|
| 단어 하이라이트 기준 `error_prob` | **미정** | `configs/thresholds.yaml` | 앱 팀 협의 (단, `error_prob` 자체가 아직 임시 계산 — 2절 참고) |
| 운영 CORS 허용 origin `CORS_ORIGINS` | **임시값** `["*"]` (개발용) | `app/core/config.py` | 배포 도메인 |
| 구글 클라이언트 ID `GOOGLE_CLIENT_IDS` | **미정** (비어 있음 → 로그인 503) | `.env` | Google Cloud 콘솔에서 앱 플랫폼별(Android: 패키지명+SHA-1, iOS: 번들 ID, Web) OAuth 클라이언트 ID 발급 → 모두 넣기. 앱 팀이 토큰을 받을 때 쓰는 ID 와 같아야 한다 |
| 자체 토큰 서명 키 `JWT_SECRET` | **미정** (비어 있음 → 로그인 503) | `.env` | `python -c "import secrets; print(secrets.token_urlsafe(48))"` 로 만들어 `.env` 와 운영 서버에만 넣기. 바꾸면 기존 로그인이 모두 풀린다 |
| 토큰 유효 시간 `JWT_EXPIRE_MINUTES` | **임시값** 7일, 갱신 토큰 없음 | `app/core/config.py` | 보안과 편의 사이 결정. 짧게 하려면 갱신 토큰(refresh token) 구현이 필요 |
| 실제 구글 로그인 확인 | **미확인** (테스트는 가짜 검증기 + 테스트 서명 토큰) | — | 클라이언트 ID 발급 후 앱(또는 Google OAuth Playground)에서 받은 실제 id_token 으로 `POST /auth/login` 확인 |
| 회원 탈퇴(계정·기록 삭제) API | **없음** | — | 앱 정책상 필요하면 `DELETE /me` 추가 (개인정보 처리 방침과 함께) |
| `/evaluate` 와 내 문장(`sentences.id`) 연결 | **없음** (평가 기록은 문장 텍스트만 저장) | `app/services/pipeline.py` | 문장별 기록·진척도가 필요하면 `/evaluate` 에 `sentence_id` 를 받아 `evaluations.sentence_id` 에 저장 |
| 자주 틀리는 소리 집계 범위 `WEAK_PHONEME_WINDOW` / 최소 횟수 `WEAK_PHONEME_MIN_COUNT` | **임시값** 최근 100개 / 3회 | `app/core/config.py` | 실제 사용 데이터로 조정. 지금 오류 판정 기준이 Mock 기준이라(맨 위 경고) 결과도 그만큼 임시 |

## 8. 데이터

| 항목 | 현재 | 위치 | 확정에 필요한 것 |
|---|---|---|---|
| 교정 문구 | **초안** — 3-1절 참고 | `data/corrections.json` | 영어 교육 담당자 검수 |
| 실제 발화 샘플 | **없음** (합성 사인파만 있음) | `data/samples/` | 정답 발음 / 한국인 오류 발음 녹음. 위 임시값 대부분이 이 녹음과 실제 모델 출력으로 확정된다 |
