# 프로젝트
영어 발음 교정 서비스의 백엔드. 사용자가 녹음한 음성을 받아 음소 단위로 평가하고 점수·오류·교정법·억양 비교 결과를 JSON으로 돌려준다.

# 범위
- 이 저장소는 백엔드만 다룬다. 앱(React Native)은 다른 팀원이 개발한다.
- 딥러닝 모델 학습은 다른 팀원이 Colab에서 한다. 이 저장소에서는 학습 코드를 만들지 않고, 학습된 모델을 불러다 쓰는 어댑터만 만든다.
- 서버: Python 3.10+, FastAPI, SQLAlchemy, MySQL. 테스트: pytest.

# 처리 흐름
1. 전처리: FFmpeg로 16kHz 모노 WAV 변환, WebRTC VAD 무음 제거, 80차원 로그 멜 스펙트로그램
2. G2P: 문장을 ARPAbet 음소열로 변환 (g2p_en, CMUdict)
3. 음소 인식 모델: 프레임별 음소 로그확률 출력 (모델은 교체 가능한 부품)
4. 강제 정렬: 정답 음소열을 가정하고 음소별 시간 구간 계산 (학습 불필요)
5. GOP: 구간별 정답 음소 확률 기반 점수 계산 (학습 불필요)
6. 오류 판별: 한국인이 자주 혼동하는 음소쌍 비교, 탈락·삽입 검출, 교정법 표 연결
7. 점수 보정: 보정 모델이 없는 동안은 수식으로 대체 (인터페이스는 모델과 동일)
8. 억양 비교: pitch 곡선을 FastDTW로 비교 (DTW는 억양 비교에만 사용, 오류 진단에는 쓰지 않음)

# 고정 규약 (바꾸지 말 것)
- 오디오: 16kHz, 모노, float32
- 멜: 25ms 윈도우(400샘플), 10ms 홉(160샘플), 80 mel bins, 로그 멜, 발화 단위 평균/분산 정규화
- 모델 출력 프레임 간격: 20ms (입력 프레임 2개당 출력 1개)
- 음소 집합: ARPAbet 39개(강세 숫자 제외) + blank. 인덱스 0은 blank, 1~39는 아래 순서
  AA AE AH AO AW AY B CH D DH EH ER EY F G HH IH IY JH K L M N NG OW OY P R S SH T TH UH UW V W Y Z ZH
- 모델 인터페이스:
    PhonemeModel.predict(mel: Tensor[T, 80]) -> Tensor[T', 40]   # 로그확률, T' = T // 2
    ScoreCalibrator.predict(features: dict) -> dict               # 문장/단어 점수

# 작업 원칙
- 모델과 주고받는 부분은 위 인터페이스로만 접근한다. 모델 구현체는 설정(MODEL_BACKEND=mock|public|custom)으로 교체한다.
- 임계값·기준값은 코드에 박지 말고 config(YAML 또는 pydantic Settings)로 뺀다.
- 값을 정할 근거가 없으면 임의로 정하지 말고 코드에 TODO(USER)로 남기고 마지막에 목록으로 보고한다.
- 각 기능은 pytest 테스트를 함께 작성한다. 외부 네트워크가 필요한 테스트는 모킹한다.
- 응답 JSON은 항상 docs/api_schema.md의 스키마를 따른다. 스키마를 바꾸면 문서와 가짜 응답도 같이 수정한다.
- 작업이 끝나면 만든 파일, 실행 방법, 테스트 결과, TODO(USER) 목록을 요약한다.

# Git 규칙
- main 브랜치에는 직접 작업하지 않는다. backend 브랜치에서만 작업하고, 새 브랜치를 만들지 않는다.
- 테스트가 통과한 상태에서만 커밋한다. 기능 단위로 작게 나누어 커밋한다.
- 커밋 메시지 형식: <타입>(<범위>): <한 줄 요약> (타입: feat, fix, test, docs, refactor, chore)
- 다음은 절대 커밋하지 않는다: .env, 비밀키·토큰, 모델 체크포인트, 데이터셋 원본, TTS 모델 파일, 가상환경, __pycache__. 필요하면 .gitignore에 추가한다.
- 푸시(push)와 main 병합은 내가 직접 한다. 단계 작업이 끝나면 커밋 목록과 변경 요약을 보고한다.
```