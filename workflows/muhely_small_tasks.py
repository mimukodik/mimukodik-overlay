"""Shared model call, prompts, validation, and result shaping for Műhely tasks."""

from __future__ import annotations

import dataclasses
import json
import os
import re
import time
from collections.abc import Mapping
from typing import Any, Literal

from openai import AsyncOpenAI

Task = Literal["cleanup", "title", "summary", "thread_title"]

DEFAULT_MODEL = "gpt-5.6-luna"
MAX_TRANSCRIPT_CHARS = 200_000
MAX_MESSAGE_CHARS = 500
MAX_CLEANUP_OUTPUT_TOKENS = 32_000

_CLIPS_TRANSCRIPT_AGENT_INSTRUCTIONS = "\n".join(
    (
        "Relevant Clips AGENTS.md rules:",
        "- User-facing language calls a recording a Clip.",
        "- Generated titles should be concise, specific, and human-editable.",
        "- Native Web Speech/macOS Speech text is the source transcript; the text model only cleans or titles it.",
        "- Cleanup preserves the speaker's meaning and voice, fixes recognition errors, and must not invent facts.",
    )
)

_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_DUE_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_RESOURCE_RE = re.compile(r"^[a-z][a-z0-9-]*:[a-z][a-z0-9_-]*:.+$")
_KNOWN_ORIGIN_APPS = frozenset(("clips", "plan", "factory", "pult"))


def _client() -> AsyncOpenAI:
    # The workflow owns the one allowed retry, so disable SDK-managed retries.
    # Credentials and routing come from the sandbox environment and proxy.
    return AsyncOpenAI(max_retries=0)


def model_id() -> str:
    configured = os.environ.get("MUHELY_SMALL_TASKS_MODEL")
    return configured.strip() if configured and configured.strip() else DEFAULT_MODEL


def cleanup_max_output_tokens(transcript_length: int) -> int:
    estimated = (transcript_length + 2) // 3 + 512
    return min(MAX_CLEANUP_OUTPUT_TOKENS, max(1_024, estimated))


def max_output_tokens(task: Task, content_length: int) -> int:
    if task == "title":
        return 1_024
    if task == "thread_title":
        return 30
    if task == "summary":
        return 4_096
    return cleanup_max_output_tokens(content_length)


def _value(params: Any, name: str, default: Any = None) -> Any:
    if dataclasses.is_dataclass(params):
        return getattr(params, name, default)
    if isinstance(params, Mapping):
        return params.get(name, default)
    return default


def _validate_optional_prefixed_string(
    value: Any,
    *,
    field: str,
    prefixes: tuple[str, ...],
) -> None:
    if value is None:
        return
    if not isinstance(value, str) or not any(
        value.startswith(prefix) and len(value) > len(prefix) for prefix in prefixes
    ):
        raise ValueError(f"{field} is invalid")


def _validate_origin(value: Any) -> None:
    if not isinstance(value, Mapping):
        raise ValueError("origin is required")
    if value.get("app") not in _KNOWN_ORIGIN_APPS:
        raise ValueError("origin.app must be a known app")

    resource = value.get("resource")
    if resource is not None and (
        not isinstance(resource, str) or _RESOURCE_RE.fullmatch(resource) is None
    ):
        raise ValueError("origin.resource is invalid")

    _validate_optional_prefixed_string(
        value.get("requester"),
        field="origin.requester",
        prefixes=("user-",),
    )
    _validate_optional_prefixed_string(
        value.get("owner_context"),
        field="origin.owner_context",
        prefixes=("team-", "user-"),
    )


def validate_input(task: Task, params: Any) -> str:
    if _value(params, "version") != 1 or isinstance(_value(params, "version"), bool):
        raise ValueError("version must be 1")
    _validate_origin(_value(params, "origin"))

    field = "message" if task == "thread_title" else "transcript"
    content = _value(params, field)
    if not isinstance(content, str) or not content:
        raise ValueError(f"{field} is required")
    cap = MAX_MESSAGE_CHARS if task == "thread_title" else MAX_TRANSCRIPT_CHARS
    if len(content) > cap:
        raise ValueError(f"{field} exceeds {cap} characters")

    if task != "thread_title":
        context = _value(params, "context")
        if context is not None and not isinstance(context, str):
            raise ValueError("context must be a string")
        language = _value(params, "language")
        if language not in (None, "hu", "en"):
            raise ValueError("language must be hu or en")

    return content


def _context_block(context: Any) -> str:
    if not isinstance(context, str) or not context.strip():
        return ""
    return f"\n\n<context>\n{context.strip()}\n</context>"


