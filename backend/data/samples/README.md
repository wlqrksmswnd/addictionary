# 샘플 음성

- `demo_voiced.wav`: 합성 유성음(16kHz 모노, 2.4초: 무음 0.4 + 억양 있는 하모닉 신호 1.6 + 무음 0.4). `scripts/demo.py` 기본 음성. 사람 목소리가 아니다.
- `tone_440hz_1s.wav`: 합성 사인파(16kHz, 모노, 16-bit PCM, 1초). 전처리 파이프라인 테스트용. 음성이 아니다.
- TODO(USER): 실제 발화 샘플(정답 발음 / 한국인 오류 발음 각 몇 문장)을 녹음해 추가할 것.
  파일명 규칙 제안: `<문장id>_<speaker>_<native|learner>.wav`, 짝이 되는 정답 문장은 `samples.json`에 기록.
- 개인 음성·데이터셋 원본은 커밋하지 않는다(.gitignore 참고).
