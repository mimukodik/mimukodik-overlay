#!/usr/bin/env python3
"""Generate the own-element Markdown inventory from JSON (Python 3.9+, stdlib).

Run from any directory:
  python3 ui-elements.py
  python3 ui-elements.py --check
  python3 ui-elements.py --input inventory.json --out inventory.md --skill-root skill/

Defaults resolve from this script, not the caller's working directory:
assets/ui-elements.json -> references/ui-elements.md. Edit only the JSON data;
the script validates it completely before replacing the Markdown atomically.
--check compares exact UTF-8 bytes without writing; it detects a missing file.

Schema 1: {schema_version: 1, elements: [...]}. Each element has exactly id, name,
category, variant, status, description, content_fields, call and sources.
IDs are lowercase dot-separated identifiers; all descriptive strings are nonempty.
content_fields lists distinct recording-time text parameter names, not their values.
status is available (nonempty current call, >=1 source) or planned (null call).
sources lists distinct POSIX file paths within skill-root, with no absolute/.. paths.
Unknown fields, duplicate JSON keys/IDs and invalid references are errors.

stdout: one bounded JSON result with ok, command, elements, input/output paths and
changed or stale; errors have ok:false and error (at most 1000 characters).
Exit 0: generated/current; 1: stale/missing Markdown in --check; 2: invalid data/I/O.
--help and argument syntax errors use argparse's human-readable output.
No network, runtime effects or recording API resolution; IDs are inventory names.
"""
import argparse
import html
import json
import os
from pathlib import Path, PurePosixPath
import re
import tempfile
from urllib.parse import quote

SKILL_ROOT = Path(__file__).resolve().parent.parent
FIELDS = {"id", "name", "category", "variant", "status", "description",
          "content_fields", "call", "sources"}
ID = re.compile(r"[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)+")
PARAMETER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: " + key)
        result[key] = value
    return result


def text(value, context):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(context + " must be a nonempty string")
    return value


def string_list(value, context):
    if not isinstance(value, list):
        raise ValueError(context + " must be a list")
    for item in value:
        text(item, context + " item")
    if len(value) != len(set(value)):
        raise ValueError(context + " must contain unique values")
    return value


def validate(data, skill_root):
    if not isinstance(data, dict) or set(data) != {"schema_version", "elements"}:
        raise ValueError("root fields must be schema_version and elements")
    if type(data["schema_version"]) is not int or data["schema_version"] != 1:
        raise ValueError("schema_version must be integer 1")
    elements = data["elements"]
    if not isinstance(elements, list) or not elements:
        raise ValueError("elements must be a nonempty list")
    identifiers = set()
    root = skill_root.resolve()
    for index, item in enumerate(elements):
        context = "element " + str(index)
        if not isinstance(item, dict) or set(item) != FIELDS:
            raise ValueError(context + " has missing or unknown fields")
        for key in ("id", "name", "category", "variant", "description"):
            text(item[key], context + "." + key)
        if not ID.fullmatch(item["id"]):
            raise ValueError(context + ".id must be a lowercase dotted identifier")
        if item["id"] in identifiers:
            raise ValueError("duplicate element id: " + item["id"])
        identifiers.add(item["id"])
        if item["status"] not in ("available", "planned"):
            raise ValueError(context + ".status must be available or planned")
        fields = string_list(item["content_fields"], context + ".content_fields")
        if any(not PARAMETER.fullmatch(field) for field in fields):
            raise ValueError(context + ".content_fields must contain parameter names")
        sources = string_list(item["sources"], context + ".sources")
        for source in sources:
            path = PurePosixPath(source)
            if path.is_absolute() or ".." in path.parts or "\\" in source:
                raise ValueError(context + ".sources must stay within the skill")
            resolved = (root / source).resolve()
            if root not in resolved.parents or not resolved.is_file():
                raise ValueError(context + ".sources file is missing or outside the skill: " + source)
        if item["status"] == "available":
            text(item["call"], context + ".call")
            if not sources:
                raise ValueError(context + ": available elements need a source")
        elif item["call"] is not None:
            raise ValueError(context + ": planned elements cannot claim a current call")
    return elements


def cell(value):
    """Render literal text in a GFM table, keeping pipes/newlines inside one cell."""
    value = html.escape(" ".join(value.splitlines()), quote=False)
    value = value.replace("\\", "\\\\").replace("|", "&#124;")
    return re.sub(r"([`*_~\[\]])", r"\\\1", value)


def relative_link(path, output):
    return quote(Path(os.path.relpath(path, output.parent)).as_posix(), safe="/.-_")