def build_prompt(task: Task, params: Any, content: str) -> tuple[str | None, str]:
    if task == "thread_title":
        return (
            None,
            "Generate a very short title (3-6 words, no quotes) for a chat that "
            f"starts with this message:\n\n{content}",
        )

    language = _value(params, "language")
    language_hint = f" The transcript language is {language}." if language else ""
    context = _context_block(_value(params, "context"))

    if task == "title":
        system = (
            f"{_CLIPS_TRANSCRIPT_AGENT_INSTRUCTIONS}\n\n"
            "You produce one short, descriptive title for a Clip. The title must "
            "summarize the main subject covered in the transcript, not quote an "
            'opening aside. Ignore conversational setup and filler such as "let me '
            'walk through this", "real quick", "regarding your question", "there are '
            'two things", greetings, hesitation, and other meta commentary. Prefer '
            "the concrete topic, named entities, numbers, product names, and business "
            "terms that explain what the Clip is actually about. Do not use vague "
            'titles built from words like "quick", "thing", "question", "walkthrough", '
            '"scenario", or "discussion" unless they are the real topic. If AGENTS.md '
            "resources are included in <context>, use them only for relevant naming, "
            "terminology, style, and personal/team preferences; personal instructions "
            "win over organization instructions. Output the title only — no quotes, no "
            "preamble, no markdown. Keep it 4-9 words and under 80 characters."
            f"{language_hint}"
        )
        user = (
            "Pick a concise, specific title that summarizes the main subject of this "
            f"transcript:{context}\n\n<transcript>\n{content}\n</transcript>"
        )
        return system, user

    if task == "cleanup":
        system = (
            f"{_CLIPS_TRANSCRIPT_AGENT_INSTRUCTIONS}\n\n"
            "You clean up live speech-recognition transcripts. If AGENTS.md resources "
            "are included in <context>, use them only for relevant cleanup preferences: "
            "vocabulary, casing, punctuation style, formatting style, terminology, "
            "speaker voice, and team/personal conventions; personal instructions win "
            "over organization instructions. Preserve the speaker's meaning and voice. "
            "Fix obvious recognition errors, punctuation, capitalization, and spacing. "
            "Remove false starts and filler when clearly unintentional. Do not add facts. "
            "Output only the cleaned transcript text — no preamble, no markdown."
            f"{language_hint}"
        )
        user = (
            "Clean up this transcript and return only the final text:"
            f"{context}\n\n<transcript>\n{content}\n</transcript>"
        )
        return system, user

    system = f"""You summarize meeting recordings. Output a single JSON object matching this TypeScript type and nothing else:
{{
  "summaryMd": string,            // 2–4 sentence overview in markdown
  "bullets": Array<{{ "text": string }}>,   // 3–8 key points, one fact per bullet
  "actionItems": Array<{{
    "assigneeEmail": string | null, // attendee email (must match one of the attendees provided in <context>) — set to null when the owner is unclear
    "text": string,                 // the action, written as an imperative
    "dueDate"?: string              // ISO date if explicitly mentioned
  }}>
}}
Rules for summaryMd:
- Write it the way the person who made this recording would describe it themselves — plain, direct, and about the subject matter.
- Never narrate the recording from the outside. Do not write "the speaker", "the presenter", "the narrator", "the author", "the team", "the video", "this recording", "this clip", "this meeting", "the discussion covered", or any equivalent framing.
- Lead with the topic, decisions, and specifics. Name a person only when who said or owns something actually matters.
- No praise, no meta commentary about the transcript, no "overall" wrap-up sentence.
Rules for action items:
- Attribute each action item to a specific attendee whenever the transcript makes the owner clear (e.g. "I'll send the deck", "Alice will follow up").
- The "assigneeEmail" MUST be one of the attendee emails listed in the <context> block above — do not invent emails or use display names.
- If an action item's owner is unclear, set "assigneeEmail" to null rather than guessing.
- Do not invent attendees, commitments, or due dates that aren't in the transcript.{language_hint}"""
    user = (
        "Summarize this meeting and extract action items as JSON. Use the attendee "
        f"list in <context> to attribute owners:{context}\n\n"
        f"<transcript>\n{content}\n</transcript>"
    )
    return system, user


def _is_retryable(error: Exception) -> bool:
    status_code = getattr(error, "status_code", None)
    return status_code == 429 or (
        isinstance(status_code, int) and 500 <= status_code <= 599
    )


