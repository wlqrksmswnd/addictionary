FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# 오디오 변환용 FFmpeg
RUN apt-get update     && apt-get install -y --no-install-recommends ffmpeg     && rm -rf /var/lib/apt/lists/*

# CPU 전용 torch/torchaudio 를 먼저 설치 (CUDA 포함 기본 휠은 수 GB). 버전은 pyproject 와 동일하게
RUN pip install torch==2.11.0 torchaudio==2.11.0 --index-url https://download.pytorch.org/whl/cpu

COPY pyproject.toml ./
COPY app ./app
RUN pip install .

# G2P 용 NLTK 데이터를 이미지에 포함 (런타임 다운로드 방지). /usr/local/share/nltk_data 는 NLTK 기본 탐색 경로
RUN python -m nltk.downloader -d /usr/local/share/nltk_data     cmudict averaged_perceptron_tagger averaged_perceptron_tagger_eng

COPY alembic.ini ./
COPY migrations ./migrations
COPY docs ./docs
COPY data ./data
COPY configs ./configs
COPY scripts ./scripts

EXPOSE 8000
# 마이그레이션 적용 후 서버 시작
# --forwarded-allow-ips: ngrok 같은 프록시가 붙이는 X-Forwarded-Proto/Host 를 믿어서, 응답의 audio_url 이
# 바깥 주소(https://…)로 만들어지게 한다. 컨테이너 밖에서 오는 요청은 모두 Docker 게이트웨이를 거치므로 "*"
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
