"""Bounded signed-object download and ephemeral Whisper transcription."""
from __future__ import annotations

import asyncio
from collections.abc import Mapping
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import logging
import math
import os
from pathlib import Path
import re
import tempfile
import traceback
from typing import Any
from urllib.parse import parse_qsl, urlsplit
import wave

import httpx
from openai import AsyncOpenAI

from muhely_small_tasks import _validate_origin

WORKFLOW_NAME = "muhely_transcription"
WORKFLOW_PRINCIPAL = True
MAX_MEDIA_BYTES = 512 * 1024 * 1024
MAX_AUDIO_SECONDS = 900
CHUNK_SECONDS = 300
SAMPLE_RATE = 16_000
MAX_UPLOAD_BYTES = 25_000_000
MAX_SEGMENTS = 100_000
MAX_TEXT_CHARS = 200_000
TOTAL_TIMEOUT_SECONDS = 540
DOWNLOAD_TIMEOUT_SECONDS = 120
FFMPEG_TIMEOUT_SECONDS = 120
SPEECH_TIMEOUT_SECONDS = 90
_MEDIA_LOG_SCOPE: ContextVar[object | None] = ContextVar("transcription_media_log", default=None)


@dataclass
class Input:
    version: int = 0
    origin: dict[str, Any] = field(default_factory=dict)
    recordingId: str = ""
    language: str | None = None
    media: dict[str, Any] = field(default_factory=dict)


