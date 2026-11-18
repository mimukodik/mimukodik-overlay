from __future__ import annotations

import asyncio
from contextlib import redirect_stderr
from datetime import datetime, timedelta, timezone
import io
import logging
import shutil
from pathlib import Path
from types import SimpleNamespace
import traceback
import wave

import pytest

import muhely_transcription as workflow
from _support import origin


SIGNED_URL = "https://media.example.test/object?signature=secret-signature-ber1414"


def params(**changes):
    values = dict(version=1, origin=origin(), recordingId="fixture", language="hu", media={
        "url": SIGNED_URL,
        "expiresAt": (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat(),
        "contentType": "video/webm",
    })
    values.update(changes)
    return workflow.Input(**values)


class Context:
    def __init__(self):
        self.logs = []

    def log(self, *args, **kwargs):
        self.logs.append((args, kwargs))


@pytest.fixture
def dependencies(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    state = SimpleNamespace(requests=[], downloads=[], files=[], closed=False, extracted=[])

    class Response:
        status_code = 200
        headers = {"content-length": "5"}

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def aiter_bytes(self, **kwargs):
            yield b"media"

    class HttpClient:
        def __init__(self, **kwargs):
            state.http_options = kwargs

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        def stream(self, method, url):
            state.downloads.append((method, url))
            return Response()

    async def subprocess(*args, **kwargs):
        state.extracted.append((args, kwargs))
        target = Path(args[-1])
        state.files.append(target)
        with wave.open(str(target), "wb") as output:
            output.setparams((1, 2, workflow.SAMPLE_RATE, 0, "NONE", "not compressed"))
            output.writeframes(b"\x00\x00" * workflow.SAMPLE_RATE * 2)

        class Process:
            returncode = 0

            async def wait(self):
                return 0

        return Process()

    class Client:
        def __init__(self, **kwargs):
            state.client_options = kwargs
            self.audio = SimpleNamespace(transcriptions=SimpleNamespace(create=self.create))

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            state.closed = True

        async def create(self, **kwargs):
            state.requests.append(kwargs)
            state.files.append(Path(kwargs["file"].name))
            assert kwargs["file"].read(4) == b"RIFF"
            return SimpleNamespace(text="Szia!", language="hungarian", segments=[
                SimpleNamespace(start=0.1, end=1.5, text="Szia!")])

    monkeypatch.setattr(workflow.httpx, "AsyncClient", HttpClient)
    monkeypatch.setattr(workflow.asyncio, "create_subprocess_exec", subprocess)
    monkeypatch.setattr(workflow, "AsyncOpenAI", Client)
    return state, Response, Client


def test_registration():
    assert workflow.WORKFLOW_NAME == "muhely_transcription"
    assert workflow.WORKFLOW_PRINCIPAL is True


def test_transcribes_local_audio_once_and_cleans_up(dependencies):
    state, _, _ = dependencies
    ctx = Context()
    result = asyncio.run(workflow.handler(params(), ctx))
    assert result == {"version": 1, "language": "hu", "fullText": "Szia!", "segments": [
        {"startMs": 100, "endMs": 1500, "text": "Szia!"}]}
    fetched_expected_object = state.downloads == [("GET", SIGNED_URL)]
    assert fetched_expected_object is True
    assert state.http_options["follow_redirects"] is False
    assert state.client_options == {"max_retries": 0, "timeout": workflow.SPEECH_TIMEOUT_SECONDS}
    assert len(state.requests) == 1
    assert state.requests[0]["model"] == "whisper-1"
    assert state.requests[0]["response_format"] == "verbose_json"
    assert state.requests[0]["language"] == "hu"
    args, options = state.extracted[0]
    ffmpeg_has_no_signed_url = SIGNED_URL not in args
    assert ffmpeg_has_no_signed_url is True
    assert options["stderr"] == asyncio.subprocess.DEVNULL
    assert state.closed
    assert all(not path.exists() for path in state.files)
    assert ctx.logs == []


def test_chunks_have_global_offsets(dependencies, monkeypatch):
    state, _, Client = dependencies
    monkeypatch.setattr(workflow, "CHUNK_SECONDS", 1)

    async def create(self, **kwargs):
        state.requests.append(kwargs)
        return SimpleNamespace(text="Hello", language="english", segments=[
            {"start": 0, "end": 0.5, "text": "Hello"}])

    monkeypatch.setattr(Client, "create", create)
    result = asyncio.run(workflow.handler(params(language=None), Context()))
    assert result["language"] == "english"
    assert result["fullText"] == "Hello Hello"
    assert [s["startMs"] for s in result["segments"]] == [0, 1000]
    assert len(state.requests) == 2
    assert all("language" not in request for request in state.requests)


@pytest.mark.parametrize("changes", [
    {"version": True}, {"version": 2}, {"origin": {}}, {"recordingId": ""},
    {"recordingId": "x" * 501}, {"language": "hungarian"}, {"language": 1},
    {"media": {}}, {"media": {"url": "http://example.test"}},
])
def test_invalid_input_fails_before_network(dependencies, changes):
    state, _, _ = dependencies
    with pytest.raises(workflow.TranscriptionError):
        asyncio.run(workflow.handler(params(**changes), Context()))
    assert state.downloads == []


def test_missing_credential_is_visible(dependencies, monkeypatch):
    state, _, _ = dependencies
    monkeypatch.delenv("OPENAI_API_KEY")
    with pytest.raises(workflow.TranscriptionError, match="^TRANSCRIPTION_CREDENTIAL_UNAVAILABLE$"):
        asyncio.run(workflow.handler(params(), Context()))
    assert state.downloads == []


@pytest.mark.parametrize("status", [301, 302, 403, 404, 500])
def test_no_redirect_or_download_retry(dependencies, monkeypatch, status):
    state, Response, _ = dependencies
    monkeypatch.setattr(Response, "status_code", status)
    with pytest.raises(workflow.TranscriptionError, match="^TRANSCRIPTION_MEDIA_UNAVAILABLE$"):
        asyncio.run(workflow.handler(params(), Context()))
    assert len(state.downloads) == 1
    assert state.requests == []


def test_download_size_limit_includes_streamed_bytes(dependencies, monkeypatch):
    _, Response, _ = dependencies
    monkeypatch.setattr(Response, "headers", {})
    monkeypatch.setattr(workflow, "MAX_MEDIA_BYTES", 4)
    with pytest.raises(workflow.TranscriptionError, match="^TRANSCRIPTION_MEDIA_TOO_LARGE$"):
        asyncio.run(workflow.handler(params(), Context()))


@pytest.mark.parametrize("stage", ["download", "ffmpeg", "provider"])
def test_signed_url_never_reaches_logs_failure_traceback_stderr_or_result(dependencies, monkeypatch, stage):
    state, Response, Client = dependencies
    ctx = Context()
    captured = io.StringIO()

    async def fail(*args, **kwargs):
        raise RuntimeError(SIGNED_URL)

    async def failed_bytes(*args, **kwargs):
        raise RuntimeError(SIGNED_URL)
        yield b""

    if stage == "download":
        monkeypatch.setattr(Response, "aiter_bytes", failed_bytes)
    elif stage == "ffmpeg":
        monkeypatch.setattr(workflow.asyncio, "create_subprocess_exec", fail)
    else:
        monkeypatch.setattr(Client, "create", fail)
    result = None
    with redirect_stderr(captured):
        try:
            result = asyncio.run(workflow.handler(params(), ctx))
        except workflow.TranscriptionError as error:
            trace = "".join(traceback.format_exception(error))
            safe = (SIGNED_URL not in str(error) and SIGNED_URL not in trace
                    and error.__cause__ is None and error.__context__ is None)
        else:
            safe = False
    # Boolean assertions keep the secret out of pytest failure diagnostics too.
    assert safe is True
    logs_are_safe = SIGNED_URL not in repr(ctx.logs)
    stderr_is_safe = SIGNED_URL not in captured.getvalue()
    result_is_safe = SIGNED_URL not in repr(result)
    assert logs_are_safe is True
    assert stderr_is_safe is True
    assert result_is_safe is True
    assert all(not path.exists() for path in state.files)


def test_provider_output_cannot_echo_signature(dependencies, monkeypatch):
    _, _, Client = dependencies

    async def create(*args, **kwargs):
        return SimpleNamespace(text=SIGNED_URL, language="english", segments=[
            {"start": 0, "end": 1, "text": SIGNED_URL}])

    monkeypatch.setattr(Client, "create", create)
    with pytest.raises(workflow.TranscriptionError, match="^TRANSCRIPTION_RESPONSE_INVALID$"):
        asyncio.run(workflow.handler(params(), Context()))


def test_total_deadline_is_named_and_cleans_up(dependencies, monkeypatch):
    state, _, _ = dependencies

    async def stalled(*args):
        await asyncio.Future()

    monkeypatch.setattr(workflow, "_extract", stalled)
    monkeypatch.setattr(workflow, "TOTAL_TIMEOUT_SECONDS", 0.01)
    with pytest.raises(workflow.TranscriptionError, match="^TRANSCRIPTION_PROCESSING_TIMEOUT$"):
        asyncio.run(workflow.handler(params(), Context()))
    assert state.requests == []


def test_duration_over_cap_is_rejected(dependencies, monkeypatch):
    state, _, _ = dependencies
    monkeypatch.setattr(workflow, "MAX_AUDIO_SECONDS", 1)
    with pytest.raises(workflow.TranscriptionError, match="^TRANSCRIPTION_DURATION_EXCEEDED$"):
        asyncio.run(workflow.handler(params(), Context()))
    assert state.requests == []
    assert all(not path.exists() for path in state.files)


@pytest.mark.parametrize("segment", [
    {"start": -1, "end": 1, "text": "hello"},
    {"start": 0, "end": float("nan"), "text": "hello"},
    {"start": 0, "end": 0, "text": "hello"},
    {"start": True, "end": 1, "text": "hello"},
    {"start": 0, "end": 99, "text": "hello"},
    {"start": 0, "end": 1, "text": " "},
])
def test_invalid_provider_segments_are_named(dependencies, monkeypatch, segment):
    _, _, Client = dependencies

    async def create(*args, **kwargs):
        return SimpleNamespace(text="hello", language="english", segments=[segment])

    monkeypatch.setattr(Client, "create", create)
    with pytest.raises(workflow.TranscriptionError, match="^TRANSCRIPTION_RESPONSE_INVALID$"):
        asyncio.run(workflow.handler(params(), Context()))


def test_dependency_request_logging_redacts_signed_url(dependencies, monkeypatch, caplog):
    _, Response, _ = dependencies
    original = Response.aiter_bytes

    async def logging_bytes(self, **kwargs):
        logging.getLogger("httpx").info('HTTP Request: GET %s "HTTP/1.1 200 OK"', SIGNED_URL)
        async for data in original(self, **kwargs):
            yield data

    monkeypatch.setattr(Response, "aiter_bytes", logging_bytes)
    with caplog.at_level(logging.INFO):
        result = asyncio.run(workflow.handler(params(), Context()))
    logs_have_no_url = SIGNED_URL not in caplog.text
    logs_have_no_signature = "secret-signature-ber1414" not in caplog.text
    result_is_safe = SIGNED_URL not in repr(result)
    assert logs_have_no_url is True
    assert logs_have_no_signature is True
    assert result_is_safe is True
    assert "[redacted]" in caplog.text


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")
def test_real_ffmpeg_local_wave_with_mock_provider(dependencies, monkeypatch):
    state, _, Client = dependencies
    monkeypatch.undo()
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    monkeypatch.setattr(workflow, "AsyncOpenAI", Client)
    monkeypatch.setattr(workflow, "CHUNK_SECONDS", 1)

    async def download(url, target):
        state.files.append(target)
        with wave.open(str(target), "wb") as output:
            output.setparams((1, 2, 8_000, 0, "NONE", "not compressed"))
            output.writeframes(b"\x00\x00" * 8_000 * 2)

    async def create(self, **kwargs):
        state.requests.append(kwargs)
        path = Path(kwargs["file"].name)
        state.files.append(path)
        with wave.open(str(path), "rb") as recording:
            assert recording.getframerate() == workflow.SAMPLE_RATE
            assert recording.getnchannels() == 1
            assert path.stat().st_size < workflow.MAX_UPLOAD_BYTES
        return SimpleNamespace(text="Hello", language="english", segments=[
            {"start": 0, "end": 0.5, "text": "Hello"}])

    monkeypatch.setattr(workflow, "_download", download)
    monkeypatch.setattr(Client, "create", create)
    result = asyncio.run(workflow.handler(params(language=None), Context()))
    assert [s["startMs"] for s in result["segments"]] == [0, 1000]
    assert len(state.requests) == 2
    assert all(not path.exists() for path in state.files)


@pytest.mark.parametrize("url", [
    "https://MEDIA.example.test:443/object?signature=x",
    "https://MEDIA.example.test:443/object?signature=%78",
    "https://MEDIA.example.test:443/object?signature=%2f%2B%3d",
])
def test_real_httpx_logging_redacts_normalized_signed_urls(monkeypatch, caplog, tmp_path, url):
    # MockTransport runs the real client's URL normalization and INFO logging,
    # while every request remains in-process with no DNS or external network.
    real_client = workflow.httpx.AsyncClient
    requests = []

    def respond(request):
        requests.append(request)
        return workflow.httpx.Response(200, content=b"media")

    def client(**kwargs):
        return real_client(transport=workflow.httpx.MockTransport(respond), **kwargs)

    monkeypatch.setattr(workflow.httpx, "AsyncClient", client)
    with caplog.at_level(logging.INFO):
        asyncio.run(workflow._download(url, tmp_path / "media"))
    logs_are_safe = "signature=" not in caplog.text and "https://" not in caplog.text
    assert logs_are_safe is True
    assert len(requests) == 1
    assert "HTTP Request: GET [redacted]" in caplog.text
    assert (tmp_path / "media").read_bytes() == b"media"


def test_dependency_filter_redacts_cached_exception_and_encoded_url_only_in_scope():
    scope = object()
    redaction = workflow._MediaLogFilter(SIGNED_URL, scope)
    message = "https%3A%2F%2FMEDIA.example.test%3A443%2Fobject%3Fsignature%3Dx"
    record = logging.LogRecord("httpx", logging.INFO, __file__, 1, message, (), None)
    record.exc_text = "https://media.example.test/object?signature=x"
    record.stack_info = record.exc_text
    redaction.filter(record)
    # An unrelated task's record retains its ordinary logging semantics.
    unchanged = record.getMessage() == message
    assert unchanged is True
    token = workflow._MEDIA_LOG_SCOPE.set(scope)
    try:
        redaction.filter(record)
    finally:
        workflow._MEDIA_LOG_SCOPE.reset(token)
    safe = all("signature" not in value and "https" not in value
               for value in (record.getMessage(), record.exc_text, record.stack_info))
    assert safe is True


@pytest.mark.parametrize("duration", [900, 901])
def test_fifteen_minute_boundary_and_three_chunks(dependencies, monkeypatch, duration):
    state, _, _ = dependencies
    # Scale sample rate, not the duration/chunk contract: a 15-minute fixture
    # needs only 3,600 bytes while exercising the real WAV splitting boundary.
    monkeypatch.setattr(workflow, "SAMPLE_RATE", 2)

    async def extract(source, target):
        state.files.append(target)
        with wave.open(str(target), "wb") as output:
            output.setparams((1, 2, workflow.SAMPLE_RATE, 0, "NONE", "not compressed"))
            output.writeframes(b"\x00\x00" * workflow.SAMPLE_RATE * duration)

    monkeypatch.setattr(workflow, "_extract", extract)
    assert workflow.MAX_AUDIO_SECONDS == 900
    assert workflow.CHUNK_SECONDS == 300
    if duration > 900:
        with pytest.raises(workflow.TranscriptionError, match="^TRANSCRIPTION_DURATION_EXCEEDED$"):
            asyncio.run(workflow.handler(params(), Context()))
        assert state.requests == []
    else:
        result = asyncio.run(workflow.handler(params(), Context()))
        assert len(state.requests) == 3
        assert [segment["startMs"] for segment in result["segments"]] == [100, 300100, 600100]
    assert all(not path.exists() for path in state.files)


def test_full_rate_chunk_stays_below_provider_upload_limit():
    assert workflow.SAMPLE_RATE == 16_000
    assert 44 + workflow.CHUNK_SECONDS * workflow.SAMPLE_RATE * 2 < workflow.MAX_UPLOAD_BYTES


def test_ffmpeg_deadline_is_processing_timeout_and_kills_process(monkeypatch, tmp_path):
    class Process:
        returncode = None
        waits = 0
        killed = False

        async def wait(self):
            self.waits += 1
            if self.returncode is None:
                await asyncio.Future()
            return self.returncode

        def kill(self):
            self.killed = True
            self.returncode = -9

    process = Process()

    async def subprocess(*args, **kwargs):
        return process

    monkeypatch.setattr(workflow.asyncio, "create_subprocess_exec", subprocess)
    monkeypatch.setattr(workflow, "FFMPEG_TIMEOUT_SECONDS", 0.01)
    with pytest.raises(workflow.TranscriptionError, match="^TRANSCRIPTION_PROCESSING_TIMEOUT$"):
        asyncio.run(workflow._extract(tmp_path / "media", tmp_path / "audio.wav"))
    assert process.killed is True
    assert process.waits == 2
