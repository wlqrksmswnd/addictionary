"""업로드 파일의 비동기 저장과 요청 단위 임시 디렉터리 관리."""

from __future__ import annotations

import asyncio
import re
import shutil
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path

import aiofiles
from fastapi import UploadFile

from app.core.config import get_settings
from app.core.errors import ApiError

_SAFE_SUFFIX = re.compile(r"^\.[A-Za-z0-9]{1,10}$")


async def request_temp_dir() -> AsyncIterator[Path]:
    """FastAPI 의존성: 요청마다 새 임시 디렉터리를 만들고, 응답 후(에러 포함) 삭제한다."""
    root = get_settings().UPLOAD_TMP_DIR
    if root:
        Path(root).mkdir(parents=True, exist_ok=True)
    path = Path(await asyncio.to_thread(tempfile.mkdtemp, prefix="eval-", dir=root))
    try:
        yield path
    finally:
        await asyncio.to_thread(shutil.rmtree, path, True)


async def save_upload(upload: UploadFile, dest_dir: Path) -> Path:
    """업로드 파일을 청크 단위로 비동기 저장한다. 원본 파일명은 확장자만 사용한다."""
    settings = get_settings()
    suffix = Path(upload.filename or "").suffix
    dest = dest_dir / f"input{suffix if _SAFE_SUFFIX.match(suffix) else ''}"

    size = 0
    async with aiofiles.open(dest, "wb") as f:
        while chunk := await upload.read(settings.UPLOAD_CHUNK_SIZE):
            size += len(chunk)
            if settings.MAX_UPLOAD_BYTES is not None and size > settings.MAX_UPLOAD_BYTES:
                raise ApiError(
                    413, "file_too_large",
                    f"audio 파일은 최대 {settings.MAX_UPLOAD_BYTES} 바이트까지 업로드할 수 있습니다.",
                )
            await f.write(chunk)

    if size == 0:
        raise ApiError(400, "empty_audio", "audio 파일이 비어 있습니다.")
    return dest
