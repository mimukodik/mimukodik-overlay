"""Build docs/prompts.html and docs/story.html.

The English texts are the golden files of the tests
(workflows/tests/golden/mi_issue_forge), so the pages show exactly what the
code produces. The Hungarian column comes from docs/hu.json, one entry per
prose unit (a run of non-blank lines outside code fences); code blocks and
JSON are shown once, untranslated. Page text around them comes from the
templates and JSON files next to this script.

    python workflows/mi_issue_forge/docs/build_docs.py          # write the pages
    python workflows/mi_issue_forge/docs/build_docs.py --check  # fail if stale

The docs test runs the check, and also fails when a unit has no translation
or a translation is no longer used.
"""

from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent
GOLDEN = DOCS.parents[1] / "tests" / "golden" / "mi_issue_forge"
PAGES = {"prompts.html": "_prompts.template.html", "story.html": "_story.template.html"}


def segments(text: str) -> list[tuple[str, str]]:
    """("prose", unit) and ("code", block) parts of a text, in order."""
    out: list[tuple[str, str]] = []
    prose: list[str] = []
    code: list[str] = []
    fence = 0

    def flush() -> None:
        if prose:
            out.append(("prose", "\n".join(prose)))
            prose.clear()

    for line in text.split("\n"):
        opening = re.match(r"^\s*(?:[-+*]\s+)?(`{3,})", line)
        closing = re.fullmatch(r"\s*(`{3,})\s*", line)
        if fence:
            if closing and len(closing.group(1)) >= fence:
                code.append(line)
                out.append(("code", "\n".join(code)))
                code.clear()
                fence = 0
            else:
                code.append(line)
        elif opening:
            flush()
            code.append(line)
            fence = len(opening.group(1))
        elif line.strip():
            prose.append(line)
        else:
            flush()
    flush()
    return out


def needs_translation(unit: str) -> bool:
    """A unit needs Hungarian when it has words outside code spans and URLs."""
    text = re.sub(r"`[^`]*`", "", unit)
    text = re.sub(r"https?://\S+", "", text)
    return bool(re.search(r"[A-Za-z]{2,}", text))


def golden_texts() -> dict[str, str]:
    return {
        str(p.relative_to(GOLDEN)): p.read_text(encoding="utf-8")
        for p in sorted(GOLDEN.rglob("*"))
        if p.suffix in (".txt", ".md")
    }


def units_in_use() -> set[str]:
    return {
        unit
        for text in golden_texts().values()
        for kind, unit in segments(text)
        if kind == "prose" and needs_translation(unit)
    }


def translations() -> dict[str, str]:
    data = json.loads((DOCS / "hu.json").read_text(encoding="utf-8"))
    return {entry["en"]: entry["hu"] for entry in data}


def inline(text: str) -> str:
    """Escape a caption and turn `code` spans into <code> elements."""
    parts = html.escape(text).split("`")
    return "".join(f"<code>{p}</code>" if i % 2 else p for i, p in enumerate(parts))


def side_by_side(text: str, hu: dict[str, str]) -> str:
    rows = [
        '<div class="row head"><span>Eredeti (angol)</span><span>Magyar fordítás</span></div>'
    ]
    for kind, part in segments(text):
        esc = html.escape(part)
        if kind == "code":
            rows.append(f'<div class="row code"><pre>{esc}</pre></div>')
        else:
            other = html.escape(hu.get(part, part)) if needs_translation(part) else esc
            rows.append(
                f'<div class="row"><pre class="en">{esc}</pre><pre class="hu">{other}</pre></div>'
            )
    return '<div class="pair">' + "\n".join(rows) + "</div>"


def prompts_meta() -> dict:
    return json.loads((DOCS / "prompts-meta.json").read_text(encoding="utf-8"))


def prompts_toc() -> str:
    meta = prompts_meta()
    links = [f'<a href="#{r["id"]}">{r["title"]}</a>' for r in meta["roles"]]
    links.append(f'<a href="#comments">{meta["comments_title"]}</a>')
    return "".join(links)


def prompts_content(hu: dict[str, str]) -> str:
    meta = prompts_meta()
    texts = golden_texts()
    sections = []
    for role in meta["roles"]:
        sources = "".join(f"<li>{s}</li>" for s in role["sources"])
        sections.append(
            f'<section id="{role["id"]}"><h2>{role["title"]}</h2>'
            f'<p class="lead">{role["lead"]}</p><ul class="src">{sources}</ul>'
            f"{side_by_side(texts[role['file']], hu)}</section>"
        )
    comments = []
    for item in meta["comments"]:
        comments.append(
            f"<h3>{item['title']}</h3>{side_by_side(texts[item['file']], hu)}"
        )
    sections.append(
        f'<section id="comments"><h2>{meta["comments_title"]}</h2>'
        f'<p class="lead">{meta["comments_lead"]}</p>{"".join(comments)}</section>'
    )
    return "\n".join(sections)


def story_content(hu: dict[str, str]) -> str:
    captions = json.loads((DOCS / "story-captions.json").read_text(encoding="utf-8"))
    index = json.loads((GOLDEN / "story" / "index.json").read_text(encoding="utf-8"))
    texts = golden_texts()
    steps = []
    for n, entry in enumerate(index, 1):
        caption = captions[entry["file"]]
        steps.append(
            f'<section class="step {entry["kind"]}" id="step-{n}">'
            f'<h2><span class="num">{n}</span> {inline(caption["title"])}</h2>'
            f'<p class="lead">{inline(caption["note"])}</p>'
            f"{side_by_side(texts[entry['file']], hu)}</section>"
        )
    return "\n".join(steps)


def style() -> str:
    flow = (DOCS / "flow.html").read_text(encoding="utf-8")
    start = flow.index("<style>")
    end = flow.index("</style>") + len("</style>")
    return flow[start:end]


def build() -> dict[str, str]:
    hu = translations()
    content = {"prompts.html": prompts_content(hu), "story.html": story_content(hu)}
    pages = {}
    for page, template in PAGES.items():
        text = (DOCS / template).read_text(encoding="utf-8")
        pages[page] = (
            text.replace("<!--STYLE-->", style())
            .replace("<!--TOC-->", prompts_toc())
            .replace("<!--CONTENT-->", content[page])
        )
    return pages


def main(argv: list[str]) -> int:
    pages = build()
    stale = [
        name
        for name, text in pages.items()
        if not (DOCS / name).exists()
        or (DOCS / name).read_text(encoding="utf-8") != text
    ]
    if "--check" in argv:
        if stale:
            print("stale pages: " + ", ".join(stale), file=sys.stderr)
            return 1
        return 0
    for name, text in pages.items():
        (DOCS / name).write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
