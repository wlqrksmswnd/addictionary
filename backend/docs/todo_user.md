# TODO(USER) 목록

사용자(팀)가 결정해야 하는 값과 항목을 모은 문서. 코드의 `TODO(USER)` 주석과 단계별 보고에서 나온 미결 사항을 함께 정리한다.
값을 확정하면 해당 위치를 수정하고 이 문서에서 항목을 지우거나 "확정"으로 옮긴다.

- **임시값**: 동작하도록 넣어 둔 값. 근거 없이 정한 출발점이므로 반드시 다시 정해야 한다.
- **미정**: 값이 비어 있거나(`null`/`None`) 기능이 아직 없다.

최종 갱신: 2026-11-25 (3단계 완료 시점)

---

## 1. 모델 / 학습 팀과 맞출 것

| 항목 | 현재 | 위치 | 확정에 필요한 것 |
|---|---|---|---|
| 멜 세부값: `MEL_N_FFT`(400), `MEL_CENTER`(True), `MEL_F_MIN`(0), `MEL_F_MAX`(None), `MEL_LOG_EPS`(1e-6), `MEL_NORM_EPS`(1e-5), 윈도우 함수(hann) | **임시값** (torchaudio 기본값) | `app/core/config.py`, `app/core/constants.py` | 학습 팀(Colab) 전처리 코드의 실제 값. 특히 `MEL_CENTER`는 프레임 수 T를 바꾸므로 다르면 정렬 시각이 틀어진다 |
| torch 버전 `torch==2.11.0` | **임시값** (torchaudio 2.11이 마지막 릴리스라 맞춤) | `pyproject.toml`, `Dockerfile` | 학습 팀의 torch 버전, 체크포인트 로딩 호환 확인 |
| `MODEL_BACKEND=public` 어댑터 | **미정** (`NotImplementedError`) | `app/models/factory.py` | 사용할 공개 사전학습 음소 인식 모델 선정 (출력이 ARPAbet 39 + blank 와 맞는지) |
| `MODEL_BACKEND=custom` 어댑터 | **미정** (`NotImplementedError`) | `app/models/factory.py` | 학습 팀 체크포인트 형식(파일 포맷, 로딩 방식, 입력 정규화 위치) |

## 2. 점수 / GOP

| 항목 | 현재 | 위치 | 확정에 필요한 것 |
|---|---|---|---|
| GOP 0~100 환산: `GOP_SCORE_FLOOR`(이 GOP 이하 0점) | **임시값** -5.0 | `app/core/config.py` | 실제 모델 출력의 GOP 분포 (정상 발음 / 오류 발음 녹음 각각). Mock 은 확률이 0.9/0.0026 으로 딱 잘려 있어 실제 분포를 대표하지 못한다 |
| GOP 0~100 환산: `GOP_SCORE_CEIL`(이 GOP 이상 100점) | **임시값** 0.0 | `app/core/config.py` | 위와 같음 |
| 단어 점수 집계 `WORD_SCORE_AGG` | **임시값** mean | `app/core/config.py` | 실제 녹음으로 mean / min 중 사람 평가와 더 잘 맞는 쪽 비교 |
| 단어 `error_prob` | **임시 계산** `1 − 단어 점수 / 100` | `app/services/scoring.py` (`build_words`) | 점수 보정 단계(7단계)의 보정 모델 또는 수식. 지금 값은 확률이 아니라 점수를 뒤집은 것일 뿐이다 |
| 문장 점수 `sentence.score` | **미정** (아직 계산 안 함, 가짜 응답만 있음) | — | 점수 보정 단계에서 결정 (단어 점수 집계 방식, 억양 반영 여부) |
| 음소 오류 판정 GOP 기준 `gop.error_threshold` | **미정** (`null`) | `configs/thresholds.yaml` | 오류 판별 단계(다음 단계) + 실제 모델의 GOP 분포 |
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

| 항목 | 현재 | 위치 | 확정에 필요한 것 |
|---|---|---|---|
| TTS 기준일 때 억양 점수를 총점에 반영할지 | **미정** | `configs/thresholds.yaml` | 기획 결정 |
| 총점에서 억양 점수 비중 | **미정** | `configs/thresholds.yaml` | 기획 결정 + 실제 사용자 평가 |
| 억양 곡선 샘플 간격, 정규화 방식(Hz / 반음) | **미정** | `docs/api_schema.md` | 억양 단계 구현 + 앱 그래프 요구사항 |

## 7. 앱 팀 / 기획 / 운영

| 항목 | 현재 | 위치 | 확정에 필요한 것 |
|---|---|---|---|
| 단어 하이라이트 기준 `error_prob` | **미정** | `configs/thresholds.yaml` | 앱 팀 협의 (단, `error_prob` 자체가 아직 임시 계산 — 2절 참고) |
| 운영 CORS 허용 origin `CORS_ORIGINS` | **임시값** `["*"]` (개발용) | `app/core/config.py` | 배포 도메인 |
| 로그인 방식, `users` 인증 식별자 컬럼 | **미정** | `app/db/models.py` | 로그인 방식(이메일/소셜/기기 ID) 결정. 결정 후 `/evaluate` 평가 기록 저장 연결 |

## 8. 데이터

| 항목 | 현재 | 위치 | 확정에 필요한 것 |
|---|---|---|---|
| 교정 팁 문구 | **초안** (혼동 음소쌍 10개 + 탈락/삽입) | `data/corrections.json` | 영어 교육 담당자 검수 |
| 실제 발화 샘플 | **없음** (합성 사인파만 있음) | `data/samples/` | 정답 발음 / 한국인 오류 발음 녹음. 위 임시값 대부분이 이 녹음과 실제 모델 출력으로 확정된다 |