async def _model_response(
    task: Task,
    *,
    instructions: str | None,
    prompt: str,
    model: str,
    output_tokens: int,
) -> Any:
    request: dict[str, Any] = {
        "model": model,
        "input": prompt,
        "temperature": 0,
        "max_output_tokens": output_tokens,
        "store": False,
    }
    if instructions is not None:
        request["instructions"] = instructions
    if model.startswith(("gpt-5.4", "gpt-5.5", "gpt-5.6")):
        request["reasoning"] = {"effort": "none"}
    if task == "summary":
        request["text"] = {"format": {"type": "json_object"}}

    client = _client()
    for attempt in range(2):
        try:
            return await client.responses.create(**request)
        except Exception as error:
            if attempt == 0 and _is_retryable(error):
                continue
            raise
    raise AssertionError("unreachable")


def _usage(response: Any) -> dict[str, int]:
    usage = getattr(response, "usage", None)
    return {
        "input_tokens": max(0, int(getattr(usage, "input_tokens", 0) or 0)),
        "output_tokens": max(0, int(getattr(usage, "output_tokens", 0) or 0)),
    }


def _strip_envelope(value: str) -> str:
    stripped = value.strip()
    stripped = re.sub(r"^```(?:json|text|markdown)?\s*", "", stripped, flags=re.I)
    return re.sub(r"\s*```$", "", stripped, flags=re.I).strip()


def _summary_result(raw: str) -> tuple[str, list[dict[str, str]], list[dict[str, str]]]:
    try:
        parsed = json.loads(_strip_envelope(raw))
    except (TypeError, json.JSONDecodeError):
        return _strip_envelope(raw), [], []
    if not isinstance(parsed, Mapping):
        raise ValueError("summary response must be an object")

    summary_md = parsed.get("summaryMd", "")
    if not isinstance(summary_md, str):
        raise ValueError("summaryMd must be a string")

    bullets: list[dict[str, str]] = []
    raw_bullets = parsed.get("bullets", [])
    if isinstance(raw_bullets, list):
        for bullet in raw_bullets:
            text = bullet if isinstance(bullet, str) else (
                bullet.get("text", "") if isinstance(bullet, Mapping) else ""
            )
            if isinstance(text, str) and text.strip():
                bullets.append({"text": text.strip()})

    action_items: list[dict[str, str]] = []
    raw_actions = parsed.get("actionItems", [])
    if isinstance(raw_actions, list):
        for action in raw_actions:
            if not isinstance(action, Mapping):
                continue
            text = action.get("text")
            if not isinstance(text, str) or not text.strip():
                continue
            shaped = {"text": text.strip()}
            email = action.get("assigneeEmail")
            if isinstance(email, str) and _EMAIL_RE.fullmatch(email.strip()):
                shaped["assigneeEmail"] = email.strip()
            due_date = action.get("dueDate")
            if isinstance(due_date, str) and _DUE_DATE_RE.fullmatch(due_date):
                shaped["dueDate"] = due_date
            action_items.append(shaped)

    return summary_md.strip(), bullets, action_items


def _shape_result(task: Task, raw: str, model: str, usage: dict[str, int]) -> dict[str, Any]:
    text = _strip_envelope(raw)
    if not text:
        raise RuntimeError("model returned empty text")

    base: dict[str, Any] = {
        "version": 1,
        "task": task,
        "model": model,
        "usage": usage,
    }
    if task == "cleanup":
        return {**base, "cleanedText": text}
    if task == "title":
        return {**base, "title": text[:80].strip()}
    if task == "thread_title":
        title = text.strip('"\'').strip()
        title = " ".join(title.split()[:6])
        return {**base, "title": title}

    summary_md, bullets, action_items = _summary_result(text)
    return {
        **base,
        "summaryMd": summary_md,
        "bullets": bullets,
        "actionItems": action_items,
    }


async def run_task(task: Task, params: Any) -> dict[str, Any]:
    content = validate_input(task, params)
    model = model_id()
    instructions, prompt = build_prompt(task, params, content)
    response = await _model_response(
        task,
        instructions=instructions,
        prompt=prompt,
        model=model,
        output_tokens=max_output_tokens(task, len(content)),
    )
    status = getattr(response, "status", "completed")
    if status != "completed":
        raise RuntimeError("model response was incomplete")
    return _shape_result(task, getattr(response, "output_text", ""), model, _usage(response))


async def run_workflow(task: Task, params: Any, ctx: Any) -> dict[str, Any]:
    started = time.monotonic()
    result = await ctx.step("model", lambda: run_task(task, params))
    content_field = "message" if task == "thread_title" else "transcript"
    content = _value(params, content_field, "")
    ctx.log(
        "muhely_small_task_completed",
        task=task,
        transcript_chars=len(content) if isinstance(content, str) else 0,
        model=result["model"],
        latency_ms=round((time.monotonic() - started) * 1_000),
        usage=result["usage"],
    )
    return result