def render(elements, source, output, skill_root):
    rows = [
        "# Saját elemjegyzék", "",
        "<!-- Generated by scripts/ui-elements.py. Edit the JSON source and regenerate. -->", "",
        "- [Használat](#használat)", "- [Elemek](#elemek)", "- [Frissítés](#frissítés)", "",
        "## Használat", "",
        "Az elem-ID a típus vagy változat neve. A cím és a konkrét szöveg felvételenként",
        "külön kerül a storyboardba; a szövegmezők oszlopa a paraméterneveket sorolja fel.",
        "Például `opening.problem` a piros probléma-nyitókártya: `title` a fejléc címe,",
        "`problem` a gépelt problémaszöveg. Az `issue` kulcs is szükséges az introhoz.",
        "Az ID nem új futásidejű API; a hívás oszlop a mai storyboard-/oldal-API-t vagy",
        "befejező parancsot mutatja. A tervezett elemekhez még nincs használható hívás.", "",
        "Minden vizuális elem élőben, az oldalon készül. A hangot az eseménynaplóból",
        "keveri hozzá a befejező script. A scriptfejlécek dokumentálják a teljes API-t.",
        "Az upstream animációkatalógus külön jegyzék; egy referencia nem jelent kész",
        "helyi képességet. Az elérhetőség nem helyettesíti egy fejlesztés jóváhagyását.", "",
        "## Elemek", "",
        "| ID | Elem | Kategória | Változat | Állapot | Leírás | Szövegmezők | Jelenlegi hívás | Forrás |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for item in elements:
        sources = ", ".join(
            "[" + cell(Path(path).name) + "](" +
            relative_link(skill_root / path, output) + ")" for path in item["sources"])
        status = "Elérhető" if item["status"] == "available" else "Tervezett"
        values = [cell(item[key]) for key in ("id", "name", "category", "variant")]
        values.extend([status, cell(item["description"]),
                       ", ".join("`" + name + "`" for name in item["content_fields"]) or "—",
                       cell(item["call"]) if item["call"] is not None else "Még nincs",
                       sources or "—"])
        rows.append("| " + " | ".join(values) + " |")
    rows.extend([
        "", "## Frissítés", "",
        "Az elemadatok egyetlen szerkesztendő forrása a [JSON](" +
        relative_link(source, output) + "). A Markdown-t ne szerkeszd kézzel.", "",
        "A skill mappájából:", "", "```sh",
        "python3 scripts/ui-elements.py",
        "python3 scripts/ui-elements.py --check", "```", "",
        "A normál futás validál, majd generál; `--check` csak ellenőriz, és eltérésnél",
        "1-es kóddal kilép. A CI a generált Markdown és a JSON egyezését is ellenőrzi.",
        "Hibás adat nem írja felül a meglévő Markdown-t.", "",
        "JSON-mezők: `schema_version: 1`, `elements` tömb; minden elemhez `id`, `name`,",
        "`category`, `variant`, `status`, `description`, `content_fields`, `call`, `sources`.",
        "`status`: `available` vagy `planned`; tervezettnél `call: null`.",
        "`sources`: a skillhez képest relatív, létező fájlok. A script modulfejléce",
        "tartalmazza a teljes adat- és parancsszerződést.", "",
    ])
    return "\n".join(rows)


def write_atomic(output, content):
    descriptor, temporary = tempfile.mkstemp(prefix=".ui-elements-", dir=output.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
        os.chmod(temporary, 0o644)
        os.replace(temporary, output)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input", type=Path, default=SKILL_ROOT / "assets/ui-elements.json")
    parser.add_argument("--out", type=Path, default=SKILL_ROOT / "references/ui-elements.md")
    parser.add_argument("--skill-root", type=Path, default=SKILL_ROOT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        source, output, root = args.input.resolve(), args.out.resolve(), args.skill_root.resolve()
        if source == output:
            raise ValueError("input and output must be different files")
        data = json.loads(source.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
        elements = validate(data, root)
        content = render(elements, source, output, root)
        existing = output.read_bytes() if output.exists() else None
        changed = existing != content.encode("utf-8")
        report = {"ok": True, "command": "check" if args.check else "generate",
                  "elements": len(elements), "input": str(source), "output": str(output)}
        if args.check:
            report.update(ok=not changed, stale=changed)
        else:
            if changed:
                write_atomic(output, content)
            report["changed"] = changed
        print(json.dumps(report, ensure_ascii=False))
        return 1 if args.check and changed else 0
    except (OSError, ValueError, UnicodeError, RuntimeError) as error:
        print(json.dumps({"ok": False, "error": str(error)[:1000]}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
