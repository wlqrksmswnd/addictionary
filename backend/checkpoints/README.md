# 모델 파일 두는 곳

학습 팀이 내보낸 폴더(`export/`)의 파일을 **이 폴더에 그대로** 넣는다. 모델 파일은 git에 올리지 않는다(팀 공유 드라이브로 전달).

```
backend/checkpoints/
├─ phoneme_model.pt      모델 본체 (TorchScript)
├─ vocab.json            음소 순서
├─ export_info.json      입력 종류(waveform)·mel_center
└─ verify_report.json    규약 검사 결과 (선택)
```

최상위 `.env`에 `MODEL_BACKEND=custom`, `MODEL_CHECKPOINT_PATH=checkpoints/phoneme_model.pt` 를 두고 `npm run dev`.
파일이 없으면 `npm run dev`가 무엇이 빠졌는지 알려 준다. 모델 없이 화면만 보려면 `npm run dev -- --mock`.
