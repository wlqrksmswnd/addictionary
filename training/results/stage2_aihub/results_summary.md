# 학습 결과 요약 — `stage2_aihub`

- 실행 폴더: `/workspace/pronunciation_model/stage2_aihub`

## 평가 (PER, 낮을수록 좋음)

| 스텝 | aihub_valid (best 기준) | aihub_test | librispeech_dev_clean | librispeech_test_clean |
|---|---|---|---|---|
| 500 | 0.1739 (600문장) | - | 0.0201 (600문장) | - |
| 1000 | 0.1634 (600문장) | - | 0.0194 (600문장) | - |
| 1500 | 0.1597 (600문장) | - | 0.0195 (600문장) | - |
| 2000 (final, 전체) | **0.1566** (901문장) | 0.1682 (910문장) | 0.0201 (2703문장) | 0.0217 (2620문장) |

주기 평가는 `periodic_max_samples` 만큼의 일부, final 은 세트 전체로 계산한 값.

## 마지막 학습 기록

| 스텝 | 에폭 | loss | lr | grad_norm | 초/스텝 |
|---|---|---|---|---|---|
| 2000 | 3 | 0.3357 | 0 | 1.826 | 0.406 |

## 사용한 설정 (config.yaml, 마지막 실행 기준)

| 항목 | 값 |
|---|---|
| `run_name` | stage2_aihub |
| `init_from` | /workspace/pronunciation_model/stage1_librispeech/final/model.pt |
| `train.max_steps` | 2000 |
| `train.epochs` | 0 |
| `train.lr` | 3.000e-05 |
| `train.warmup_ratio` | 0.05 |
| `train.batch_size` | 8 |
| `train.grad_accum` | 4 |
| `train.max_batch_seconds` | 110 |
| `train.fp16` | True |
| `train.eval_every` | 500 |
| `train.save_every` | 500 |
| `train.keep_last` | 3 |
| `train.best_metric_set` | aihub_valid |
| `train.seed` | 42 |
| `model.pretrained` | facebook/wav2vec2-base |
| `model.gradient_checkpointing` | False |
| `model.mask_time_prob` | 0.05 |
| `model.mask_feature_prob` | 8.000e-03 |
| `data.train.max_duration` | 16 |
| `data.train.epoch_size` | 20000 |
| `data.train.sources.0` | librispeech/train-clean-100 · ratio 0.5 |
| `data.train.sources.1` | aihub/train · ratio 0.5 |
