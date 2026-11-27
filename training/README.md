# training — 영어 음소 인식 모델 학습

wav2vec2-base 미세 조정, CTC, 40 클래스 (0 = blank + ARPAbet 39). 출력은 20ms 프레임 `log_softmax`.
음소 순서는 `backend/docs/model_contract.md` 3절 표를 **실행할 때마다 직접 읽는다** (코드에 복사하지 않음).

## 파일 구조

```
training/
├─ configs/
│  ├─ stage1_librispeech.yaml   1단계: LibriSpeech train-clean-100
│  ├─ stage2_aihub.yaml         2단계: 1단계 가중치 + LibriSpeech/AI Hub(train 화자) 섞어서
│  └─ ipa_to_arpabet.json       AI Hub IPA → ARPAbet 39 변환표
├─ phoneme_training/
│  ├─ vocab.py         규약 문서 표 파싱 → Vocab (40개, 0=blank 검증)
│  ├─ g2p.py           문장 → 음소열 (CMUdict 우선, OOV 는 g2p_en 예측, 강세 숫자 제거)
│  ├─ config.py        YAML + --set a.b=값 덮어쓰기 + ${paths.x} 치환
│  ├─ data/
│  │  ├─ base.py       어댑터 인터페이스 (Sample, 매니페스트 캐시, 부분 사용 옵션, 레지스트리)
│  │  ├─ librispeech.py
│  │  ├─ aihub.py      AI Hub 라벨 파싱, 제외 규칙, 화자 단위 분할, 변환 리포트
│  │  ├─ ipa.py        IPA 토큰열 → ARPAbet (이중모음 합치기, ə r→ER 옵션, 단독 a/e/o)
│  │  ├─ mixing.py     비율 섞기, 길이 기준 배치, 학습/검증 분리 검사, collate
│  │  └─ audio.py      soundfile 로 읽기, 16kHz 리샘플, 발화 정규화
│  ├─ model.py         wav2vec2-base + CTC 출력층, CNN 동결, SpecAugment, 내보내기용 래퍼
│  ├─ train.py         학습 루프 (fp16, 그래디언트 누적, 체크포인트 최신 3개, resume, init_from)
│  ├─ evaluate.py      PER + 음소별 혼동 JSON 리포트
│  ├─ metrics.py       greedy CTC 디코딩, 편집 거리 정렬
│  ├─ checkpoint.py
│  ├─ export.py        TorchScript 내보내기 (+ 자동 규약 검사)
│  └─ verify_export.py 백엔드 출력 규약 검사 (shape, 40, T//2, log_softmax, NaN)
├─ scripts/
│  ├─ prepare_librispeech.py  Colab 복구: aria2c 백그라운드 다운로드(start) → 대기·압축 해제·확인(finish)
│  ├─ prepare_aihub.py        Colab 복구: Drive tar 복사 → 풀기 → zip 조각 오프셋순 합치기 → VL/VS 해제 → 개수 확인
│  └─ summarize_run.py        실행 폴더 → results_summary.md (평가 시점별 PER, 마지막 loss/lr, 설정)
├─ tests/                     CPU 스모크 테스트, AI Hub 변환, 스크립트 단위 테스트
└─ requirements.txt
```

## Colab 실행 순서 (셀 단위)

