# 음소 인식 모델 체크포인트 규약 (모델 담당자용)

백엔드가 학습된 모델을 그대로 불러다 쓰기 위한 입출력 약속이다. 이 규약을 지키면 백엔드 코드 수정 없이
`.env` 설정만으로 모델을 교체할 수 있다 (`MODEL_BACKEND=custom`).

> 상태: 초안 v2 (2026-11-27). **"확인 필요"로 표시한 입력 전처리 값은 학습 코드와 반드시 맞춰 주세요.**
> 학습 때와 다른 전처리로 추론하면 모델이 정상이어도 결과가 크게 나빠진다.

---

## 1. 한눈에 보기

| 항목 | 규약 |
|---|---|
| 입력 | 로그 멜 스펙트로그램 `float32` 텐서 **`[1, T, 80]`** (배치 1) **또는** 원본 파형 `[1, N]` (2-1절, wav2vec2 등) |
| 출력 | 음소 **로그확률**(`log_softmax`) **`[1, T // 2, 40]`** (또는 `[T // 2, 40]`) |
| 프레임 간격 | 입력 10ms, 출력 **20ms** (입력 2프레임당 출력 1프레임) |
| 클래스 | **40개 = blank(0) + ARPAbet 39개(1~39)**, 순서 고정 (3절) |
| 학습 방식 | CTC (blank = 0번) |
| 파일 형식 | **TorchScript 권장** (`torch.jit.save`), 또는 state_dict + 모델 클래스 코드 (5절) |

---

## 2. 입력 전처리 (백엔드가 하는 일)

백엔드는 녹음을 아래 순서로 바꿔 모델에 넣는다 (`app/services/audio.py`, `app/services/features.py`).

1. FFmpeg 로 **16kHz, 모노**, 16-bit PCM WAV 변환 → `float32` 파형 (범위 −1 ~ 1)
2. WebRTC VAD 로 앞뒤 무음 제거 (앞뒤 0.1초 여유를 남김)
3. 로그 멜 스펙트로그램 → 발화 단위 정규화

| 설정 | 값 | 비고 |
|---|---|---|
| sample rate | 16000 Hz | 고정 |
| window length | 400 샘플 (25ms) | 고정 |
| hop length | 160 샘플 (10ms) | 고정 |
| mel bins | 80 | 고정 |
| n_fft | 400 | **확인 필요** |
| window 함수 | Hann (`torch.hann_window`) | **확인 필요** |
| center (앞뒤 패딩) | `True` (reflect 패딩) → `T = 1 + N // 160` | **확인 필요** — `False` 면 `T = 1 + (N − 400) // 160` |
| power | 2.0 (파워 스펙트럼) | **확인 필요** |
| f_min / f_max | 0 Hz / 8000 Hz (= sample_rate / 2) | **확인 필요** |
| mel 스케일 / 정규화 | torchaudio 기본값 (`htk`, norm 없음) | **확인 필요** |
| 로그 | `log(mel + 1e-6)` | **확인 필요** (자연로그) |
| 발화 단위 정규화 | mel bin 별로 시간축 평균을 빼고 표준편차로 나눔: `(x − mean) / (std + 1e-5)`, `std` 는 모분산(`unbiased=False`) | **확인 필요** |

백엔드 코드와 똑같이 만드는 방법 (학습 코드에서 그대로 써도 된다):

```python
import torch, torchaudio

mel_fn = torchaudio.transforms.MelSpectrogram(
    sample_rate=16000, n_fft=400, win_length=400, hop_length=160, n_mels=80,
    f_min=0.0, f_max=None, center=True, power=2.0, window_fn=torch.hann_window,
)

def features(waveform: torch.Tensor) -> torch.Tensor:      # waveform: [N] float32, 16kHz 모노
    x = torch.log(mel_fn(waveform) + 1e-6).T                 # [T, 80]
    mean = x.mean(dim=0, keepdim=True)
    std = x.std(dim=0, unbiased=False, keepdim=True)
    return (x - mean) / (std + 1e-5)                         # [T, 80] → 모델에는 [1, T, 80]
```

