"""Streaming upload reader with early Content-Length check and hard byte cap."""

from fastapi import HTTPException, UploadFile, status

_CHUNK_BYTES = 64 * 1024  # 64 KB
_MULTIPART_ENVELOPE_ALLOWANCE = 64 * 1024  # headers / boundary overhead


async def read_upload_with_limit(
    file: UploadFile,
    *,
    max_bytes: int,
    content_length: str | None = None,
) -> bytes:
    """Read `file` in chunks and raise HTTP 413 as soon as it exceeds `max_bytes`,
    without buffering an arbitrarily large upload into memory."""
    if content_length:
        try:
            declared = int(content_length)
        except ValueError:
            declared = 0
        if declared > max_bytes + _MULTIPART_ENVELOPE_ALLOWANCE:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds the {max_bytes // (1024 * 1024)} MB limit.",
            )

    buf = bytearray()
    while True:
        chunk = await file.read(_CHUNK_BYTES)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds the {max_bytes // (1024 * 1024)} MB limit.",
            )
    return bytes(buf)