```python
# 1. GPU 확인 (런타임 → 런타임 유형 변경 → T4 GPU)
!nvidia-smi
```
```python
# 2. Drive 마운트 (체크포인트·캐시 저장 위치)
from google.colab import drive
drive.mount('/content/drive')
```
```python
# 3. 저장소 받기 (backend/ 의 규약 문서를 읽으므로 저장소 전체가 필요). 학습 코드는 training 브랜치
!git clone -b training <저장소 URL> /content/addictionary || git -C /content/addictionary pull
%cd /content/addictionary/training
```
```python
# 4. LibriSpeech 다운로드 시작 (백그라운드, 6.3GB + 0.7GB). 바로 끝나므로 기다리는 동안 다음 셀 진행
!apt-get -qq install -y aria2 > /dev/null
!python scripts/prepare_librispeech.py start
#    진행률: !python scripts/prepare_librispeech.py status   또는   !tail -n 2 /content/data/librispeech/*.log
```
```python
# 4-1. 그동안 패키지 설치 + AI Hub 준비 (Drive 의 VS/VL tar → /content/data/aihub/{VS,VL}, 정상 값 둘 다 11,450)
!pip install -q -r requirements.txt
!python scripts/prepare_aihub.py            # 디스크가 부족하면 --cleanup (중간 파일 삭제)
```
```python
# 4-2. 다운로드 완료까지 기다렸다가 /content/data/LibriSpeech/{train-clean-100,dev-clean,test-clean} 로 풀기
!python scripts/prepare_librispeech.py finish --delete-archives
```
세 스크립트 모두 멱등이다: 다시 실행해도 끝난 단계는 건너뛰고, 받다 만 파일은 이어받는다
(새 세션에서는 `/content` 가 비므로 다시 받고 풀게 된다).
```python
# 5. 스모크 테스트 (CPU, 수십 초)
!python -m pytest tests -q
```
```python
# 6. 1단계 학습. 끊기면 이 셀을 그대로 다시 실행 → 최신 체크포인트에서 이어서 (--resume auto 기본)
#    처음 실행 때 g2p·길이 측정 매니페스트를 만들어 Drive 캐시에 저장 (수 분)
!python -m phoneme_training.train --config configs/stage1_librispeech.yaml
#    시간이 부족하면 일부만:  --set data.train.sources.0.args.max_hours=30 --set train.max_steps=3000
#    (기본 max_steps 는 4000 — 시간 예산으로 축소, 원래 6000. 2단계는 2000, 원래 3000)
#    resume 하면서 max_steps 를 줄여도 된다: 학습률은 새 max_steps·warmup 기준 일정으로 이어지고
#    (train_log.jsonl 의 "resume" 기록에 이전/새 lr), 마지막 스텝에서 final/model.pt 를 저장한다
#    OOM 이면:               --set train.batch_size=4 --set train.grad_accum=8 --set train.max_batch_seconds=60
#                            (그래도 안 되면 --set model.gradient_checkpointing=true)
```
```python
# 7. 전체 평가 (dev-clean, test-clean, aihub valid) → .../best/reports/eval_*.json
!python -m phoneme_training.evaluate --config configs/stage1_librispeech.yaml \
   --checkpoint /content/drive/MyDrive/pronunciation_model/stage1_librispeech/best/model.pt
```
```python
# 8. 내보내기 + 규약 검사 → .../best/export/phoneme_model.pt, vocab.json, export_info.json, verify_report.json
!python -m phoneme_training.export \
   --checkpoint /content/drive/MyDrive/pronunciation_model/stage1_librispeech/best/model.pt
```
```python
# 8-1. AI Hub 변환 통계만 먼저 보기 (제외 건수, 매핑 안 된 기호, ER 합침 건수, 화자 분할)
!python -m phoneme_training.data.aihub --label-root /content/data/aihub/VL    --audio-root /content/data/aihub/VS --out /content/aihub_report.json
```
```python
# 8-2. 결과 요약 → <실행 폴더>/results_summary.md (평가 시점별 PER, 마지막 loss/lr, 사용한 설정)
!python scripts/summarize_run.py /content/drive/MyDrive/pronunciation_model/stage1_librispeech
```
```python
# 9. 2단계. init_from = 1단계 final/model.pt (best 를 쓰려면 --set init_from=...)
!python -m phoneme_training.train --config configs/stage2_aihub.yaml
```

출력 폴더 (`/content/drive/MyDrive/pronunciation_model/<run_name>/`):
`checkpoints/step_*.pt`(학습 상태, 최신 3개), `best/model.pt`(주기 평가 PER 최저), `final/model.pt`,
`reports/*.json`, `train_log.jsonl`, `train.log`, `config.yaml`, `vocab.json`.

## 설계 메모