학습 코드의 값이 위와 다르면 **어느 쪽을 바꿀지 백엔드 담당자와 정해 주세요.** 백엔드 쪽은 `.env` 의 `MEL_N_FFT`,
`MEL_CENTER`, `MEL_F_MIN`, `MEL_F_MAX`, `MEL_LOG_EPS`, `MEL_NORM_EPS` 로 바꿀 수 있다
(window 길이·hop·mel bin 수는 고정).

### 2-1. 원본 파형 입력 (wav2vec2 등)

멜을 쓰지 않고 파형을 직접 받는 모델(학습 팀 `phoneme_training/export.py` 의 wav2vec2-base + CTC)도 쓸 수 있다.

| 항목 | 규약 |
|---|---|
| 입력 | `float32` 파형 **`[1, N]`**: 16kHz 모노, 범위 −1 ~ 1, 위 1·2단계(FFmpeg 변환 + VAD 무음 제거)까지 한 것 |
| 정규화 | **모델 안에서** 한다 (백엔드는 파형을 그대로 넣는다). export.py 는 발화 단위 평균 0·분산 1 |
| 출력 | 멜 모델과 같다: `[1, T // 2, 40]` log_softmax. **T 는 같은 파형으로 백엔드가 만든 멜의 프레임 수** — `MEL_CENTER=True` 면 `T = 1 + N // 160`, `False` 면 `T = 1 + (N − 400) // 160` |
| 판별 | 체크포인트 옆 `export_info.json` 의 `"input_type": "waveform"` (권장), 없으면 `"input"` 설명의 첫 단어 `waveform…`. 또는 `.env` 의 `CUSTOM_MODEL_INPUT=waveform` |

`export_info.json` 에 아래 값이 있으면 백엔드가 로드할 때 함께 검사한다 (다르면 로드 실패 + 이유를 로그에):
- `classes`: 3절 음소 순서와 같아야 한다 (체크포인트 옆 **`vocab.json`**(음소 40개 리스트)도 같은 순서인지 검사)
- `mel_center`: 백엔드 `MEL_CENTER` 와 같아야 한다 (출력 프레임 수 공식이 바뀌므로)
- `sample_rate`: 16000

전달 방법: export 폴더(`phoneme_model.pt`, `export_info.json`, `vocab.json`, `verify_report.json`)를 **통째로** 두고
`MODEL_CHECKPOINT_PATH` 로 `phoneme_model.pt` 를 가리킨다.
음소 순서가 다르면 서버 시작 시 모델을 미리 로드하는 단계에서 바로 실패한다 (서버는 떠서 `/health` 의
`model_status` 가 `"error"`, 원인은 서버 로그, `/evaluate` 는 503). 순서가 틀린 모델로 엉뚱하게 채점하지 않기 위해서다.

실제 모델 예 (2026-11-27, wav2vec2-base + CTC, stage2_aihub best): 백엔드 torch 2.11 에서 로드 0.6초 + 자체 시험
1.4초, CPU 추론 2초 음성 약 0.35초. 내보낸 쪽 torch 는 2.15 였지만 TorchScript 로드에 문제 없었다.

---

## 3. 음소 집합 (출력 클래스 순서)

ARPAbet 39개, **강세 숫자 없음** (CMUdict 의 `AH0`, `AH1` → `AH`). 인덱스 0 은 CTC blank.

| 인덱스 | 음소 | 인덱스 | 음소 | 인덱스 | 음소 | 인덱스 | 음소 |
|---|---|---|---|---|---|---|---|
| 0 | **blank** | 10 | DH | 20 | K | 30 | SH |
| 1 | AA | 11 | EH | 21 | L | 31 | T |
| 2 | AE | 12 | ER | 22 | M | 32 | TH |
| 3 | AH | 13 | EY | 23 | N | 33 | UH |
| 4 | AO | 14 | F | 24 | NG | 34 | UW |
| 5 | AW | 15 | G | 25 | OW | 35 | V |
| 6 | AY | 16 | HH | 26 | OY | 36 | W |
| 7 | B | 17 | IH | 27 | P | 37 | Y |
| 8 | CH | 18 | IY | 28 | R | 38 | Z |
| 9 | D | 19 | JH | 29 | S | 39 | ZH |