class TranscriptionError(RuntimeError):
    """The message and code are safe for workflow failure persistence."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _validate(params: Input) -> str:
    if isinstance(params.version, bool) or params.version != 1:
        raise TranscriptionError("TRANSCRIPTION_INVALID_INPUT")
    _validate_origin(params.origin)
    if (not isinstance(params.recordingId, str) or not params.recordingId.strip()
            or len(params.recordingId) > 500):
        raise TranscriptionError("TRANSCRIPTION_INVALID_INPUT")
    if params.language is not None and (
        not isinstance(params.language, str)
        or re.fullmatch(r"[a-z]{2,3}", params.language) is None
    ):
        raise TranscriptionError("TRANSCRIPTION_INVALID_INPUT")
    if not isinstance(params.media, Mapping):
        raise TranscriptionError("TRANSCRIPTION_INVALID_INPUT")
    url = params.media.get("url")
    if not isinstance(url, str) or len(url) > 16_384:
        raise TranscriptionError("TRANSCRIPTION_INVALID_INPUT")
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username
            or parsed.password or parsed.fragment or parsed.port not in (None, 443)):
        raise TranscriptionError("TRANSCRIPTION_INVALID_INPUT")
    expires = params.media.get("expiresAt")
    if not isinstance(expires, str):
        raise TranscriptionError("TRANSCRIPTION_INVALID_INPUT")
    expiry = datetime.fromisoformat(expires.replace("Z", "+00:00"))
    if expiry.tzinfo is None or expiry <= datetime.now(timezone.utc):
        raise TranscriptionError("TRANSCRIPTION_MEDIA_EXPIRED")
    content_type = params.media.get("contentType")
    if (not isinstance(content_type, str) or len(content_type) > 200
            or not content_type.startswith(("audio/", "video/"))):
        raise TranscriptionError("TRANSCRIPTION_INVALID_INPUT")
    return url


class _MediaLogFilter(logging.Filter):
    """Redact signed-object secrets from dependency request diagnostics."""

    def __init__(self, url: str, scope: object):
        super().__init__()
        self.scope = scope
        self.secrets = [url, *(value for _, value in parse_qsl(urlsplit(url).query) if len(value) >= 8)]

    def _redact(self, text: str) -> str:
        # HTTP clients normalize hosts, default ports, and percent escapes before
        # logging. Remove URL-shaped values independent of their input spelling.
        text = re.sub(r"(?i)(?:https?://|https?%3a%2f%2f)[^\s<>\"']+", "[redacted]", text)
        for secret in self.secrets:
            text = text.replace(secret, "[redacted]")
        return text

    def filter(self, record: logging.LogRecord) -> bool:
        if _MEDIA_LOG_SCOPE.get() is not self.scope:
            return True
        record.msg, record.args = self._redact(record.getMessage()), ()
        if record.exc_info:
            record.exc_text = self._redact("".join(traceback.format_exception(*record.exc_info)))
            record.exc_info = None
        elif record.exc_text:
            record.exc_text = self._redact(record.exc_text)
        if record.stack_info:
            record.stack_info = self._redact(record.stack_info)
        return True


async def _download(url: str, target: Path) -> None:
    failure = None
    scope = object()
    token = _MEDIA_LOG_SCOPE.set(scope)
    redaction = _MediaLogFilter(url, scope)
    loggers = [logging.getLogger(name) for name in (
        "httpx", "httpcore.connection", "httpcore.http11", "httpcore.http2",
        "httpcore.proxy", "httpcore.socks",
    )]
    for logger in loggers:
        logger.addFilter(redaction)
    try:
        async with asyncio.timeout(DOWNLOAD_TIMEOUT_SECONDS):
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(30, connect=10), follow_redirects=False,
            ) as client:
                async with client.stream("GET", url) as response:
                    if response.status_code != 200:
                        raise TranscriptionError("TRANSCRIPTION_MEDIA_UNAVAILABLE")
                    size = response.headers.get("content-length")
                    if size is not None and (not size.isdigit() or int(size) > MAX_MEDIA_BYTES):
                        raise TranscriptionError("TRANSCRIPTION_MEDIA_TOO_LARGE")
                    total = 0
                    with target.open("wb") as output:
                        async for data in response.aiter_bytes(chunk_size=64 * 1024):
                            total += len(data)
                            if total > MAX_MEDIA_BYTES:
                                raise TranscriptionError("TRANSCRIPTION_MEDIA_TOO_LARGE")
                            output.write(data)
                    if total == 0:
                        raise TranscriptionError("TRANSCRIPTION_MEDIA_UNAVAILABLE")
    except TranscriptionError as error:
        failure = error.code
    except Exception:
        failure = "TRANSCRIPTION_MEDIA_UNAVAILABLE"
    finally:
        for logger in loggers:
            logger.removeFilter(redaction)
        _MEDIA_LOG_SCOPE.reset(token)
    if failure:
        raise TranscriptionError(failure)


async def _extract(source: Path, target: Path) -> None:
    process = None
    failure = None
    try:
        process = await asyncio.create_subprocess_exec(
            "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
            "-protocol_whitelist", "file", "-format_whitelist",
            "mov,matroska,webm,mp3,wav,ogg,flac,aac", "-i", str(source),
            "-t", str(MAX_AUDIO_SECONDS + 1), "-map", "0:a:0", "-vn",
            "-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le",
            "-threads", "1", str(target),
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        async with asyncio.timeout(FFMPEG_TIMEOUT_SECONDS):
            if await process.wait() != 0:
                failure = "TRANSCRIPTION_AUDIO_INVALID"
    except TimeoutError:
        failure = "TRANSCRIPTION_PROCESSING_TIMEOUT"
    except FileNotFoundError:
        failure = "TRANSCRIPTION_FFMPEG_UNAVAILABLE"
    except Exception:
        failure = "TRANSCRIPTION_AUDIO_INVALID"
    finally:
        if process is not None and process.returncode is None:
            process.kill()
            await process.wait()
    if failure:
        raise TranscriptionError(failure)


def _chunks(audio: Path, directory: Path) -> list[tuple[Path, int, int]]:
    chunks = []
    with wave.open(str(audio), "rb") as source:
        frames = source.getnframes()
        if (source.getframerate() != SAMPLE_RATE or source.getnchannels() != 1
                or source.getsampwidth() != 2 or frames == 0):
            raise TranscriptionError("TRANSCRIPTION_AUDIO_INVALID")
        if frames > MAX_AUDIO_SECONDS * SAMPLE_RATE:
            raise TranscriptionError("TRANSCRIPTION_DURATION_EXCEEDED")
        step = CHUNK_SECONDS * SAMPLE_RATE
        for start in range(0, frames, step):
            target = directory / f"chunk-{len(chunks)}.wav"
            count = min(step, frames - start)
            with wave.open(str(target), "wb") as output:
                output.setparams((1, 2, SAMPLE_RATE, count, "NONE", "not compressed"))
                output.writeframes(source.readframes(count))
            if target.stat().st_size >= MAX_UPLOAD_BYTES:
                raise TranscriptionError("TRANSCRIPTION_AUDIO_INVALID")
            chunks.append((target, start * 1000 // SAMPLE_RATE, count * 1000 // SAMPLE_RATE))
    return chunks


def _shape(response: Any, offset: int, duration: int) -> tuple[str, str, list[dict[str, Any]]]:
    text = getattr(response, "text", None)
    language = getattr(response, "language", None)
    raw = getattr(response, "segments", None)
    if (not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT_CHARS
            or not isinstance(language, str) or not language.strip() or len(language) > 100
            or not isinstance(raw, list) or not raw or len(raw) > MAX_SEGMENTS):
        raise TranscriptionError("TRANSCRIPTION_RESPONSE_INVALID")
    segments = []
    previous = 0
    text_chars = 0
    for segment in raw:
        values = segment if isinstance(segment, Mapping) else vars(segment)
        start, end, words = values.get("start"), values.get("end"), values.get("text")
        if (isinstance(start, bool) or isinstance(end, bool)
                or not isinstance(start, (int, float)) or not isinstance(end, (int, float))
                or not math.isfinite(start) or not math.isfinite(end)
                or start < 0 or end <= start or end * 1000 > duration + 1000
                or not isinstance(words, str) or not words.strip() or len(words) > MAX_TEXT_CHARS):
            raise TranscriptionError("TRANSCRIPTION_RESPONSE_INVALID")
        text_chars += len(words)
        if text_chars > MAX_TEXT_CHARS:
            raise TranscriptionError("TRANSCRIPTION_RESPONSE_INVALID")
        start_ms = round(start * 1000)
        end_ms = min(duration, round(end * 1000))
        if start_ms < previous or end_ms <= start_ms:
            raise TranscriptionError("TRANSCRIPTION_RESPONSE_INVALID")
        previous = start_ms
        segments.append({"startMs": offset + start_ms, "endMs": offset + end_ms, "text": words.strip()})
    return text.strip(), language.strip(), segments


async def _run(params: Input) -> dict[str, Any]:
    invalid = None
    try:
        url = _validate(params)
    except TranscriptionError as error:
        invalid = error.code
    except Exception:
        invalid = "TRANSCRIPTION_INVALID_INPUT"
    if invalid:
        raise TranscriptionError(invalid)
    if not os.environ.get("OPENAI_API_KEY", "").strip():
        raise TranscriptionError("TRANSCRIPTION_CREDENTIAL_UNAVAILABLE")
    with tempfile.TemporaryDirectory(prefix="muhely-transcription-") as temporary:
        directory = Path(temporary)
        source, audio = directory / "media", directory / "audio.wav"
        await _download(url, source)
        await _extract(source, audio)
        chunks = _chunks(audio, directory)
        texts, segments, language = [], [], params.language
        async with AsyncOpenAI(max_retries=0, timeout=SPEECH_TIMEOUT_SECONDS) as client:
            for path, offset, duration in chunks:
                request: dict[str, Any] = {"model": "whisper-1", "response_format": "verbose_json"}
                if params.language:
                    request["language"] = params.language
                with path.open("rb") as recording:
                    async with asyncio.timeout(SPEECH_TIMEOUT_SECONDS):
                        try:
                            response = await client.audio.transcriptions.create(file=recording, **request)
                        except Exception:
                            response = None
                if response is None:
                    raise TranscriptionError("TRANSCRIPTION_PROVIDER_FAILED")
                text, detected, shaped = _shape(response, offset, duration)
                language = language or detected
                texts.append(text)
                segments.extend(shaped)
                if len(segments) > MAX_SEGMENTS or sum(map(len, texts)) + len(texts) - 1 > MAX_TEXT_CHARS:
                    raise TranscriptionError("TRANSCRIPTION_RESPONSE_INVALID")
        result = {"version": 1, "language": language, "fullText": " ".join(texts), "segments": segments}
        serialized = json.dumps(result)
        secrets = [url, *(value for _, value in parse_qsl(urlsplit(url).query) if len(value) >= 8)]
        if any(secret in serialized for secret in secrets):
            raise TranscriptionError("TRANSCRIPTION_RESPONSE_INVALID")
        return result


async def handler(params: Input, ctx: Any) -> dict[str, Any]:
    # Raise outside the exception handler: persisted exceptions have no raw cause/context.
    failure = None
    try:
        async with asyncio.timeout(TOTAL_TIMEOUT_SECONDS):
            return await _run(params)
    except TranscriptionError as error:
        failure = error.code
    except TimeoutError:
        failure = "TRANSCRIPTION_PROCESSING_TIMEOUT"
    except Exception:
        failure = "TRANSCRIPTION_FAILED"
    raise TranscriptionError(failure)