- **메모리 (T4 15GB)**: `batch_size`(마이크로 배치) × `grad_accum` = 실효 배치. `max_batch_seconds` 는
  배치의 (가장 긴 발화 길이 × 개수) 상한이라 긴 발화가 몰린 배치에서도 OOM 을 막는다. 기본값 8 × 4, 110초는
  추정치이므로 첫 실행에서 `nvidia-smi` 로 확인하고 조정.
- **CTC 손실**: 패딩을 뺀 실제 출력 길이로 직접 계산. wav2vec2-base 는 attention_mask 없이 0 패딩으로 넣는 것이
  권장 방식이라 HF 내장 손실 대신 사용.
- **분리 보장**: `is_eval_split` 인 분할(dev/test, AI Hub valid/test)은 학습 소스로 넣으면 실행 시 거부되고,
  학습·검증에 같은 오디오 파일이 있으면 시작 전에 실패한다.
- **resume**: 에폭별 배치 순서가 (seed, epoch) 로 결정되고 RNG 상태도 저장하므로, 끊겼다 이어 학습해도 끊김 없이
  돌린 것과 같은 가중치가 나온다 (스모크 테스트에서 확인).

## 백엔드 연동 — 입력 형식 차이 (확인 필요)

`model_contract.md` 의 custom 규약은 입력이 **로그 멜 `[1, T, 80]`** 이지만 wav2vec2 는 **원본 파형**을 받는다.
멜에서 파형을 되돌릴 수 없으므로 내보낸 모델은:

- 입력: 원본 파형 `[1, N]` (16kHz 모노, VAD 후 — 백엔드 `audio.waveform` 그대로), 정규화는 모델 안에서
- 출력: `[1, T // 2, 40]` log_softmax, `T = 1 + N // 160` (백엔드 멜 center=True 기준 프레임 수와 정확히 일치)

출력 쪽 규약(shape, 40, T//2, log_softmax, NaN 없음)은 `verify_export` 가 백엔드의 `check_log_probs` 로도
검사한다. 하지만 지금 백엔드 `CustomPhonemeModel` 은 `predict(mel)` 만 호출하므로 이 파일을 그대로 넣으면
자체 시험(0 멜 입력)에서 실패한다. 백엔드에 파형 입력 경로가 필요하다 — 예: `.env` 에
`CUSTOM_MODEL_INPUT=waveform` 을 두고 `requires_waveform = True` 로 `predict_waveform(waveform, num_frames)` 에서
`model(waveform[None])` 을 호출 (public 어댑터와 같은 방식). 이 저장소 작업에서는 backend/ 를 고치지 않았다.
백엔드 `MEL_CENTER=false` 로 바꾸면 내보낼 때 `--mel-center false` 로 맞춘다.

## AI Hub 데이터 (교육용 한국인의 영어 음성)

- **정답**: `phonemeText`(실제 발음)에서 `***` 를 뺀 열 → `configs/ipa_to_arpabet.json` 으로 ARPAbet 39 변환.
  `transAnsw`(표준 발음)·`tagging`·점수·화자는 `Sample.meta` 에 보관 (오류 검출 평가용, 정답에는 안 씀).
- **변환 순서**: 강세·장음 표시 제거 → 이중모음 합치기(a ɪ→AY, a ʊ→AW, e ɪ→EY, o ʊ→OW, ɔ ɪ→OY) →
  `merge_er`(기본 true): ə/ɜ + r 이 음절 끝(다음이 모음이 아님)이면 ER → 홀로 남은 a→AA, e→EH, o→OW → 단일 기호표.
- **제외**: 필드 null, 태그 O, 표준 쪽 쓰레기 기호(`junk_symbols`), 시퀀스 길이 불일치, 매핑 안 되는 기호,
  변환 후 빈 열, 음성 없음. 이유별 건수·매핑 안 된 기호는 `<cache_dir>/aihub_conversion_report.json`.
- **분할**: 음성이 VS 뿐이라 VS 를 화자(recorderId) 단위로 train/valid/test ≈ 80/10/10 (`split_seed`).
  배정은 `<cache_dir>/aihub_speaker_split.json` 에 저장되고 이후 재사용 (설정이 다르면 실행 거부).