코드로: `app/core/constants.py` 의 `PHONEMES` (`("<blank>", "AA", "AE", ..., "ZH")`).

정답 음소열은 백엔드가 g2p_en(CMUdict + 예측) 으로 만든다. **학습 데이터의 음소 표기도 같은 39개 기준이어야 한다**
(TIMIT 61개 음소 등을 쓰면 39개로 접어서 학습).

---

## 4. 출력

- `forward(mel)` (파형 모델은 `forward(waveform)`) 의 결과가 **`[1, T', 40]`** (또는 `[T', 40]`) 텐서. 튜플을 돌려주면 **첫 번째 값**을 출력으로 본다.
- **`T' = T // 2`** — 입력 멜 프레임 수의 절반(내림). 예: `T = 201` → `T' = 100`. 합성곱 stride 2 등으로 맞춘다.
  패딩 때문에 1프레임 차이가 나도 규약 위반으로 처리한다.
- 마지막에 **`log_softmax(dim=-1)`** 를 적용한 로그확률. (logits 를 내면 거부된다)
- NaN·Inf 가 없어야 한다.

백엔드는 모델을 불러온 직후 길이 200 프레임짜리 0 입력(파형 모델은 31840·31999 샘플짜리 0 파형)으로 돌려 위 조건을 검사한다. 어긋나면 서버 로그에
무엇이 틀렸는지 나오고 `/evaluate` 는 503 이 된다.

---

## 5. 파일 형식과 전달 방법

### 방법 A — TorchScript (권장)

모델 코드 없이 파일 하나로 불러올 수 있다.

```python
model.eval()
scripted = torch.jit.script(model)          # script 가 안 되면 trace: torch.jit.trace(model, torch.zeros(1, 200, 80))
scripted.save("phoneme_model.pt")
```

백엔드 설정:
```
MODEL_BACKEND=custom
MODEL_CHECKPOINT_PATH=checkpoints/phoneme_model.pt
```

### 방법 B — state_dict + 모델 클래스

```python
torch.save(model.state_dict(), "phoneme_model.pt")           # 또는 {"state_dict": ..., "epoch": ...}
```

함께 전달할 것: 모델 클래스가 들어 있는 **파이썬 파일**, 클래스 이름, **생성자 인자**(hidden 크기 등).
DataParallel 로 저장해 키 앞에 붙은 `module.` 은 백엔드가 지운다.

백엔드 설정:
```
MODEL_BACKEND=custom
MODEL_CHECKPOINT_PATH=checkpoints/phoneme_model.pt
CUSTOM_MODEL_CLASS=models.phoneme_net:PhonemeNet
CUSTOM_MODEL_KWARGS={"hidden": 256, "layers": 4}
```

### 공통

- 체크포인트 파일은 저장소에 커밋하지 않는다 (`.gitignore`: `*.pt`, `*.pth`, `*.ckpt`, `checkpoints/`). 공유 드라이브 등으로 전달.
- CPU 에서도 돌아가야 한다 (`map_location="cpu"` 로 로드한 뒤 장치는 백엔드가 고른다: `MODEL_DEVICE=auto|cpu|cuda`).
- PyTorch 버전: 백엔드는 **torch 2.11.0** (torchaudio 2.11 고정 때문). Colab 버전과 크게 다르면 알려 주세요.

---

## 6. 전달 전 확인 방법

백엔드 저장소에서:

```bash
MODEL_BACKEND=custom MODEL_CHECKPOINT_PATH=... python -m scripts.check_model
```

출력 shape 검사, 음소별 평균 확률, 정렬 신뢰도·GOP 분포가 `configs/thresholds_report.md` 에 저장된다.
'맞는 문장'의 정렬 신뢰도가 '다른 문장'보다 확실히 높으면 정상이다.

---

## 7. 변경 이력

| 버전 | 날짜 | 내용 |
|---|---|---|
| v1 | 2026-11-26 | 초안 |
| v2 | 2026-11-27 | 원본 파형 입력(2-1절) 추가: `export_info.json` 으로 입력 종류 판별, classes·mel_center·sample_rate 검사, `vocab.json` 음소 순서 검사. 멜 규약·음소 표는 그대로 |
