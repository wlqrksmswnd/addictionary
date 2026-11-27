# 학습 결과 요약 — `stage1_librispeech`

- 실행 폴더: `/workspace/pronunciation_model/stage1_librispeech`

## 평가 (PER, 낮을수록 좋음)

| 스텝 | librispeech_dev_clean (best 기준) | aihub_valid | librispeech_test_clean |
|---|---|---|---|
| 3000 | **0.0186** (600문장) | 1.2893 (600문장) | - |
| 4000 (final, 전체) | 0.0190 (2703문장) | 1.3271 (996문장) | 0.0200 (2620문장) |

주기 평가는 `periodic_max_samples` 만큼의 일부, final 은 세트 전체로 계산한 값.

## 마지막 학습 기록

| 스텝 | 에폭 | loss | lr | grad_norm | 초/스텝 |
|---|---|---|---|---|---|
| 4000 | 4 | 0.0811 | 0 | 0.507 | 0.381 |

### resume 기록

| 이어 한 스텝 | max_steps | warmup | lr (이전 일정 → 새 일정) |
|---|---|---|---|
| 2500 | 4000 | 400 | 6.481e-05 → 4.167e-05 |

## 사용한 설정 (config.yaml, 마지막 실행 기준)

| 항목 | 값 |
|---|---|
| `run_name` | stage1_librispeech |
| `init_from` | - |
| `train.max_steps` | 4000 |
| `train.epochs` | 0 |
| `train.lr` | 1.000e-04 |
| `train.warmup_ratio` | 0.1 |
| `train.batch_size` | 8 |
| `train.grad_accum` | 4 |
| `train.max_batch_seconds` | 110 |
| `train.fp16` | True |
| `train.eval_every` | 1000 |
| `train.save_every` | 500 |
| `train.keep_last` | 3 |
| `train.best_metric_set` | librispeech_dev_clean |
| `train.seed` | 42 |
| `model.pretrained` | facebook/wav2vec2-base |
| `model.gradient_checkpointing` | False |
| `model.mask_time_prob` | 0.05 |
| `model.mask_feature_prob` | 8.000e-03 |
| `data.train.max_duration` | 16 |
| `data.train.epoch_size` | - |
| `data.train.sources.0` | librispeech/train-clean-100 · ratio 1.0 |
