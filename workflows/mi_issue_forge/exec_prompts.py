"""Stage 2 (execution) prompts: assembly, recognition, meta read-back, reply parsers, program texts.

Pure, like ``prompts.py``, which stays untouched. This module imports ``normalize``, ``F`` and
``PromptFilesError`` from it and keeps every stage-2 name under the ``exec`` prefix.

``exec_fill`` is a 1:1 port of ``stage-2/tools/assemble.py`` from the spec package. Its output must
stay byte-equal to the ``golden_execute/`` fixtures, which are produced by the unmodified reference
script and never by this module. One deliberate difference, which no golden can see: the reference
substitutes the placeholders one after another and then asserts that no ``{{`` is left, so a person's
request that contains ``{{`` would stop every prompt of that issue. Here the placeholders are
substituted in one pass and the guard looks at the template, so a value is never read as a template.

The program keeps no state: ``parse_exec_prompt`` reads the PR, the commit, the round, the first new
finding number, the passed finding ids and the "was there a request" bit back from the posted prompt
body. The wording the patterns rely on is pinned by tests against the files.

BER-980 E19 redesign (S1): two program paragraphs are written into the filled values and read back like the rest, so the
program still keeps no state. The stop line (D-38) says where and why the previous step stopped, before the request
blocks of a continued step (``ExecContext.stopped``, ``PromptMeta.stopped``). The send-back paragraph "Fix this first
(try n of 3)" (D-28..D-32) closes a prompt that sends the same step back to Pixi (``ExecContext.fix_first``,
``PromptMeta.fix_first``). The reply readers say what exactly is wrong with a reply (``problem``, D-30), and read the pull
request link of a Needs human reply (D-36). The prompt files themselves do not change.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from mi_issue_forge.prompts import (
    BAD_LINE_MAX,
    GUIDE_FILES,
    LANGUAGES,
    TRUNCATED_SUFFIX,
    F,
    PromptFilesError,
    ReplyProblem,
    first_line_re,
    json_reply,
    json_reply_prompt,
    normalize,
    one_line,
    reply_format_path,
    review_method_path,
)

EXEC_KINDS = ("implement", "pr_review", "fix")
FILE_STEM = {"implement": "implement", "pr_review": "code-review", "fix": "fix"}
# The name of the kind in the package script and in the example files ("review" in the package).
ASSEMBLE_KIND = {"implement": "implement", "pr_review": "review", "fix": "fix"}
HEAD_CHARS = 80


# --- files -------------------------------------------------------------------


@dataclass(frozen=True)
class ExecTexts:
    files: Mapping[str, str]
    sha256: Mapping[str, str]


def exec_expected_paths() -> list[str]:
    return [f"execute/{FILE_STEM[kind]}.{lang}.md" for kind in EXEC_KINDS for lang in LANGUAGES]


def load_exec_texts(data_dir: Path) -> ExecTexts:
    """Read the 6 data files as bytes, decode UTF-8, translate no newlines."""
    files: dict[str, str] = {}
    digests: dict[str, str] = {}
    for rel in exec_expected_paths():
        try:
            raw = (data_dir / rel).read_bytes()
            files[rel] = raw.decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise PromptFilesError(f"{rel}: {type(exc).__name__}") from exc
        digests[rel] = hashlib.sha256(raw).hexdigest()
    return ExecTexts(files=files, sha256=digests)


# --- assembly (port of tools/assemble.py) ------------------------------------

ASSEMBLY_TEXT: dict[str, dict[str, str]] = {
    "en": {
        "verify_preview": (
            "Verify on the preview, {preview}; first make sure it serves the pull request's last "
            "commit, using the repository's wait command where it has one."
        ),
        "verify_none": "This repository has no preview: run the app and the tests in your sandbox.",
        # DECISION (BER-980 E19 redesign, user 2026-10-20): the review prompt names Pixi's reason when the implement
        # reply said "Preview: None: <why>" (TECH-B7 C, D-57). {why} is the reason as Pixi wrote it.
        "verify_none_why": (
            "There is no preview for this pull request (Pixi: {why}): run the app and the tests in your sandbox."
        ),
        "rule_first": "Report every finding you have.",
        # DECISION (BER-985, owner answer to Q19 of the build round, 2026-10-21): a later review reports every new finding; only a blocking one starts a round.
        "rule_later": (
            "This is not the first review: report every new finding, as blocking or non-blocking; "
            "only a blocking finding starts a new round."
        ),
        "request_head": (
            "Sent back by {name} on {date}, with the request below. Follow it; where it conflicts "
            "with the description, the request wins:"
        ),
        # DECISION (BER-980 M2, user 2026-10-20): a continuation after pixi-needs-human is no send-back.
        "answer_head": (
            "Answered by {name} on {date}, with the request below. Follow it; where it conflicts "
            "with the description, the request wins:"
        ),
        "fix_answer": "Fix: {status} — {note}",
        "none": "- None",
        # DECISION (BER-980 E19 redesign, user 2026-10-20): where and why the previous step stopped (D-38).
        "stopped_head": "The previous {step} step stopped on this: {reason}. The request below answers it.",
        "stopped_pixi": 'Pixi replied "Needs human: {text}"',
        "stopped_review": 'the reviewer replied "Blocked by: {text}"',
        "stopped_program": 'the program wrote "{text}"',
        # DECISION (BER-980 E19 redesign, user 2026-10-20): the closing paragraph of a send-back (D-28..D-32).
        "fix_first": "Fix this first (try {n} of {max}): {text}",
        # DECISION (BER-985, D-64): a retry of a merge-gate send-back keeps the gate sentence and adds the retry's own
        # sentence after it, so the prompt names both and the program still reads the gate code back from it.
        "fix_first_also": " Also: {text}",
        # DECISION (BER-980 D-96, TEMPORARY, owner 2026-10-22 00:07:12 Budapest): the values of the placeholders that a
        # repository in GUIDES_REPOS changes. The first five are what the prompt files said before the setting, byte for byte,
        # and what every other repository still gets.
        "implement_verify_on": (
            "Where the repository has a preview, deploy the pull request's preview as your drill describes and verify "
            "there; where it has none, run the app and the tests in your sandbox."
        ),
        "implement_verify_stop": "If the preview can't be deployed (for example every preview slot is taken), reply Needs human.",
        "fix_verify_stop": "If the preview can't be deployed, reply Needs human.",
        "implement_preview_link": ", with the preview link added once the preview runs",
        "preview_rule": 'In Preview, write the preview URL, or "None: <why this repository has no preview>".',
        # The listed repository's values (owner 2026-10-22, no precedence clause: the repository tells how to work).
        "develop_guide": f"Read {GUIDE_FILES['develop']} first and work as it says. ",
        "implement_verify_guide": f"Verify as {GUIDE_FILES['test']} says.",
        "guide_verify": (
            f"Verify without a preview: start and check the app, in a browser too, as {GUIDE_FILES['test']} says."
        ),
        "guide_verify_stop": (
            f"If {GUIDE_FILES['test']} is missing, or the app does not start as it says, reply Needs human."
        ),
        "guide_preview_rule": 'In Preview, write "None: verified locally as HOW_TO_TEST says".',
        # DECISION (BER-980, D-96, 2026-10-22): the review puts the whole guides folder back as it is on the pull request's base
        # branch before any subagent reads or runs a file in it: the HOW_TO files may point to other files and scripts in the
        # folder, which would otherwise come from the pull request's own checkout, and a pull request must not be able to
        # rewrite the method or the scripts of its own review. A no-overlay restore (git restore --source ... --staged
        # --worktree) is used so files the pull request added are removed too; the diff is then read from the commits
        # (base...HEAD), because the working tree no longer shows the pull request's guide changes. git restore exits 0 and
        # deletes the folder when the base branch lacks it, so the reviewer checks with ls-tree first and stops on a failed
        # restore. The fix and implement
        # prompts work on Pixi's own branch and keep reading its guides.
        "review_guide": (
            " Then, before any subagent reads or runs a file in .agents/guides, put that folder back as it is on the pull "
            "request's base branch. First check that the base branch has it: git ls-tree -d origin/<base branch> "
            ".agents/guides prints a line; if it prints nothing, reply Needs human. Then run git restore "
            "--source=origin/<base branch> --staged --worktree .agents/guides; if it fails, reply Needs human. This is not a "
            "change to the pull request: don't commit it. It leaves the pull request's commits as they are, so every "
            "subagent reads the diff from the commits, git diff origin/<base branch>...HEAD, where the pull request's own "
            "changes to the folder stay and are reviewed like any other change. "
            f"Read {GUIDE_FILES['review']}: the same four subagents follow it too, with the files it points to. Every "
            f"subagent that runs the app starts and checks it as the base branch's {GUIDE_FILES['test']} says. When the "
            "review is done, whatever your verdict, put the pull request's copy back: git restore --source=HEAD --staged "
            "--worktree .agents/guides."
        ),
        "review_guide_verify": (
            f"Verify without a preview: start and check the app, in a browser too, as the base branch's {GUIDE_FILES['test']} says."
        ),
    },
    "hu": {
        "verify_preview": (
            "A preview-n ellenőrizz: {preview}; előbb győződj meg róla, hogy a pull request utolsó "
            "commitját szolgálja ki, ahol van, a repó várakozó parancsával."
        ),
        "verify_none": (
            "Ennek a repónak nincs preview-ja: a sandboxodban futtasd az alkalmazást és a teszteket."
        ),
        "verify_none_why": (
            "Ehhez a pull requesthez nincs preview (Pixi: {why}): a sandboxodban futtasd az alkalmazást és a teszteket."
        ),
        "rule_first": "Minden hibát jelezz, amelyet találsz.",
        "rule_later": (
            "Ez nem az első review: minden új hibát jelezz, blokkolóként vagy nem blokkolóként; "
            "új kört csak a blokkoló indít."
        ),
        "request_head": (
            "Visszaküldte: {name}, {date}. A kérése az alábbi; kövesd, és ahol ellentmond a leírásnak, "
            "a kérés az irányadó:"
        ),
        "answer_head": (
            "Válaszolt: {name}, {date}. A kérése az alábbi; kövesd, és ahol ellentmond a leírásnak, "
            "a kérés az irányadó:"
        ),
        "fix_answer": "Javítás válasza: {status} — {note}",
        "none": "- Nincs",
        "stopped_head": "Az előző {step} lépés ezen állt meg: {reason}. Az alábbi kérés erre válaszol.",
        "stopped_pixi": "Pixi ezt válaszolta: „Needs human: {text}”",
        "stopped_review": "a reviewer ezt válaszolta: „Blocked by: {text}”",
        "stopped_program": "a program ezt írta: „{text}”",
        "fix_first": "Ezt javítsd először ({n}/{max}. próba): {text}",
        "fix_first_also": " Továbbá: {text}",
        "implement_verify_on": (
            "Ahol a repónak van preview-ja, a pull request preview-ját a szállítási rended szerint telepítsd, és ott "
            "ellenőrizz; ahol nincs, a sandboxodban futtasd az alkalmazást és a teszteket."
        ),
        "implement_verify_stop": "Ha a preview nem telepíthető (például minden preview-hely foglalt), Needs human választ adj.",
        "fix_verify_stop": "Ha a preview nem telepíthető, Needs human választ adj.",
        "implement_preview_link": ", és tedd bele a preview linkjét, amint a preview fut",
        "preview_rule": 'A Preview értékébe a preview URL-jét írd, vagy azt, hogy "None: <miért nincs ennek a repónak preview-ja>".',
        "develop_guide": f"Előbb olvasd el a {GUIDE_FILES['develop']} fájlt, és aszerint dolgozz. ",
        "implement_verify_guide": f"Úgy ellenőrizz, ahogy a {GUIDE_FILES['test']} mondja.",
        "guide_verify": (
            f"Preview nélkül ellenőrizz: az alkalmazást úgy indítsd és ellenőrizd, böngészőben is, ahogy a "
            f"{GUIDE_FILES['test']} mondja."
        ),
        "guide_verify_stop": (
            f"Ha a {GUIDE_FILES['test']} nincs meg, vagy az alkalmazás nem indul el úgy, ahogy leírja, Needs human "
            "választ adj."
        ),
        # The hu prompts keep the format keywords and values in English.
        "guide_preview_rule": 'A Preview értékébe ezt írd: "None: verified locally as HOW_TO_TEST says".',
        # DECISION (BER-980, D-96, 2026-10-22): see the en text: the whole guides folder comes from the base branch.
        "review_guide": (
            " Utána, mielőtt bármelyik subagent olvasna vagy futtatna egy fájlt a .agents/guides mappából, állítsd vissza a "
            "mappát úgy, ahogy a pull request alapágán van. Előbb nézd meg, hogy az alapágon megvan-e: a git ls-tree -d "
            "origin/<alapág> .agents/guides kiír egy sort; ha semmit nem ír ki, Needs human választ adj. Utána futtasd: git "
            "restore --source=origin/<alapág> --staged --worktree .agents/guides; ha hibát ad, Needs human választ adj. Ez "
            "nem a pull request változtatása: ne commitold. A pull request commitjait nem érinti, ezért minden subagent a "
            "commitokból olvassa a diffet (git diff origin/<alapág>...HEAD): a pull request saját változásai a mappában ott "
            "maradnak, ott nézd át őket, mint bármely más változást. "
            f"Olvasd el a {GUIDE_FILES['review']} fájlt: ugyanez a négy subagent ezt is követi, a benne hivatkozott "
            "fájlokkal együtt. Minden subagent, amely futtatja az alkalmazást, úgy indítja és ellenőrzi, ahogy az alapág "
            f"{GUIDE_FILES['test']} fájlja mondja. A review végén, bármi a döntésed, tedd vissza a pull request "
            "példányát: git restore --source=HEAD --staged --worktree .agents/guides."
        ),
        "review_guide_verify": (
            f"Preview nélkül ellenőrizz: az alkalmazást úgy indítsd és ellenőrizd, böngészőben is, ahogy az alapág "
            f"{GUIDE_FILES['test']} fájlja mondja."
        ),
    },
}
# The placeholders each exec prompt must contain. Several of them (develop_guide, verify_on, verify_stop, preview_link,
# preview_rule, review_guide) take a different text when the repository has guides, and an empty or the older text when it
# has none; reply_format is the path of the step's reply format file.
PLACEHOLDERS = {
    "implement": (
        "human_request", "reply_format", "develop_guide", "verify_on", "verify_stop", "preview_link", "preview_rule"
    ),
    "pr_review": (
        "pr_url", "head_sha", "round", "human_request", "review_method", "reply_format", "review_guide", "verify_on",
        "previous_findings", "new_findings_rule", "next_finding",
    ),
    "fix": (
        "pr_url", "round", "human_request", "reply_format", "develop_guide", "findings", "verify_on", "verify_stop",
        "preview_rule",
    ),
}

# DECISION (BER-980 E19 redesign, user 2026-10-20): the step names in "The previous {step} step" (D-38).
STEP_ADJ: dict[str, dict[str, str]] = {
    "en": {"implement": "implement", "pr_review": "review", "fix": "fix"},
    "hu": {"implement": "megvalósítási", "pr_review": "review", "fix": "javítási"},
}
STOP_SOURCES = ("pixi", "review", "program")
STOP_REASON_MAX = 500  # characters of the reason in the stop line (K5)

# DECISION (BER-980 E19 redesign, user 2026-10-20): what exactly is wrong with a reply that cannot be read: the value
# of {problem} in the "format" send-back (D-30). Every key is set by one of the reply readers.
REPLY_PROBLEM_TEXT: dict[str, dict[str, str]] = {
    "en": {
        "empty": "the reply is empty",
        "truncated": "the reply is too large to be read whole (over 1 MiB)",
        "wrong_step": "it is the reply of another step (it has {keywords})",
        "missing": "{keyword} is missing",
        "twice": "{keyword} appears twice",
        "order": "the lines are not in this order: {expected}",
        "risk_basis_empty": "the Risk basis is empty",
        "bad_line": "this line cannot be read: {line}",
        "previous_ids": "the earlier findings must be {expected}, the reply has {got}",
        "new_ids": "the new findings must be numbered on from {from}",
        "verdict_mismatch": "the verdict {verdict} does not match the findings",
        "fix_ids": "the fixed findings must be {expected}, the reply has {got}",
        "request_line": "the Request entry must answer {expected}",
        "pr_line": "the PR: line cannot be read",
        "preview_line": "the Preview: line cannot be read",
        "ci_line": "the CI: line cannot be read",
        # the problems of a reply that must end with one json block
        "no_block": "the reply does not end with a ```json block",
        "after_block": "there is text after the ```json block: {line}",
        "bad_json": "the ```json block is not a JSON object: {error}",
        "unknown_key": "the block has a key the format does not have: {keyword}",
        "bad_value": "the value of {keyword} cannot be read: {value}",
    },
    "hu": {
        "empty": "a válasz üres",
        "truncated": "a válasz túl nagy ahhoz, hogy egészben olvasható legyen (1 MiB fölötti)",
        "wrong_step": "egy másik lépés válasza (ez áll benne: {keywords})",
        "missing": "hiányzik: {keyword}",
        "twice": "a(z) {keyword} kétszer szerepel",
        "order": "a sorok nem ebben a sorrendben állnak: {expected}",
        "risk_basis_empty": "a Risk basis üres",
        "bad_line": "ez a sor nem olvasható: {line}",
        "previous_ids": "a korábbi hibák: {expected}, a válaszban: {got}",
        "new_ids": "az új hibákat {from}-tól tovább kell számozni",
        "verdict_mismatch": "a(z) {verdict} ítélet nem egyezik a hibákkal",
        "fix_ids": "a javítandó hibák: {expected}, a válaszban: {got}",
        "request_line": "a Request bejegyzésnek erre kell válaszolnia: {expected}",
        "pr_line": "a PR: sor nem olvasható",
        "preview_line": "a Preview: sor nem olvasható",
        "ci_line": "a CI: sor nem olvasható",
        "no_block": "a válasz nem ```json blokkal végződik",
        "after_block": "a ```json blokk után még szöveg áll: {line}",
        "bad_json": "a ```json blokk nem JSON-objektum: {error}",
        "unknown_key": "a blokkban olyan kulcs van, amilyen a formátumban nincs: {keyword}",
        "bad_value": "a(z) {keyword} értéke nem olvasható: {value}",
    },
}
# Parameter values the reply readers give as language-neutral keys; the texts show them in their own words.
REPLY_PROBLEM_WORDS: dict[str, dict[str, str]] = {
    "en": {"request": "the request above"},
    "hu": {"request": "a fenti kérés"},
}

# DECISION (BER-980 E19 redesign, user 2026-10-20): the "<failure> <what to do>" sentences of the send-backs to Pixi
# (D-28 draft_base, D-29 pr_link, D-30 format, D-49 risk_quote, D-51 no_commit).
# draft_base: {failed} and {fix} are the parts below, joined with "and" ("és").
DRAFT_BASE_PARTS: dict[str, dict[str, object]] = {
    "en": {
        "and": " and ",
        "failed": {"draft": "is a draft", "base": "targets {base}, not the default branch {default}"},
        "fix": {"draft": "mark it ready for review", "base": "change its base to {default}"},
    },
    "hu": {
        "and": " és ",
        "failed": {"draft": "csak draft", "base": "alapága {base}, nem a repó alapága ({default})"},
        "fix": {"draft": "állítsd ready for review-ra", "base": "állítsd át az alapágát erre: {default}"},
    },
}
DRAFT_BASE: dict[tuple[str, str], str] = {
    ("en", "implement"): (
        "pull request {pr} {failed}. If CI is green on its last commit, {fix}, and reply again with PR and "
        "Preview; if CI is not green, reply Needs human."
    ),
    ("hu", "implement"): (
        "a(z) {pr} pull request {failed}. Ha az utolsó commitján a CI zöld, {fix}, és válaszolj újra a PR és a "
        "Preview kulccsal; ha a CI nem zöld, válaszolj Needs human kulccsal."
    ),
    ("en", "fix"): (
        "pull request {pr} {failed}. If CI is green on its last commit, {fix}, and reply again in the fix format "
        "above; if CI is not green, reply Needs human."
    ),
    ("hu", "fix"): (
        "a(z) {pr} pull request {failed}. Ha az utolsó commitján a CI zöld, {fix}, és válaszolj újra a fenti "
        "javítási formában; ha a CI nem zöld, válaszolj Needs human kulccsal."
    ),
}
PR_LINK_FAILED: dict[str, dict[str, str]] = {
    "en": {"url": "the PR value is not a pull request URL: {got}", "not_found": "pull request {pr} does not exist"},
    "hu": {"url": "a PR értéke nem pull request URL: {got}", "not_found": "a(z) {pr} pull request nem létezik"},
}
FIX_FIRST_SENTENCE: dict[str, dict[str, str]] = {
    "pr_link": {
        "en": "{failed}. Reply again with the URL of this issue's open pull request as the PR value.",
        "hu": "{failed}. Válaszolj újra, és a PR értéke ennek az issue-nak a nyitott pull requestjének URL-je legyen.",
    },
    "format": {
        "en": "your previous reply could not be read: {problem}. Reply again in exactly the format above.",
        "hu": "az előző válaszod nem olvasható: {problem}. Válaszolj újra, pontosan a fenti formában.",
    },
    "no_commit": {
        "en": (
            "your reply says Fixed, but no new commit arrived: the pull request's head is still {sha}, the commit "
            "the last review checked. Push your fix to the pull request's branch, then reply again."
        ),
        "hu": (
            "a válaszod szerint Fixed, de nem jött új commit: a pull request feje még mindig {sha}, az a commit, "
            "amelyet az utolsó review ellenőrzött. Pushold a javítást a pull request ágára, aztán válaszolj újra."
        ),
    },
    "risk_quote": {
        "en": (
            "the Risk basis quotes lines that are not in the pull request's changes: {lines}. Quote diff lines "
            "exactly as they appear in the diff, each with its file."
        ),
        "hu": (
            "a Risk basis olyan sorokat idéz, amelyek nincsenek a pull request változásai között: {lines}. A diff "
            "sorait pontosan úgy idézd, ahogy a diffben állnak, mindegyiket a fájljával."
        ),
    },
}
FIX_FIRST_SENTENCE.update(
    {
        # DECISION (BER-985, owner 2026-10-21, D-64): the merge gate sends a conflict, a red CI and a Risk basis without any
        # quoted line back to Pixi. The two fix texts tell Pixi to write no F line (there is no finding to answer): the program
        # checks that the head moved. The texts are ours.
        "conflict": {
            "en": (
                "pull request {pr} cannot be merged: it has a merge conflict with {base}. Bring its branch up to date "
                "with {base} as your drill does and resolve the conflicts within the description's Scope; push, and "
                "wait for CI on the new last commit; if it is red, find the cause and fix it within the Scope. Reply in "
                "the fix format above, with no F entry in Fixes (there is no finding to answer); the program checks "
                "that the head moved."
            ),
            "hu": (
                "a(z) {pr} pull request nem merge-elhető: merge-konfliktusa van a(z) {base} ággal. Hozd naprakészre az "
                "ágát a(z) {base} ághoz a szállítási rended szerint, és a konfliktusokat a leírás Hatókörén belül oldd "
                "fel; pusholj, és várd meg a CI-t az új utolsó commiton; ha piros, keresd meg az okát, és javítsd a "
                "Hatókörön belül. A fenti javítási formában válaszolj, a Fixes-ben F-bejegyzés nélkül (nincs "
                "megválaszolandó hiba); a program ellenőrzi, hogy a fej elmozdult."
            ),
        },
        "ci_red": {
            "en": (
                "CI is red on the pull request's last commit {sha}: {failed}. Find the cause and fix it within the "
                "description's Scope; push, and wait for CI on the new last commit. Reply in the fix format above, with "
                "no F entry in Fixes (there is no finding to answer); the program checks that the head moved."
            ),
            "hu": (
                "a pull request utolsó commitján ({sha}) piros a CI: {failed}. Keresd meg az okát, és javítsd a leírás "
                "Hatókörén belül; pusholj, és várd meg a CI-t az új utolsó commiton. A fenti javítási formában "
                "válaszolj, a Fixes-ben F-bejegyzés nélkül (nincs megválaszolandó hiba); a program ellenőrzi, hogy a fej "
                "elmozdult."
            ),
        },
        "risk_quote_none": {
            "en": (
                "the Risk basis quotes no diff line. In Risk basis, quote the diff lines the risk judgement rests "
                "on, exactly as they appear in the diff, each with its file, one entry per line as "
                "`<line>` (<file>) — <reason>."
            ),
            "hu": (
                "a Risk basis egyetlen diff-sort sem idéz. A Risk basisbe idézd a diff azon sorait, amelyekre a "
                "kockázati ítélet épül, pontosan úgy, ahogy a diffben állnak, mindegyiket a fájljával, bejegyzésenként így: "
                "`<sor>` (<fájl>) — <ok>."
            ),
        },
        # The fix reply claimed nothing to check, so a gate fix needs a new head whatever the reply says.
        "gate_no_commit": {
            "en": (
                "no new commit arrived: the pull request's head is still {sha}, the commit the merge gate checked. "
                "Push to the pull request's branch, then reply again."
            ),
            "hu": (
                "nem jött új commit: a pull request feje még mindig {sha}, az a commit, amelyet a merge-kapu ellenőrzött. "
                "Pusholj a pull request ágára, aztán válaszolj újra."
            ),
        },
    }
)
# The send-back sentences as they read before the JSON block (they named "lines"). A prompt posted before the JSON block
# can still be an open send-back (its gate code feeds the merge-gate counter), so the read-back accepts both wordings; nothing
# writes these. A later cleanup removes them with the line readers.
LEGACY_SEND_BACK: dict[str, dict[str, str]] = {
    "pr_link": {
        "en": "{failed}. Reply again with the URL of this issue's open pull request in the PR: line.",
        "hu": "{failed}. Válaszolj újra, és a PR: sorba ennek az issue-nak a nyitott pull requestjének URL-jét írd.",
    },
    "conflict": {
        "en": (
            "pull request {pr} cannot be merged: it has a merge conflict with {base}. Bring its branch up to date "
            "with {base} as your drill does and resolve the conflicts within the description's Scope; push, and "
            "wait for CI on the new last commit; if it is red, find the cause and fix it within the Scope. Reply in "
            "the fix format above, with no F line under Fixes: (there is no finding to answer); the program checks "
            "that the head moved."
        ),
        "hu": (
            "a(z) {pr} pull request nem merge-elhető: merge-konfliktusa van a(z) {base} ággal. Hozd naprakészre az "
            "ágát a(z) {base} ághoz a szállítási rended szerint, és a konfliktusokat a leírás Hatókörén belül oldd "
            "fel; pusholj, és várd meg a CI-t az új utolsó commiton; ha piros, keresd meg az okát, és javítsd a "
            "Hatókörön belül. A fenti javítási formában válaszolj, a Fixes: alatt F-sor nélkül (nincs "
            "megválaszolandó hiba); a program ellenőrzi, hogy a fej elmozdult."
        ),
    },
    "ci_red": {
        "en": (
            "CI is red on the pull request's last commit {sha}: {failed}. Find the cause and fix it within the "
            "description's Scope; push, and wait for CI on the new last commit. Reply in the fix format above, with "
            "no F line under Fixes: (there is no finding to answer); the program checks that the head moved."
        ),
        "hu": (
            "a pull request utolsó commitján ({sha}) piros a CI: {failed}. Keresd meg az okát, és javítsd a leírás "
            "Hatókörén belül; pusholj, és várd meg a CI-t az új utolsó commiton. A fenti javítási formában "
            "válaszolj, a Fixes: alatt F-sor nélkül (nincs megválaszolandó hiba); a program ellenőrzi, hogy a fej "
            "elmozdult."
        ),
    },
    "risk_quote_none": {
        "en": (
            "the Risk basis quotes no diff line. Under Risk basis, quote the diff lines the risk judgement rests "
            "on, exactly as they appear in the diff, each with its file, one per line as "
            "- `<line>` (<file>) — <reason>."
        ),
        "hu": (
            "a Risk basis egyetlen diff-sort sem idéz. A Risk basis alá idézd a diff azon sorait, amelyekre a "
            "kockázati ítélet épül, pontosan úgy, ahogy a diffben állnak, mindegyiket a fájljával, soronként így: "
            "- `<sor>` (<fájl>) — <ok>."
        ),
    },
}
LEGACY_DRAFT_BASE: dict[tuple[str, str], str] = {
    ("en", "implement"): (
        "pull request {pr} {failed}. If CI is green on its last commit, {fix}, and reply again with the PR: and "
        "Preview: lines; if CI is not green, reply Needs human."
    ),
    ("hu", "implement"): (
        "a(z) {pr} pull request {failed}. Ha az utolsó commitján a CI zöld, {fix}, és válaszolj újra a PR: és a "
        "Preview: sorral; ha a CI nem zöld, válaszolj Needs human sorral."
    ),
    ("en", "fix"): DRAFT_BASE[("en", "fix")],
    ("hu", "fix"): (
        "a(z) {pr} pull request {failed}. Ha az utolsó commitján a CI zöld, {fix}, és válaszolj újra a fenti "
        "javítási formában; ha a CI nem zöld, válaszolj Needs human sorral."
    ),
}
FIX_FIRST_CODES = (
    "draft_base", "pr_link", "format", "no_commit", "risk_quote",
    "conflict", "ci_red", "risk_quote_none", "gate_no_commit",
)
# DECISION (BER-985, D-64, D-49): the failures of the merge gate, all counted by one counter per pull request. A conflict and a
# red CI go back as a fix step, the two Risk basis failures as the review again.
GATE_CODES = frozenset({"risk_quote", "risk_quote_none", "conflict", "ci_red"})
GATE_FIX_CODES = frozenset({"conflict", "ci_red"})


@dataclass(frozen=True)
class Finding:
    id: int
    severity: str  # blocking | non-blocking
    location: str
    text: str
    evidence: str


@dataclass(frozen=True)
class PrevFinding:
    finding: Finding
    fix_status: str  # Fixed | Not fixed
    fix_note: str


@dataclass(frozen=True)
class Request:
    name: str
    date: str  # "YYYY-MM-DD", UTC
    body: str
    # BER-980 M2: True = the heading says "Sent back by" (E21, or E19 after the budget stop of E10 / M3);
    # False = "Answered by" (a continuation after any other pixi-needs-human, E19_E2_FIRST_START too).
    sent_back: bool = True


@dataclass(frozen=True)
class FixFirst:
    """BER-980 K4 (D-28..D-32): the paragraph "Fix this first (try n of max)" at the end of a prompt that sends the same
    step back to Pixi. ``exec_fill`` writes it, ``parse_exec_prompt`` reads it back (``PromptMeta.fix_first``)."""

    try_no: int  # 2..max
    max_tries: int
    code: str  # one of FIX_FIRST_CODES, or a merge-gate code that a retry keeps ("" when a read-back cannot tell)
    text: str  # the finished "<failure> <what to do>" sentence(s), rendered by ``fix_first_text``


@dataclass(frozen=True)
class StopLine:
    """BER-980 K5 (D-38): where and why the previous step stopped, the line before the requests of a continued step."""

    step: str  # implement | pr_review | fix
    reason: str  # one line, at most ``STOP_REASON_MAX`` characters: the text after "Needs human: " / "Blocked by: ", or the program's
    source: str  # pixi | review | program


@dataclass(frozen=True)
class ExecContext:
    kind: str
    requests: tuple[Request, ...] = ()
    pr_url: str | None = None
    round: int | None = None
    preview: str | None = None
    head_sha: str | None = None
    previous_findings: tuple[PrevFinding, ...] = ()
    next_finding: int | None = None
    findings: tuple[Finding, ...] = ()
    fix_first: FixFirst | None = None  # BER-980 K4: the closing send-back paragraph
    stopped: StopLine | None = None  # BER-980 K5: the stop line before the requests (only with a request)
    # BER-980 D-57: Pixi's reason from "Preview: None: <why>", for a review without a preview; None = no reason known
    preview_note: str | None = None
    # The one setting GITHUB_OWNER: every prompt names its reply format file in the prompts repository of that owner, and the
    # review prompt names the review method file there too.
    github_owner: str | None = None
    # BER-980 D-96 (temporary): the repository is on GUIDES_REPOS, so the prompt points at its HOW_TO guides and local
    # verification replaces the preview (``ExecView.guides``). Only the prompt reads it.
    guides: bool = False


def finding_line(f: Finding) -> str:
    """A finding exactly as the review reported it."""
    return f"- F{f.id} [{f.severity}] {f.location} — {f.text} — Evidence: {f.evidence}"


def _one_line(value: object) -> str:
    """A value inside one paragraph: line breaks become one space (a blank line would split the paragraph)."""
    return re.sub(r"\s*\n\s*", " ", str(value)).strip()


def reply_problem_text(lang: str, problem: ReplyProblem | str, params: Mapping[str, object] | None = None) -> str:
    """BER-980 D-30: the text of one reply problem (the value of ``{problem}``), from a ``ReplyProblem`` or a code
    and its parameters."""
    if isinstance(problem, ReplyProblem):
        code, given = problem.code, problem.params
    else:
        code, given = problem, params or {}
    if lang not in LANGUAGES:
        raise ValueError(f"unknown language {lang!r}")
    if code not in REPLY_PROBLEM_TEXT[lang]:
        raise ValueError(f"unknown reply problem {code!r}")
    words = REPLY_PROBLEM_WORDS[lang]
    shown = {k: words.get(str(v), v) if code == "request_line" else v for k, v in given.items()}
    try:
        return REPLY_PROBLEM_TEXT[lang][code].format(**shown)
    except KeyError as exc:
        raise ValueError(f"reply problem {code!r} needs the parameter {exc.args[0]}") from exc


def _failure_list(value: object) -> list[str]:
    parts = value if isinstance(value, (list, tuple)) else re.split(r"[,+\s]+", str(value))
    failures = [str(p) for p in parts if str(p)]
    if not failures or any(f not in ("draft", "base") for f in failures):
        raise ValueError(f"draft_base needs failures of draft and base, got {value!r}")
    return list(dict.fromkeys(failures))


def fix_first_text(code: str, kind: str, lang: str, **params: object) -> str:
    """BER-980 K4: the "<failure> <what to do>" text of a send-back, for the failure ``code`` of the step ``kind`` in the
    language ``lang`` (the sentences of the plan's chapter 5, byte-equal to the spec ``tools/assemble.py``).

    Parameters by code (``failures`` may also be one string such as ``"draft,base"``; ``problem`` is a ``ReplyProblem``
    or a code of ``REPLY_PROBLEM_TEXT`` with ``problem_params``):
    ``draft_base``: ``pr``, ``failures`` (draft, base), ``base`` and ``default`` where base fails (kind implement or fix);
    ``pr_link``: ``failure`` (url | not_found), ``pr`` or ``got``; ``format``: ``problem``;
    ``no_commit``: ``sha``; ``risk_quote``: ``lines``. BER-985 (the merge gate): ``conflict``:
    ``pr``, ``base``; ``ci_red``: ``sha``, ``failed``; ``risk_quote_none``: none; ``gate_no_commit``: ``sha``.
    """
    if lang not in LANGUAGES:
        raise ValueError(f"unknown language {lang!r}")
    text_params = {k: _one_line(v) for k, v in params.items() if k not in ("failures", "problem", "problem_params")}
    try:
        if code == "draft_base":
            if kind not in ("implement", "fix"):
                raise ValueError(f"draft_base is for the implement and fix steps, not {kind!r}")
            parts = DRAFT_BASE_PARTS[lang]
            failures = _failure_list(params["failures"])
            failed = str(parts["and"]).join(parts["failed"][f].format(**text_params) for f in failures)  # type: ignore[index]
            fix = str(parts["and"]).join(parts["fix"][f].format(**text_params) for f in failures)  # type: ignore[index]
            return DRAFT_BASE[(lang, kind)].format(pr=text_params["pr"], failed=failed, fix=fix)
        if code == "pr_link":
            failure = str(params["failure"])
            if failure not in PR_LINK_FAILED[lang]:
                raise ValueError(f"pr_link needs a failure of url or not_found, got {failure!r}")
            failed = PR_LINK_FAILED[lang][failure].format(**text_params)
            return FIX_FIRST_SENTENCE["pr_link"][lang].format(failed=failed)
        if code == "format":
            problem = params["problem"]
            if isinstance(problem, ReplyProblem):
                shown = reply_problem_text(lang, problem)
            else:
                given = params.get("problem_params")
                shown = reply_problem_text(lang, str(problem), given if isinstance(given, Mapping) else {})
            return FIX_FIRST_SENTENCE["format"][lang].format(problem=_one_line(shown))
        if code in FIX_FIRST_SENTENCE:
            return FIX_FIRST_SENTENCE[code][lang].format(**text_params)
    except KeyError as exc:
        raise ValueError(f"fix_first_text({code!r}) needs the parameter {exc.args[0]}") from exc
    raise ValueError(f"unknown fix-first code {code!r}")


def _stop_reason(text: str) -> str:
    """One line, at most ``STOP_REASON_MAX`` characters (K5)."""
    one = " ".join(text.split())
    return one if len(one) <= STOP_REASON_MAX else one[: STOP_REASON_MAX - 1].rstrip() + "…"


def stop_line_paragraph(lang: str, stopped: StopLine) -> str:
    """BER-980 K5 (D-38): the paragraph before the requests: where and why the previous step stopped."""
    if stopped.step not in STEP_ADJ[lang]:
        raise ValueError(f"unknown step {stopped.step!r}")
    if stopped.source not in STOP_SOURCES:
        raise ValueError(f"unknown stop source {stopped.source!r}")
    t = ASSEMBLY_TEXT[lang]
    reason = t["stopped_" + stopped.source].format(text=_stop_reason(stopped.reason))
    return t["stopped_head"].format(step=STEP_ADJ[lang][stopped.step], reason=reason)


def fix_first_paragraph(lang: str, fix_first: FixFirst) -> str:
    """BER-980 K4: the closing paragraph of a send-back to Pixi."""
    return ASSEMBLY_TEXT[lang]["fix_first"].format(
        n=fix_first.try_no, max=fix_first.max_tries, text=_one_line(fix_first.text)
    )


def human_request(
    lang: str, requests: tuple[Request, ...] | list[Request], stopped: StopLine | None = None
) -> str:
    """Each person's comment: a heading, then the comment quoted (empty lines as ``>``). The heading is
    "Sent back by" for a send-back and "Answered by" for a continuation (BER-980 M2). With ``stopped`` and at least
    one request, the stop line is a paragraph of its own before the first block (BER-980 D-38)."""
    blocks = []
    for r in requests:
        quoted = "\n".join("> " + line if line else ">" for line in r.body.split("\n"))
        head = ASSEMBLY_TEXT[lang]["request_head" if r.sent_back else "answer_head"]
        blocks.append(head.format(name=r.name, date=r.date) + "\n\n" + quoted)
    if stopped is not None and blocks:
        blocks.insert(0, stop_line_paragraph(lang, stopped))
    return "\n\n".join(blocks)


def _need(value: object, name: str, kind: str) -> None:
    if value is None:
        raise ValueError(f"{kind} prompt needs {name}")


def exec_values(kind: str, lang: str, ctx: ExecContext) -> dict[str, str]:
    t = ASSEMBLY_TEXT[lang]
    v = {"human_request": human_request(lang, ctx.requests, ctx.stopped)}
    _need(ctx.github_owner, "github_owner", kind)
    v["reply_format"] = reply_format_path(str(ctx.github_owner), kind, lang)
    g = ctx.guides
    if kind != "pr_review":
        v["develop_guide"] = t["develop_guide"] if g else ""
        v["verify_stop"] = t["guide_verify_stop"] if g else t[f"{kind}_verify_stop"]
        v["preview_rule"] = t["guide_preview_rule"] if g else t["preview_rule"]
    if kind == "implement":
        v["verify_on"] = t["implement_verify_guide"] if g else t["implement_verify_on"]
        v["preview_link"] = "" if g else t["implement_preview_link"]
        return v
    _need(ctx.pr_url, "pr_url", kind)
    _need(ctx.round, "round", kind)
    v["pr_url"] = str(ctx.pr_url)
    v["round"] = str(ctx.round)
    if g:
        # D-96: the listed repository is verified as its HOW_TO_TEST.md says; a preview URL in the reply is not used.
        # the review checks as the base branch's guide, the fix as its own branch's
        v["verify_on"] = t["review_guide_verify"] if kind == "pr_review" else t["guide_verify"]
    elif ctx.preview:
        v["verify_on"] = t["verify_preview"].format(preview=ctx.preview)
    elif ctx.preview_note:
        # D-57: Pixi's reason, unchanged; without one (an old reply) the sentence about the repository stays.
        v["verify_on"] = t["verify_none_why"].format(why=ctx.preview_note)
    else:
        v["verify_on"] = t["verify_none"]
    if kind == "pr_review":
        _need(ctx.head_sha, "head_sha", kind)
        _need(ctx.next_finding, "next_finding", kind)
        v["head_sha"] = str(ctx.head_sha)
        v["review_guide"] = t["review_guide"] if g else ""
        v["review_method"] = review_method_path(str(ctx.github_owner), lang)
        lines: list[str] = []
        for p in ctx.previous_findings:
            lines.append(finding_line(p.finding))
            lines.append("  " + t["fix_answer"].format(status=p.fix_status, note=p.fix_note))
        v["previous_findings"] = "\n".join(lines) if lines else t["none"]
        v["new_findings_rule"] = t["rule_first"] if ctx.round == 1 else t["rule_later"]
        v["next_finding"] = str(ctx.next_finding)
    else:
        v["findings"] = (
            "\n".join(finding_line(f) for f in ctx.findings) if ctx.findings else t["none"]
        )
    return v


_PLACEHOLDER_RE = re.compile(r"\{\{(\w*)\}\}")


def exec_fill(texts: ExecTexts, kind: str, lang: str, ctx: ExecContext) -> str:
    if lang not in LANGUAGES:
        raise ValueError(f"unknown language {lang!r}")
    if kind not in EXEC_KINDS:
        raise ValueError(f"unknown prompt kind {kind!r}")
    source = texts.files[f"execute/{FILE_STEM[kind]}.{lang}.md"].rstrip("\n")
    wanted = PLACEHOLDERS[kind]
    for name in wanted:
        if source.count("{{" + name + "}}") != 1:
            raise ValueError(f"{kind}.{lang}: placeholder {{{{{name}}}}} must occur exactly once")
    if any(m.group(1) not in wanted for m in _PLACEHOLDER_RE.finditer(source)) or (
        _PLACEHOLDER_RE.sub("", source).count("{{")
    ):
        raise ValueError(f"{kind}.{lang}: unknown placeholder left in the file")
    values = exec_values(kind, lang, ctx)
    if not values["human_request"]:
        # Nothing to say: the placeholder's paragraph goes, with the blank line after it.
        key = "{{human_request}}\n\n"
        if source.count(key) != 1:
            raise ValueError(f"{kind}.{lang}: {{{{human_request}}}} must be followed by a blank line")
        source = source.replace(key, "")
        values = {k: v for k, v in values.items() if k != "human_request"}
    filled = _PLACEHOLDER_RE.sub(lambda m: values[m.group(1)], source)
    if ctx.fix_first is not None:
        # A send-back to Pixi: the closing paragraph names the failure and what to do (D-28..D-32). It is appended
        # after the substitution, so its text is never read as a placeholder.
        filled += "\n\n" + fix_first_paragraph(lang, ctx.fix_first)
    return filled


def exec_prompt_body(texts: ExecTexts, kind: str, lang: str, ctx: ExecContext) -> str:
    """The posted comment: the filled prompt and one trailing newline."""
    return exec_fill(texts, kind, lang, ctx) + "\n"


# --- recognition -------------------------------------------------------------

_ESCAPE_RE = re.compile(r"\\([!-/:-@\[-`{-~])")
_URL_AFTER_HEAD_RE = re.compile(
    r"^ (?:https://\S+|<https://\S+>|\[https://\S+\]\(https://\S+\))"
)


def _unescape(s: str) -> str:
    """Drop Markdown backslash escapes but keep every line break (``normalize`` also joins lines)."""
    return _ESCAPE_RE.sub(r"\1", s)


def _first_paragraph_after_mention(source: str) -> str:
    _, _, rest = source.partition("\n")
    return next((p for p in re.split(r"\n\s*\n", rest) if p.strip()), "")


def exec_heads(texts: ExecTexts) -> dict[tuple[str, str], str]:
    """The text that identifies each posted prompt, computed from the files.

    ``implement``: the normalised first 80 characters of the first paragraph after the mention line,
    like stage 1. ``pr_review`` and ``fix`` open with a placeholder, so the head is the normalised
    constant prefix before the first ``{{`` of that paragraph.
    """
    heads: dict[tuple[str, str], str] = {}
    for kind in EXEC_KINDS:
        for lang in LANGUAGES:
            paragraph = _first_paragraph_after_mention(texts.files[f"execute/{FILE_STEM[kind]}.{lang}.md"])
            if kind == "implement":
                head = normalize(paragraph)[:HEAD_CHARS]
            else:
                head = normalize(paragraph.partition("{{")[0])
            if not head:
                raise ValueError(f"{kind}.{lang}: the first paragraph gives no recognition head")
            heads[(kind, lang)] = head
    return heads


def exec_prompt_kind(body: str, heads: Mapping[tuple[str, str], str]) -> str | None:
    """"implement", "pr_review", "fix" or None. Both languages always count."""
    if not body.startswith("@pixi"):
        return None
    _, _, after_mention = body.partition("\n")
    rest = normalize(after_mention)
    for (kind, _lang), head in heads.items():
        if not head or not rest.startswith(head):
            continue
        if kind == "implement":
            return kind
        if _URL_AFTER_HEAD_RE.match(rest[len(head):]):
            return kind
    return None


# --- meta read-back ------------------------------------------------------------

# The first words of each prompt, the only language marker a posted body needs. A test asserts that
# each is a prefix of the matching recognition head computed from the files.
LANG_MARKERS = {
    "implement": {"en": "Implement this issue", "hu": "Valósítsd meg ezt az issue-t"},
    "pr_review": {"en": "Review pull request", "hu": "Nézd át ennek az issue-nak a pull requestjét:"},
    "fix": {"en": "Fix pull request", "hu": "Javítsd ennek az issue-nak a pull requestjét:"},
}
# The line before the findings list: the list runs from the next line to the first blank line.
SECTION_LABELS = {
    ("pr_review", "en"): "Previous findings, with the fix's answer to each:",
    ("pr_review", "hu"): "A korábbi hibák, mindegyiknél a javítás válaszával:",
    ("fix", "en"): "Findings to resolve:",
    ("fix", "hu"): "A javítandó hibák:",
}
# Any owner: the read-back returns the URL the program posted, and ``exec_logic.parse_pr_url`` checks it
# against ``GITHUB_OWNER``. A literal owner here would let the two disagree when GITHUB_OWNER changes.
_PR_URL_RE = re.compile(r"https://github\.com/[^/\s>)\]]+/[^/\s>)\]]+/pull/\d+")
_COMMIT_RE = {
    "en": re.compile(r"commit ([0-9a-f]{40})\)"),
    "hu": re.compile(r"\(commit: ([0-9a-f]{40})\)"),
}
_ROUND_RE = {
    ("pr_review", "en"): re.compile(r"this is review (\d+)"),
    ("pr_review", "hu"): re.compile(r"A review sorszáma: (\d+)\."),
    ("fix", "en"): re.compile(r"this is fix (\d+)"),
    ("fix", "hu"): re.compile(r"A javítás sorszáma: (\d+)\."),
}
_NEXT_FINDING_RE = {
    "en": re.compile(r"numbered on from F(\d+),"),
    "hu": re.compile(r"F(\d+)-tól tovább számozva"),
}
_FINDING_ID_RE = re.compile(r"^[-*] F(\d+) \[")
# Both headings of a human request (M2): a paragraph that starts with either one marks "there was a request".
REQUEST_PREFIXES: dict[str, tuple[str, ...]] = {
    lang: tuple(ASSEMBLY_TEXT[lang][head].partition("{name}")[0] for head in ("request_head", "answer_head"))
    for lang in LANGUAGES
}


def _template_re(template: str, **patterns: str) -> re.Pattern[str]:
    """A format template as a regular expression: every ``{name}`` is a group (``.+?`` unless ``patterns`` says more)."""
    out = []
    seen: set[str] = set()
    for i, part in enumerate(re.split(r"\{(\w+)\}", template)):
        if i % 2 == 0:
            out.append(re.escape(part))
        elif part in seen:  # a name that occurs again (``{base}`` twice) is the same text
            out.append(f"(?P={part})")
        else:
            seen.add(part)
            out.append(f"(?P<{part}>{patterns.get(part, '.+?')})")
    return re.compile("".join(out), re.DOTALL)


# DECISION (BER-980 E19 redesign, user 2026-10-20): the read-back of the stop line (D-38) and of the closing
# send-back paragraph (D-28..D-32), from the same templates the prompt is written with.
_STOP_HEAD_RE = {
    lang: _template_re(
        ASSEMBLY_TEXT[lang]["stopped_head"],
        step="|".join(re.escape(w) for w in STEP_ADJ[lang].values()),
        reason=".*",
    )
    for lang in LANGUAGES
}
_STOP_REASON_RES = {
    lang: {src: _template_re(ASSEMBLY_TEXT[lang]["stopped_" + src], text=".*") for src in STOP_SOURCES}
    for lang in LANGUAGES
}
_FIX_FIRST_RE = {
    lang: _template_re(ASSEMBLY_TEXT[lang]["fix_first"], n=r"\d+", max=r"\d+", text=".*") for lang in LANGUAGES
}
def _fix_first_code_re(code: str, template: str, lang: str) -> re.Pattern[str]:
    """The read-back pattern of a send-back sentence. A merge-gate sentence may be followed by " Also: <retry sentence>"
    (a retry keeps the gate sentence), which is its ``also`` group."""
    if code not in GATE_CODES:
        return _template_re(template)
    return _template_re(template + "{also}", also=f"(?:{re.escape(ASSEMBLY_TEXT[lang]['fix_first_also'].partition('{')[0])}.*)?")


_FIX_FIRST_CODE_RES = {
    lang: tuple(
        (code, _fix_first_code_re(code, template, lang))
        for code, template in (
            *((c, FIX_FIRST_SENTENCE[c][lang]) for c in FIX_FIRST_SENTENCE),
            ("draft_base", DRAFT_BASE[(lang, "implement")]),
            ("draft_base", DRAFT_BASE[(lang, "fix")]),
            *((c, LEGACY_SEND_BACK[c][lang]) for c in LEGACY_SEND_BACK),
            ("draft_base", LEGACY_DRAFT_BASE[(lang, "implement")]),
            ("draft_base", LEGACY_DRAFT_BASE[(lang, "fix")]),
        )
    )
    for lang in LANGUAGES
}
# The paragraphs the program writes start with these words; no prompt file has a paragraph that does (a test checks).
PROGRAM_PARAGRAPH_PREFIXES: dict[str, tuple[str, ...]] = {
    lang: (
        *(ASSEMBLY_TEXT[lang][key].partition("{")[0] for key in ("stopped_head", "fix_first")),
    )
    for lang in LANGUAGES
}


@dataclass(frozen=True)
class PromptMeta:
    pr_url: str | None
    head_sha: str | None
    round: int | None
    lang: str
    next_finding: int | None
    previous_ids: frozenset[int]
    finding_ids: frozenset[int]
    has_request: bool
    fix_first: FixFirst | None = None  # BER-980 K4: read back from the closing paragraph
    stopped: StopLine | None = None  # BER-980 K5: read back from the stop line
    # the prompt asks for the reply as one json block, so its reply is read by the JSON reader; a prompt
    # posted before the json block does not, and its reply is read by the line reader
    json_reply: bool = False


def _lang_of(kind: str, text: str) -> str:
    rest = normalize(text.partition("\n")[2])
    for lang in LANGUAGES:
        if rest.startswith(LANG_MARKERS[kind][lang]):
            return lang
    raise ValueError(f"not a {kind} prompt")


def _findings_section_ids(kind: str, lang: str, text: str) -> frozenset[int]:
    lines = text.split("\n")
    label = SECTION_LABELS[(kind, lang)]
    start = next((i + 1 for i, line in enumerate(lines) if line.strip() == label), None)
    if start is None:
        section = lines  # the label was reworded: every finding line of the body
    else:
        end = start
        while end < len(lines) and lines[end].strip():
            end += 1
        section = lines[start:end]
    ids = (_FINDING_ID_RE.match(line) for line in section)
    return frozenset(int(m.group(1)) for m in ids if m)


def _read_stop_line(lang: str, paragraphs: list[str]) -> StopLine | None:
    steps = {word: key for key, word in STEP_ADJ[lang].items()}
    for paragraph in paragraphs:
        head = _STOP_HEAD_RE[lang].fullmatch(paragraph.strip())
        if not head:
            continue
        for source, pattern in _STOP_REASON_RES[lang].items():
            reason = pattern.fullmatch(head.group("reason"))
            if reason:
                return StopLine(steps[head.group("step")], reason.group("text"), source)
    return None


def _read_fix_first(lang: str, paragraphs: list[str]) -> tuple[FixFirst | None, str | None]:
    """The closing send-back paragraph (the last one that matches) and its text as posted."""
    for paragraph in reversed(paragraphs):
        text = paragraph.strip()
        m = _FIX_FIRST_RE[lang].fullmatch(text)
        if m:
            code = next((c for c, pattern in _FIX_FIRST_CODE_RES[lang] if pattern.fullmatch(m.group("text"))), "")
            return FixFirst(int(m.group("n")), int(m.group("max")), code, m.group("text")), text
    return None, None


def gate_base(lang: str, fix_first: FixFirst) -> str:
    """BER-985 D-64: the merge-gate sentence of a send-back paragraph, without the " Also: <retry sentence>" tail a retry
    appended. A text that is not a merge-gate sentence comes back as it is."""
    if fix_first.code in GATE_CODES:
        for code, pattern in _FIX_FIRST_CODE_RES[lang]:  # the current wording first, then the one before the JSON block
            match = pattern.fullmatch(fix_first.text) if code == fix_first.code else None
            if match is not None:
                return fix_first.text[: match.start("also")] if match.group("also") else fix_first.text
    return fix_first.text


def parse_exec_prompt(kind: str, body: str) -> PromptMeta:
    """Read the state back from a posted prompt body; never recompute it. Raises ValueError for a
    body that is not a prompt of this kind."""
    if kind not in EXEC_KINDS:
        raise ValueError(f"unknown prompt kind {kind!r}")
    text = _unescape(body)
    lang = _lang_of(kind, text)
    paragraphs = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    has_request = any(p.lstrip().startswith(REQUEST_PREFIXES[lang]) for p in paragraphs)
    fix_first, closing = _read_fix_first(lang, paragraphs)
    stopped = _read_stop_line(lang, paragraphs)
    as_json = json_reply_prompt(text)
    if kind == "implement":
        return PromptMeta(
            None, None, None, lang, None, frozenset(), frozenset(), has_request, fix_first, stopped, as_json
        )
    first = _first_paragraph_after_mention(text)
    pr = _PR_URL_RE.search(first)
    rnd = _ROUND_RE[(kind, lang)].search(first)
    if kind == "fix":
        return PromptMeta(
            pr.group(0) if pr else None, None, int(rnd.group(1)) if rnd else None, lang,
            None, frozenset(), _findings_section_ids(kind, lang, text), has_request, fix_first, stopped, as_json,
        )
    commit = _COMMIT_RE[lang].search(first)
    # the format template is the last mention; the closing send-back paragraph can quote anything, so it is left out
    template_part = text[: text.rindex(closing)] if closing else text
    nxt = _NEXT_FINDING_RE[lang].findall(template_part)
    return PromptMeta(
        pr.group(0) if pr else None, commit.group(1) if commit else None,
        int(rnd.group(1)) if rnd else None, lang, int(nxt[-1]) if nxt else None,
        _findings_section_ids(kind, lang, text), frozenset(), has_request, fix_first, stopped, as_json,
    )


# --- reply parsing -------------------------------------------------------------

ExecReplyStatus = Literal["ok", "unreadable", "wrong_step", "truncated"]

_KEYWORD_RE = re.compile(
    r"^(PR|Preview|Needs human|Verdict|Risk basis|Risk|Needs a person|Previous findings|New findings|Blocked by|Fixes|CI"
    r"|Translation-only):"
)
# DECISION (BER-985, owner 2026-10-21, D-76): the Translation-only line is in all three formats, so it is never
# exclusive to one step and never decides ``wrong_step``. It is optional (a reply to a prompt posted before this
# line existed stays readable) and not part of ``_FORMAT_ORDER``: the "order" problem texts do not change.
_FORMAT_KEYS = {
    "implement": frozenset({"PR", "Preview", "Needs human", "Translation-only"}),
    "pr_review": frozenset(
        {
            "Verdict", "Risk", "Risk basis", "Needs a person", "Previous findings", "New findings", "Blocked by",
            "Translation-only",
        }
    ),
    "fix": frozenset({"Fixes", "CI", "Preview", "Needs human", "Translation-only"}),
}
# Keywords that belong to one step's format only; "Needs human" and "Preview" are shared by two.
_EXCLUSIVE_KEYS = {
    kind: keys - frozenset().union(*(other for k, other in _FORMAT_KEYS.items() if k != kind))
    for kind, keys in _FORMAT_KEYS.items()
}
_VERDICTS = ("Approve", "Changes requested", "Needs human")
_PREVIEW_URL_RE = re.compile(r"^Preview:\s*(https?://\S+)\s*$")
_PREVIEW_NONE_RE = re.compile(r"^Preview:\s*None:\s*(\S.*?)\s*$")
_PR_LINE_RE = re.compile(r"^PR:\s*(\S+)\s*$")
_NEEDS_HUMAN_RE = re.compile(r"^Needs human:\s*(\S.*?)\s*$")
_VERDICT_RE = re.compile(r"^Verdict:\s*(Approve|Changes requested|Needs human)\s*$")
_RISK_RE = re.compile(r"^Risk:\s*(LOW|HIGH)\s*$")
_RISK_BASIS_RE = re.compile(r"^Risk basis:\s*$")
_RISK_LINE_RE = re.compile(r"^- \S.*$")
# DECISION (BER-985, owner 2026-10-21 18:17 Budapest, D-85): the second classifier. The review's ``Needs a person`` line is
# ``yes`` or ``no``, then the one quoted diff line (with its file) and why, written as the reviewer wrote them. Both
# values need the reason. The keyword and the values are English in both languages.
_NEEDS_PERSON_RE = re.compile(r"^Needs a person:\s*(yes|no) — (`[^`]+` \(.+?\) — \S.*)$")
_PREVIOUS_HEAD_RE = re.compile(r"^Previous findings:\s*$")
_PREVIOUS_RE = re.compile(r"^- F(\d+): (Resolved|Open) — (\S.*)$")
_NEW_HEAD_RE = re.compile(r"^New findings:\s*$")
_NEW_RE = re.compile(r"^- F(\d+) \[(blocking|non-blocking)\] (\S+) — (.+) — Evidence: (\S.*)$")
_BLOCKED_RE = re.compile(r"^Blocked by:\s*(\S.*?)\s*$")
_NONE_LINE = "- None"
_FIXES_HEAD_RE = re.compile(r"^Fixes:\s*$")
_FIX_LINE_RE = re.compile(r"^- F(\d+): (Fixed|Not fixed) — (\S.*)$")
_FIX_REQUEST_RE = re.compile(r"^- Request: (Fixed|Not fixed) — (\S.*)$")
_CI_RE = re.compile(r"^CI:\s*(green|red: \S.*?)\s*$")
# Translation-only, the implement and fix reply: ``yes: <the check's command> → <its output>`` or ``no``; the review
# reply: ``confirmed`` or ``not confirmed``. English words in both languages (the format paragraph of every prompt
# says the keywords and values stay English). A bare ``yes`` is no claim: it needs the check's command and output.
_TRANSLATION_PIXI_RE = re.compile(r"^Translation-only:\s*(?:(yes):\s*(\S.*?)|(no))\s*$")
_TRANSLATION_REVIEW_RE = re.compile(r"^Translation-only:\s*(confirmed|not confirmed)\s*$")


@dataclass(frozen=True)
class ImplementReply:
    status: ExecReplyStatus
    pr_url: str | None = None
    preview: str | None = None  # a URL, or None when the reply says "None: <why>"
    preview_note: str | None = None
    needs_human: str | None = None
    # BER-980 D-36: the first pull request link in the Needs human text, whatever its owner (the caller checks it)
    needs_human_pr_url: str | None = None
    problem: ReplyProblem | None = None  # BER-980 D-30: why the reply is not ok
    # BER-985 D-76: the Translation-only line ("yes" or "no"; None when the reply has none, read as "no") and, with
    # "yes", the check's command and output as Pixi wrote them
    translation_only: str | None = None
    translation_evidence: str | None = None


@dataclass(frozen=True)
class PreviousResult:
    id: int
    state: str  # Resolved | Open
    note: str


@dataclass(frozen=True)
class ReviewReply:
    status: ExecReplyStatus
    verdict: str | None = None
    risk: str | None = None
    risk_basis: tuple[str, ...] = ()
    previous: tuple[PreviousResult, ...] = ()
    new_findings: tuple[Finding, ...] = ()
    blocked_by: str | None = None
    problem: ReplyProblem | None = None  # BER-980 D-30: why the reply is not ok
    translation_only: str | None = None  # BER-985 D-76: "confirmed" or "not confirmed"; None when the line is missing
    needs_person: str | None = None  # BER-985 D-85: "yes" or "no"; None only on a reply that is not ok
    needs_person_basis: str | None = None  # the quoted diff line, its file and why, as the reviewer wrote them


@dataclass(frozen=True)
class FixResult:
    id: int
    status: str  # Fixed | Not fixed
    note: str


@dataclass(frozen=True)
class FixReply:
    status: ExecReplyStatus
    fixes: tuple[FixResult, ...] = ()
    request: FixResult | None = None  # id 0
    ci: str | None = None
    preview: str | None = None
    preview_note: str | None = None
    needs_human: str | None = None
    needs_human_pr_url: str | None = None  # BER-980 D-36: as in ImplementReply
    problem: ReplyProblem | None = None  # BER-980 D-30: why the reply is not ok
    translation_only: str | None = None  # BER-985 D-76: as in ImplementReply
    translation_evidence: str | None = None


def _visible_lines(body: str, ignore_fences: bool) -> list[str]:
    """The stripped, non-empty lines the program reads; lines inside code fences are invisible."""
    out: list[str] = []
    in_fence = False
    for line in body.splitlines():
        stripped = line.strip()
        if ignore_fences and stripped.startswith(F):
            in_fence = not in_fence
            continue
        if ignore_fences and in_fence:
            continue
        if stripped:
            out.append(stripped)
    return out


def _keywords(lines: list[str]) -> list[tuple[int, str]]:
    found = []
    for i, line in enumerate(lines):
        m = _KEYWORD_RE.match(line)
        if m:
            found.append((i, m.group(1)))
    return found


# DECISION (BER-980 E19 redesign, user 2026-10-20): the readers name the exact problem of a reply that cannot be
# read (D-30), in the order of the format, so the same reply always gives the same problem.
_FORMAT_ORDER = {
    "implement": ("PR", "Preview"),
    "pr_review": ("Verdict", "Risk", "Risk basis", "Needs a person", "Previous findings", "New findings", "Blocked by"),
    "fix": ("Fixes", "CI", "Preview"),
}


def _start(
    body: str | None, ignore_fences: bool
) -> tuple[ExecReplyStatus | None, ReplyProblem | None, list[str]]:
    """Common start: a status and its problem when the reply is decided already (empty, truncated)."""
    if not body or not body.strip():
        return "unreadable", ReplyProblem("empty", {}), []
    if body.rstrip().endswith(TRUNCATED_SUFFIX):
        return "truncated", ReplyProblem("truncated", {}), []
    return None, None, _visible_lines(body, ignore_fences)


def _bad(kind: str, lines: list[str], code: str, **params: str) -> tuple[ExecReplyStatus, ReplyProblem]:
    """Why a reply that failed its own step's format is unreadable: the status and the exact problem.

    ``wrong_step`` when it carries a keyword that only another step's format has and none that only
    this step's format has (for example ``Verdict:`` in an implement reply); the problem names those keywords.
    Otherwise ``unreadable``, with the problem ``code`` and its ``params``.
    ``Needs human:`` and ``Preview:`` are shared by two formats, so they never decide this alone.
    """
    present = {kw for _, kw in _keywords(lines)}
    others = frozenset().union(*(keys for k, keys in _EXCLUSIVE_KEYS.items() if k != kind))
    if not present & _EXCLUSIVE_KEYS[kind] and present & others:
        seen = list(dict.fromkeys(kw for _, kw in _keywords(lines) if kw in others))
        return "wrong_step", ReplyProblem("wrong_step", {"keywords": ", ".join(seen)})
    if code == "order" and "expected" not in params:
        params = {**params, "expected": ", ".join(_FORMAT_ORDER[kind])}
    return "unreadable", ReplyProblem(code, params)


def _short(line: str) -> str:
    """A line quoted in a problem: at most ``BAD_LINE_MAX`` characters."""
    return line if len(line) <= BAD_LINE_MAX else line[: BAD_LINE_MAX - 1].rstrip() + "…"


def _ids(ids: Iterable[int]) -> str:
    return "[" + ", ".join(f"F{i}" for i in ids) + "]"


def _first_pr_url(text: str) -> str | None:
    m = _PR_URL_RE.search(text)
    return m.group(0) if m else None


def _count(keywords: list[tuple[int, str]], name: str) -> int:
    return sum(1 for _, kw in keywords if kw == name)


def _stray(bad: Callable[..., Any], lines: list[str], pos: int, keyword: str) -> Any:
    """The line at ``pos`` is not the ``keyword:`` head (or the entry) the format wants there: a line that cannot be
    read when it is a malformed head or not a keyword line at all, a line out of order when it is another keyword."""
    line = lines[pos] if pos < len(lines) else ""
    if line and (line.startswith(keyword + ":") or not _KEYWORD_RE.match(line)):
        return bad("bad_line", line=_short(line))
    return bad("order")


def _pixi_translation(
    bad: Callable[..., Any], lines: list[str], kws: list[tuple[int, str]], after: int
) -> tuple[str | None, str | None] | Any:
    """The optional Translation-only line of an implement or fix reply: it must be the line ``after`` (right after
    ``Preview:``), appear once and read ``yes: <command> → <output>`` or ``no``. Returns (value, evidence), or the
    ``bad(...)`` reply."""
    n = _count(kws, "Translation-only")
    if n == 0:
        return None, None
    if n > 1:
        return bad("twice", keyword="Translation-only")
    if after >= len(lines) or not lines[after].startswith("Translation-only:"):
        return bad("order")
    m = _TRANSLATION_PIXI_RE.match(lines[after])
    if not m:
        return bad("bad_line", line=_short(lines[after]))
    return ("yes", m.group(2)) if m.group(1) else ("no", None)


def parse_implement_reply(body: str | None, ignore_fences: bool = True) -> ImplementReply:
    """Exactly one block: ``PR:`` then ``Preview:`` on the next non-empty line, or one ``Needs human:``."""
    status, problem, lines = _start(body, ignore_fences)
    if status:
        return ImplementReply(status, problem=problem)

    def bad(code: str, **params: str) -> ImplementReply:
        why, found = _bad("implement", lines, code, **params)
        return ImplementReply(why, problem=found)

    kws = _keywords(lines)
    prs, previews, humans = _count(kws, "PR"), _count(kws, "Preview"), _count(kws, "Needs human")
    if humans:
        human_line = next(line for line in lines if line.startswith("Needs human:"))
        if humans == 1 and prs == 0 and previews == 0:
            m = _NEEDS_HUMAN_RE.match(human_line)
            if not m:
                return bad("bad_line", line=_short(human_line))
            return ImplementReply("ok", needs_human=m.group(1), needs_human_pr_url=_first_pr_url(m.group(1)))
        return bad("twice", keyword="Needs human") if prs == previews == 0 else bad("bad_line", line=_short(human_line))
    for name, n in (("PR", prs), ("Preview", previews)):
        if n == 0:
            return bad("missing", keyword=name)
        if n > 1:
            return bad("twice", keyword=name)
    i = next(i for i, line in enumerate(lines) if line.startswith("PR:"))
    pr = _PR_LINE_RE.match(lines[i])
    nxt = lines[i + 1] if i + 1 < len(lines) else ""
    url, none = _PREVIEW_URL_RE.match(nxt), _PREVIEW_NONE_RE.match(nxt)
    if not pr:
        return bad("pr_line")
    if not (url or none):
        return bad("preview_line") if nxt.startswith("Preview:") else bad("order")
    translation = _pixi_translation(bad, lines, kws, i + 2)
    if isinstance(translation, ImplementReply):
        return translation
    value, evidence = translation
    return ImplementReply(
        "ok", pr_url=pr.group(1), preview=url.group(1) if url else None, preview_note=none.group(1) if none else None,
        translation_only=value, translation_evidence=evidence,
    )


def parse_review_reply(
    body: str | None,
    ignore_fences: bool = True,
    expected_previous: frozenset[int] = frozenset(),
    next_finding: int = 1,
) -> ReviewReply:
    """The review block, in order, from the one ``Verdict:`` line; consistency rules of spec 7.

    ``expected_previous`` and ``next_finding`` come from the reply's own posted prompt
    (``PromptMeta``), never from a recomputation.
    """
    status, problem, lines = _start(body, ignore_fences)
    if status:
        return ReviewReply(status, problem=problem)

    def bad(code: str, **params: str) -> ReviewReply:
        why, found = _bad("pr_review", lines, code, **params)
        return ReviewReply(why, problem=found)

    kws = _keywords(lines)
    for name in _FORMAT_ORDER["pr_review"]:  # a keyword twice, or two blocks, or a missing line
        n = _count(kws, name)
        if n == 0:
            return bad("missing", keyword=name)
        if n > 1:
            return bad("twice", keyword=name)
    pos = next(i for i, kw in kws if kw == "Verdict")
    m_verdict = _VERDICT_RE.match(lines[pos])
    if not m_verdict:
        return bad("bad_line", line=_short(lines[pos]))
    m_risk = _RISK_RE.match(lines[pos + 1]) if pos + 1 < len(lines) else None
    if not m_risk:
        return _stray(bad, lines, pos + 1, "Risk")
    pos += 2
    if pos >= len(lines) or not _RISK_BASIS_RE.match(lines[pos]):
        return _stray(bad, lines, pos, "Risk basis")
    pos += 1
    basis: list[str] = []
    while pos < len(lines) and _RISK_LINE_RE.match(lines[pos]):
        basis.append(lines[pos])
        pos += 1
    if not basis:
        if pos < len(lines) and not _KEYWORD_RE.match(lines[pos]):
            return bad("bad_line", line=_short(lines[pos]))
        return bad("risk_basis_empty")
    m_person = _NEEDS_PERSON_RE.match(lines[pos]) if pos < len(lines) else None
    if not m_person:
        return _stray(bad, lines, pos, "Needs a person")
    pos += 1
    if pos >= len(lines) or not _PREVIOUS_HEAD_RE.match(lines[pos]):
        return _stray(bad, lines, pos, "Previous findings")
    pos += 1
    previous: list[PreviousResult] = []
    if pos < len(lines) and lines[pos] == _NONE_LINE:
        pos += 1
    else:
        while pos < len(lines) and (m := _PREVIOUS_RE.match(lines[pos])):
            previous.append(PreviousResult(int(m.group(1)), m.group(2), m.group(3)))
            pos += 1
        if not previous:
            return _stray(bad, lines, pos, "Previous findings")
    if pos >= len(lines) or not _NEW_HEAD_RE.match(lines[pos]):
        return _stray(bad, lines, pos, "New findings")
    pos += 1
    new: list[Finding] = []
    if pos < len(lines) and lines[pos] == _NONE_LINE:
        pos += 1
    else:
        while pos < len(lines) and (m := _NEW_RE.match(lines[pos])):
            new.append(Finding(int(m.group(1)), m.group(2), m.group(3), m.group(4), m.group(5)))
            pos += 1
        if not new:
            return _stray(bad, lines, pos, "New findings")
    blocked = _BLOCKED_RE.match(lines[pos]) if pos < len(lines) else None
    if not blocked:
        return _stray(bad, lines, pos, "Blocked by")
    translation: str | None = None
    translations = _count(kws, "Translation-only")
    if translations > 1:
        return bad("twice", keyword="Translation-only")
    if translations == 1:  # D-76: optional, and then the line right after Blocked by
        if pos + 1 >= len(lines) or not lines[pos + 1].startswith("Translation-only:"):
            return bad("order")
        confirmed = _TRANSLATION_REVIEW_RE.match(lines[pos + 1])
        if not confirmed:
            return bad("bad_line", line=_short(lines[pos + 1]))
        translation = confirmed.group(1)
    # Consistency (spec 7). Any failure makes the reply unreadable.
    ids = [p.id for p in previous]
    if len(set(ids)) != len(ids) or frozenset(ids) != expected_previous:
        return bad("previous_ids", expected=_ids(sorted(expected_previous)), got=_ids(ids))
    if [f.id for f in new] != list(range(next_finding, next_finding + len(new))):
        return bad("new_ids", **{"from": f"F{next_finding}"})
    new_blocking = any(f.severity == "blocking" for f in new)
    open_previous = any(p.state == "Open" for p in previous)
    verdict = m_verdict.group(1)
    if (verdict == "Approve" and (new_blocking or open_previous)) or (
        verdict == "Changes requested" and not (new_blocking or open_previous)
    ):
        return bad("verdict_mismatch", verdict=verdict)
    return ReviewReply(
        "ok", verdict, m_risk.group(1), tuple(basis), tuple(previous), tuple(new), blocked.group(1),
        translation_only=translation, needs_person=m_person.group(1), needs_person_basis=m_person.group(2),
    )


def parse_fix_reply(
    body: str | None,
    ignore_fences: bool = True,
    expected_ids: frozenset[int] = frozenset(),
    has_request: bool = False,
) -> FixReply:
    """``Fixes:`` / ``CI:`` / ``Preview:`` in order, or exactly one ``Needs human:`` line.

    ``expected_ids`` and ``has_request`` come from the reply's own posted prompt (``PromptMeta``).
    """
    status, problem, lines = _start(body, ignore_fences)
    if status:
        return FixReply(status, problem=problem)

    def bad(code: str, **params: str) -> FixReply:
        why, found = _bad("fix", lines, code, **params)
        return FixReply(why, problem=found)

    kws = _keywords(lines)
    fixes_n, ci_n, prev_n, human_n = (
        _count(kws, "Fixes"), _count(kws, "CI"), _count(kws, "Preview"), _count(kws, "Needs human"),
    )
    if human_n:
        human_line = next(line for line in lines if line.startswith("Needs human:"))
        if human_n == 1 and fixes_n == ci_n == prev_n == 0:
            m = _NEEDS_HUMAN_RE.match(human_line)
            if not m:
                return bad("bad_line", line=_short(human_line))
            return FixReply("ok", needs_human=m.group(1), needs_human_pr_url=_first_pr_url(m.group(1)))
        return bad("twice", keyword="Needs human") if fixes_n == ci_n == prev_n == 0 else bad("bad_line", line=_short(human_line))
    for name, n in (("Fixes", fixes_n), ("CI", ci_n), ("Preview", prev_n)):
        if n == 0:
            return bad("missing", keyword=name)
        if n > 1:
            return bad("twice", keyword=name)
    i = next(i for i, kw in kws if kw == "Fixes")
    if not _FIXES_HEAD_RE.match(lines[i]):
        return bad("bad_line", line=_short(lines[i]))
    i += 1
    results: list[FixResult] = []
    request: FixResult | None = None
    request_text = ""
    while i < len(lines) and not _KEYWORD_RE.match(lines[i]):
        fx, rq = _FIX_LINE_RE.match(lines[i]), _FIX_REQUEST_RE.match(lines[i])
        if fx:
            results.append(FixResult(int(fx.group(1)), fx.group(2), fx.group(3)))
        elif rq and request is None:
            request, request_text = FixResult(0, rq.group(1), rq.group(2)), lines[i]
        else:
            return bad("bad_line", line=_short(lines[i]))
        i += 1
    if i >= len(lines) or not lines[i].startswith("CI:"):
        return bad("order")
    ci = _CI_RE.match(lines[i])
    if not ci:
        return bad("ci_line")
    nxt = lines[i + 1] if i + 1 < len(lines) else ""
    url, none = _PREVIEW_URL_RE.match(nxt), _PREVIEW_NONE_RE.match(nxt)
    if not (url or none):
        return bad("preview_line") if nxt.startswith("Preview:") else bad("order")
    translation = _pixi_translation(bad, lines, kws, i + 2)
    if isinstance(translation, FixReply):
        return translation
    value, evidence = translation
    ids = [r.id for r in results]
    if len(set(ids)) != len(ids) or frozenset(ids) != expected_ids:
        return bad("fix_ids", expected=_ids(sorted(expected_ids)), got=_ids(ids))
    if request is not None and not has_request:
        return bad("bad_line", line=_short(request_text))
    if request is None and has_request:
        return bad("request_line", expected="request")
    return FixReply(
        "ok", tuple(results), request, ci.group(1),
        url.group(1) if url else None, none.group(1) if none else None,
        translation_only=value, translation_evidence=evidence,
    )


# --- the JSON readers ---------------------------------------------
#
# The reply to a prompt that asks for one ``json`` block (``PromptMeta.json_reply``). ``json_reply`` (prompts.py) finds the last
# block and decodes it; these readers check the keys and the values of one step's format and return the same dataclasses as the
# line readers above, byte for byte: the program downstream (``exec_logic``, the merge gate, the findings ledger) does not know
# which reader read. A string of the block is taken as one line (``one_line``), as the line readers saw it. The same problem codes
# name what is wrong; there is no new E-code.

_JSON_KEYS_ORDER = {
    "implement": ("PR", "Preview", "Translation-only"),
    "pr_review": (*_FORMAT_ORDER["pr_review"], "Translation-only"),
    "fix": ("Fixes", "CI", "Preview", "Translation-only"),
}
_FINDING_ID_FULL_RE = re.compile(r"^F(\d+)$")
_PREVIEW_VALUE_URL_RE = re.compile(r"^(https?://\S+)$")
_PREVIEW_VALUE_NONE_RE = re.compile(r"^None:\s*(\S.*?)$")
_PR_VALUE_RE = re.compile(r"^\S+$")
_NEEDS_PERSON_VALUE_RE = re.compile(r"^(yes|no) — (`[^`]+` \(.+?\) — \S.*)$")
_CI_VALUE_RE = re.compile(r"^(green|red: \S.*?)$")
_TRANSLATION_PIXI_VALUE_RE = re.compile(r"^(?:(yes):\s*(\S.*?)|(no))$")
_PREVIOUS_KEYS = ("id", "state", "note")
_NEW_KEYS = ("id", "severity", "location", "problem", "Evidence")
_FIX_KEYS = ("id", "status", "note")
# Every quoted key the reply-format file of a step holds: the step's block keys, and for the review and the fix the keys of
# their entries. ``prompts.load_reply_format`` compares the file with these before a prompt is posted.
EXEC_REPLY_KEYS = {
    "implement": _FORMAT_KEYS["implement"],
    "pr_review": _FORMAT_KEYS["pr_review"] | frozenset(_PREVIOUS_KEYS) | frozenset(_NEW_KEYS),
    "fix": _FORMAT_KEYS["fix"] | frozenset(_FIX_KEYS),
}


def _json_problem(
    kind: str, obj: dict[str, object], code: str, **params: str
) -> tuple[ExecReplyStatus, ReplyProblem]:
    """As ``_bad``, for the keys of an object: ``wrong_step`` when it has a key that only another step's format has and none that
    only this step's format has, otherwise ``unreadable`` with the problem ``code``."""
    present = set(obj)
    others = frozenset().union(*(keys for k, keys in _EXCLUSIVE_KEYS.items() if k != kind))
    if not present & _EXCLUSIVE_KEYS[kind] and present & others:
        seen = [key for key in obj if key in others]
        return "wrong_step", ReplyProblem("wrong_step", {"keywords": ", ".join(seen)})
    return "unreadable", ReplyProblem(code, params)


def _shown(value: object) -> str:
    """A value of the block as the problem text quotes it."""
    return _short(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))


def _string(value: object) -> str | None:
    """A string of the block, in one line and not empty, or None."""
    return one_line(value) or None if isinstance(value, str) else None


def _entries(
    obj: dict[str, object], name: str, keys: tuple[str, ...], bad: Callable[..., Any]
) -> list[dict[str, object]] | Any:
    """The list ``name`` of the block as a list of objects with exactly ``keys``, or the ``bad(...)`` reply."""
    value = obj[name]
    if not isinstance(value, list):
        return bad("bad_value", keyword=name, value=_shown(value))
    out: list[dict[str, object]] = []
    for i, entry in enumerate(value, 1):
        if not isinstance(entry, dict):
            return bad("bad_value", keyword=f"{name} #{i}", value=_shown(entry))
        for key in entry:
            if key not in keys:
                return bad("unknown_key", keyword=f"{name} #{i} {key}")
        for key in keys:
            if key not in entry:
                return bad("missing", keyword=f"{name} #{i} {key}")
        out.append(entry)
    return out


def _json_start(
    body: str | None
) -> tuple[ExecReplyStatus | None, ReplyProblem | None, dict[str, object]]:
    """The common start of the JSON readers: a status and its problem when the reply is decided already (empty, truncated, no
    block, not JSON)."""
    got = json_reply(body)
    if isinstance(got, ReplyProblem):
        return ("truncated" if got.code == "truncated" else "unreadable"), got, {}
    return None, None, got


def _json_keys(
    kind: str, obj: dict[str, object], bad: Callable[..., Any], *, alone: str | None
) -> Any:
    """The key checks every format shares, in the order of the format: a block of another step, a key the format does not
    have, a key missing. With ``alone`` (the ``Needs human`` variant) the block holds that one key. None when all is well."""
    if not obj:
        return bad("missing", keyword=_JSON_KEYS_ORDER[kind][0])
    allowed = _FORMAT_KEYS[kind]  # a block of another step comes out as ``wrong_step`` from ``bad`` itself
    if alone is not None and alone in obj:
        for key in obj:
            if key != alone:
                return bad("unknown_key", keyword=_short(key))
        return None
    for key in obj:
        if key not in allowed or key == "Needs human":
            return bad("unknown_key", keyword=_short(key))
    for key in _JSON_KEYS_ORDER[kind]:
        if key not in obj:
            return bad("missing", keyword=key)
    return None


def _needs_human_json(obj: dict[str, object], bad: Callable[..., Any]) -> str | Any:
    text = _string(obj["Needs human"])
    return text if text is not None else bad("bad_value", keyword="Needs human", value=_shown(obj["Needs human"]))


def _preview_json(obj: dict[str, object], bad: Callable[..., Any]) -> tuple[str | None, str | None] | Any:
    """The Preview value: a URL, or ``None: <why>`` (the URL, the reason)."""
    raw = obj["Preview"]
    value = _string(raw)
    url = _PREVIEW_VALUE_URL_RE.match(value) if value else None
    none = _PREVIEW_VALUE_NONE_RE.match(value) if value else None
    if not (url or none):
        return bad("bad_value", keyword="Preview", value=_shown(raw))
    return (url.group(1) if url else None, none.group(1) if none else None)


def _translation_json(obj: dict[str, object], bad: Callable[..., Any]) -> tuple[str, str | None] | Any:
    raw = obj["Translation-only"]
    value = _string(raw)
    m = _TRANSLATION_PIXI_VALUE_RE.match(value) if value else None
    if not m:
        return bad("bad_value", keyword="Translation-only", value=_shown(raw))
    return ("yes", m.group(2)) if m.group(1) else ("no", None)


def parse_implement_json(body: str | None) -> ImplementReply:
    """The implement reply as one ``json`` block: ``PR``, ``Preview`` and ``Translation-only``, or ``Needs human``
    alone. The result is the one of ``parse_implement_reply``."""
    status, problem, obj = _json_start(body)
    if status:
        return ImplementReply(status, problem=problem)

    def bad(code: str, **params: str) -> ImplementReply:
        why, found = _json_problem("implement", obj, code, **params)
        return ImplementReply(why, problem=found)

    failed = _json_keys("implement", obj, bad, alone="Needs human")
    if failed is not None:
        return failed
    if "Needs human" in obj:
        text = _needs_human_json(obj, bad)
        if isinstance(text, ImplementReply):
            return text
        return ImplementReply("ok", needs_human=text, needs_human_pr_url=_first_pr_url(text))
    pr = _string(obj["PR"])
    if pr is None or not _PR_VALUE_RE.match(pr):
        return bad("bad_value", keyword="PR", value=_shown(obj["PR"]))
    preview = _preview_json(obj, bad)
    if isinstance(preview, ImplementReply):
        return preview
    translation = _translation_json(obj, bad)
    if isinstance(translation, ImplementReply):
        return translation
    value, evidence = translation
    return ImplementReply(
        "ok", pr_url=pr, preview=preview[0], preview_note=preview[1], translation_only=value, translation_evidence=evidence
    )


def parse_review_json(
    body: str | None, expected_previous: frozenset[int] = frozenset(), next_finding: int = 1
) -> ReviewReply:
    """The review reply as one ``json`` block: the keys of the review format, the entries of
    ``Previous findings`` as ``{"id","state","note"}`` and of ``New findings`` as
    ``{"id","severity","location","problem","Evidence"}``, the other values strings. ``expected_previous`` and ``next_finding``
    come from the reply's own posted prompt (``PromptMeta``), like the line reader's. The result is the one of
    ``parse_review_reply``: ``risk_basis`` keeps the ``- `` of each entry."""
    status, problem, obj = _json_start(body)
    if status:
        return ReviewReply(status, problem=problem)

    def bad(code: str, **params: str) -> ReviewReply:
        why, found = _json_problem("pr_review", obj, code, **params)
        return ReviewReply(why, problem=found)

    failed = _json_keys("pr_review", obj, bad, alone=None)
    if failed is not None:
        return failed
    verdict, risk = _string(obj["Verdict"]), _string(obj["Risk"])  # trimmed as the line reader trimmed a value
    if verdict not in _VERDICTS:
        return bad("bad_value", keyword="Verdict", value=_shown(obj["Verdict"]))
    if risk not in ("LOW", "HIGH"):
        return bad("bad_value", keyword="Risk", value=_shown(obj["Risk"]))
    basis_raw = obj["Risk basis"]
    if not isinstance(basis_raw, list):
        return bad("bad_value", keyword="Risk basis", value=_shown(basis_raw))
    if not basis_raw:
        return bad("risk_basis_empty")
    basis: list[str] = []
    for entry in basis_raw:
        text = _string(entry)
        if text is None:
            return bad("bad_value", keyword="Risk basis", value=_shown(entry))
        basis.append("- " + (text[2:] if text.startswith("- ") else text))  # an entry may keep the dash of the old line
    person_raw = obj["Needs a person"]
    person_text = _string(person_raw)
    m_person = _NEEDS_PERSON_VALUE_RE.match(person_text) if person_text else None
    if not m_person:
        return bad("bad_value", keyword="Needs a person", value=_shown(person_raw))
    previous: list[PreviousResult] = []
    entries = _entries(obj, "Previous findings", _PREVIOUS_KEYS, bad)
    if isinstance(entries, ReviewReply):
        return entries
    for i, entry in enumerate(entries, 1):
        ident, state, note = _string(entry["id"]), entry["state"], _string(entry["note"])
        m_id = _FINDING_ID_FULL_RE.match(ident) if ident else None
        if not m_id:
            return bad("bad_value", keyword=f"Previous findings #{i} id", value=_shown(entry["id"]))
        if state not in ("Resolved", "Open"):
            return bad("bad_value", keyword=f"Previous findings #{i} state", value=_shown(state))
        if note is None:
            return bad("bad_value", keyword=f"Previous findings #{i} note", value=_shown(entry["note"]))
        previous.append(PreviousResult(int(m_id.group(1)), str(state), note))
    new: list[Finding] = []
    entries = _entries(obj, "New findings", _NEW_KEYS, bad)
    if isinstance(entries, ReviewReply):
        return entries
    for i, entry in enumerate(entries, 1):
        ident, severity = _string(entry["id"]), entry["severity"]
        location, text, evidence = _string(entry["location"]), _string(entry["problem"]), _string(entry["Evidence"])
        m_id = _FINDING_ID_FULL_RE.match(ident) if ident else None
        if not m_id:
            return bad("bad_value", keyword=f"New findings #{i} id", value=_shown(entry["id"]))
        if severity not in ("blocking", "non-blocking"):
            return bad("bad_value", keyword=f"New findings #{i} severity", value=_shown(severity))
        for name, got, raw in (
            ("location", location, entry["location"]), ("problem", text, entry["problem"]),
            ("Evidence", evidence, entry["Evidence"]),
        ):
            if got is None or (name == "location" and not _PR_VALUE_RE.match(got)):
                return bad("bad_value", keyword=f"New findings #{i} {name}", value=_shown(raw))
        assert location is not None and text is not None and evidence is not None
        new.append(Finding(int(m_id.group(1)), str(severity), location, text, evidence))
    blocked = _string(obj["Blocked by"])
    if blocked is None:
        return bad("bad_value", keyword="Blocked by", value=_shown(obj["Blocked by"]))
    translation = obj["Translation-only"]
    if translation not in ("confirmed", "not confirmed"):
        return bad("bad_value", keyword="Translation-only", value=_shown(translation))
    # Consistency (spec 7), as the line reader checks it. Any failure makes the reply unreadable.
    ids = [p.id for p in previous]
    if len(set(ids)) != len(ids) or frozenset(ids) != expected_previous:
        return bad("previous_ids", expected=_ids(sorted(expected_previous)), got=_ids(ids))
    if [f.id for f in new] != list(range(next_finding, next_finding + len(new))):
        return bad("new_ids", **{"from": f"F{next_finding}"})
    new_blocking = any(f.severity == "blocking" for f in new)
    open_previous = any(p.state == "Open" for p in previous)
    if (verdict == "Approve" and (new_blocking or open_previous)) or (
        verdict == "Changes requested" and not (new_blocking or open_previous)
    ):
        return bad("verdict_mismatch", verdict=str(verdict))
    return ReviewReply(
        "ok", str(verdict), str(risk), tuple(basis), tuple(previous), tuple(new), blocked,
        translation_only=str(translation), needs_person=m_person.group(1), needs_person_basis=m_person.group(2),
    )


def parse_fix_json(
    body: str | None, expected_ids: frozenset[int] = frozenset(), has_request: bool = False
) -> FixReply:
    """The fix reply as one ``json`` block: ``Fixes`` (entries ``{"id","status","note"}``, the id ``F<n>`` or
    ``Request``), ``CI``, ``Preview`` and ``Translation-only``, or ``Needs human`` alone. ``expected_ids`` and ``has_request``
    come from the reply's own posted prompt. The result is the one of ``parse_fix_reply``."""
    status, problem, obj = _json_start(body)
    if status:
        return FixReply(status, problem=problem)

    def bad(code: str, **params: str) -> FixReply:
        why, found = _json_problem("fix", obj, code, **params)
        return FixReply(why, problem=found)

    failed = _json_keys("fix", obj, bad, alone="Needs human")
    if failed is not None:
        return failed
    if "Needs human" in obj:
        text = _needs_human_json(obj, bad)
        if isinstance(text, FixReply):
            return text
        return FixReply("ok", needs_human=text, needs_human_pr_url=_first_pr_url(text))
    entries = _entries(obj, "Fixes", _FIX_KEYS, bad)
    if isinstance(entries, FixReply):
        return entries
    results: list[FixResult] = []
    request: FixResult | None = None
    for i, entry in enumerate(entries, 1):
        ident, state, note = _string(entry["id"]), entry["status"], _string(entry["note"])
        m_id = _FINDING_ID_FULL_RE.match(ident) if ident else None
        if not (m_id or ident == "Request"):
            return bad("bad_value", keyword=f"Fixes #{i} id", value=_shown(entry["id"]))
        if state not in ("Fixed", "Not fixed"):
            return bad("bad_value", keyword=f"Fixes #{i} status", value=_shown(state))
        if note is None:
            return bad("bad_value", keyword=f"Fixes #{i} note", value=_shown(entry["note"]))
        if m_id:
            results.append(FixResult(int(m_id.group(1)), str(state), note))
        elif request is None:
            request = FixResult(0, str(state), note)
        else:
            return bad("twice", keyword="Request")
    ci_text = _string(obj["CI"])
    ci = _CI_VALUE_RE.match(ci_text) if ci_text else None
    if not ci:
        return bad("bad_value", keyword="CI", value=_shown(obj["CI"]))
    preview = _preview_json(obj, bad)
    if isinstance(preview, FixReply):
        return preview
    translation = _translation_json(obj, bad)
    if isinstance(translation, FixReply):
        return translation
    value, evidence = translation
    ids = [r.id for r in results]
    if len(set(ids)) != len(ids) or frozenset(ids) != expected_ids:
        return bad("fix_ids", expected=_ids(sorted(expected_ids)), got=_ids(ids))
    if request is not None and not has_request:
        return bad("bad_value", keyword="Fixes", value="Request, but there is no request above")
    if request is None and has_request:
        return bad("request_line", expected="request")
    return FixReply(
        "ok", tuple(results), request, ci.group(1), preview[0], preview[1],
        translation_only=value, translation_evidence=evidence,
    )


# --- sent-back marker -----------------------------------------------------------

SENT_BACK_LINE = "mi-issue-forge: sent back (+{extra} rounds, once per issue)"
_SENT_BACK_RE = re.compile(r"mi-issue-forge: sent back \(\+\d+ rounds, once per issue\)")


def is_sent_back(body: str) -> bool:
    """The program's own send-back comment, by its fixed first line (any number of extra rounds)."""
    return _SENT_BACK_RE.fullmatch(normalize(body.partition("\n")[0])) is not None


# --- program comment texts -------------------------------------------------------

# Top-level comments written with the app credential. They never contain the mention of Pixi, and
# every text starts with "mi-issue-forge:". The multi-line ones take their lists as parameters.
# DECISION (BER-980 E19 redesign, user 2026-10-20): every comment that hands the issue to a person via pixi-needs-human or
# pixi-awaiting-merge asks for a new top-level comment (not a reply in Pixi's thread), says the label is removed last and
# names the 5 minutes of rest. Exceptions: E1_TYPE_LABEL and E2_RESEARCH before the first start need only the rest
# (D-35), and a merged pull request needs no comment (D-36) (D-37, D-45).
EXEC_TEXTS: dict[str, dict[str, str]] = {
    "en": {
        # DECISION (BER-980, 2026-10-20, D-16; the user delegated the approval of the texts, D-22): three-part texts
        "E1_TYPE_LABEL": (
            "mi-issue-forge: execution did not start: the issue needs exactly one type label.\n"
            "\n"
            "What happened: execution needs exactly one of pixi-bug, pixi-feature, pixi-improvement on the issue; it has {n}.\n"
            "\n"
            "What I did: I did not start Pixi; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- leave exactly one of pixi-bug, pixi-feature, pixi-improvement on the issue, then remove pixi-needs-human last; I act 5 minutes after your last change: execution starts;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E2_RESEARCH": (
            "mi-issue-forge: execution does not take Research issues.\n"
            "\n"
            "What happened: the issue carries pixi-research, and a Research issue has no pull request to make.\n"
            "\n"
            "What I did: I did not start Pixi; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- remove pixi-execute: the issue leaves execution, and the next round takes pixi-needs-human off;\n"
            "- or, if this is not a Research issue, swap pixi-research for one of pixi-bug, pixi-feature, pixi-improvement, then remove pixi-needs-human last; I act 5 minutes after your last change: execution starts (if Pixi already worked on this issue, also write a new comment on it, not a reply in Pixi's thread)."
        ),
        "E4_PR_CHECK": (
            "mi-issue-forge: the pull request in Pixi's reply did not pass the check.\n"
            "\n"
            "What happened: pull request {pr} {failed}. Pixi's tries so far: {tries}.\n"
            "\n"
            "What I did: I did not start the review; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- fix the pull request ({fix}), write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: {next};\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E4_NO_PR": (
            "mi-issue-forge: I found no pull request to work on.\n"
            "\n"
            "What happened: {failed}.\n"
            "\n"
            "What I did: I did not start the {step} step; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: Pixi gets the implement step again with your comment, and continues on this issue's open pull request or opens one;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E24_PR_NOT_OPEN": (
            "mi-issue-forge: the pull request is already {state}, so I did not post the {step} prompt.\n"
            "\n"
            "What happened: pull request {pr} is {state} on GitHub, and the next step was the {step} prompt.\n"
            "\n"
            "What I did: I did not post the prompt; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- if it was merged: remove pixi-needs-human (no comment needed); I act 5 minutes after your last change: I see the merge and take pixi-execute off;\n"
            "- if it was closed by mistake: reopen it, write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: execution continues;\n"
            "- if it was closed on purpose: write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: Pixi implements the issue again; or remove pixi-execute to stop execution."
        ),
        "E19_MANUAL_ONLY": (
            "mi-issue-forge: this issue was already sent back once; execution has stopped for good.\n"
            "\n"
            "What happened: the issue came back to execution after its one send-back, and there is no further round.\n"
            "\n"
            "What I did: I started nothing; the issue is now pixi-manual-only, and mi-issue-forge will not touch it again.\n"
            "\n"
            "What you can do:\n"
            "- take the pull request further by hand: fix, review and merge it yourself;\n"
            "- remove pixi-execute once you no longer need it on the issue."
        ),
        "E21_MANUAL_ONLY": (
            "mi-issue-forge: this issue was already sent back once; execution has stopped for good.\n"
            "\n"
            "What happened: the issue came back to execution after its one send-back, and there is no further round.\n"
            "\n"
            "What I did: I started nothing; the issue is now pixi-manual-only, and mi-issue-forge will not touch it again.\n"
            "\n"
            "What you can do:\n"
            "- take the pull request further by hand: fix, review and merge it yourself;\n"
            "- remove pixi-execute once you no longer need it on the issue."
        ),
        # DECISION (BER-980 E19 redesign, user 2026-10-20): the comments of the
        # stops that ask a person for a new comment. The first line is the fixed recognition line; the body is the
        # three-part text (D-22: the texts are ours to write) (D-27, D-37, D-39, D-40, D-44, D-46, D-54).
        "E5_NEEDS_HUMAN": (
            "mi-issue-forge: Pixi stopped in the {step} step and needs a person.\n"
            "\n"
            "What happened: in the {step} step Pixi could not go on and replied with a Needs human line; its reply is in its session on this issue.\n"
            "\n"
            "What I did: I did not move the issue on; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- read Pixi's reply in its session, write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: the same step continues, and its prompt carries your comment and what Pixi stopped on;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E12_NEEDS_HUMAN": (
            "mi-issue-forge: the review could not finish and needs a person.\n"
            "\n"
            "What happened: the reviewer gave the verdict Needs human, and its Blocked by line names what stopped it; the review is in its session on this issue.\n"
            "\n"
            "What I did: I did not start a fix; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- read the review, write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: the review runs again, and its prompt carries your comment and what the reviewer was blocked by;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E19_NEEDS_COMMENT": (
            "mi-issue-forge: I need a new comment before I continue.\n"
            "\n"
            "What happened: you removed {label}, but there is no new comment from you on this issue since I stopped, so I do not know what to change.\n"
            "\n"
            "What I did: I put {label} back; nothing else changed.\n"
            "\n"
            "What you can do:\n"
            "- write a new comment on this issue (not a reply in Pixi's thread), then remove {label} last; I act 5 minutes after your last change;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E21_NEEDS_COMMENT": (
            "mi-issue-forge: I need a new comment before I send the pull request back.\n"
            "\n"
            "What happened: you removed pixi-awaiting-merge, but there is no new comment from you on this issue since the review approved the pull request, so I do not know what to change.\n"
            "\n"
            "What I did: I put pixi-awaiting-merge back; the pull request was not sent back.\n"
            "\n"
            "What you can do:\n"
            "- to send it back: write a new comment on this issue (not a reply in Pixi's thread) with what you want, then remove pixi-awaiting-merge last; I act 5 minutes after your last change (once per issue);\n"
            "- or merge the pull request yourself: next round I take pixi-awaiting-merge and pixi-execute off;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E21_HEAD_MOVED": (
            "mi-issue-forge: the pull request changed after the review, so I did not send it back.\n"
            "\n"
            "What happened: the review looked at commit {judged} of pull request {pr}, but its head is now {head}: a commit arrived after the review.\n"
            "\n"
            "What I did: I put pixi-awaiting-merge back; Pixi got nothing.\n"
            "\n"
            "What you can do:\n"
            "- to have the new commit reviewed: write a new comment on this issue (not a reply in Pixi's thread), then swap pixi-awaiting-merge for pixi-code-review; I act 5 minutes after your last change: a new review of the new head starts, with no fix round and no send-back used;\n"
            "- or to send it back to Pixi: write a new comment with what you want, then swap pixi-awaiting-merge for pixi-fixing (the one send-back per issue);\n"
            "- or merge the pull request yourself, or remove pixi-execute to stop execution."
        ),
        "E23_MANUAL_ONLY_BACK": (
            "mi-issue-forge: pixi-manual-only stays on: tell me which way to go.\n"
            "\n"
            "What happened: you removed pixi-manual-only alone, but the rounds of this issue are used up, and the label alone does not say what Pixi should do.\n"
            "\n"
            "What I did: I put pixi-manual-only back; nothing else changed.\n"
            "\n"
            "What you can do:\n"
            "- to have Pixi go on with this pull request: write a new comment on this issue (not a reply in Pixi's thread), then swap pixi-manual-only for the step you want, pixi-fixing or pixi-code-review; I act 5 minutes after your last change: with pixi-fixing one fix and its review run, with pixi-code-review a new review runs, and a person merges;\n"
            "- or to start from the beginning: take pixi-manual-only and pixi-execute off, put the issue in Todo, then put pixi-execute back on (the counters start from zero; execution starts only from Todo);\n"
            "- or take the pull request further by hand, and remove pixi-execute."
        ),
        "E26_PIXI_IN_PR": (
            "mi-issue-forge: Pixi was asked in the pull request too, so I stopped: two Pixis would work at once.\n"
            "\n"
            "What happened: a comment on pull request {pr} mentions Pixi ({url}), and a mention on GitHub starts a second Pixi on the pull request while this step runs. Do not mention Pixi in the pull requests of mi-issue-forge; ask on the Linear issue.\n"
            "\n"
            "What I did: I stopped this step; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- ask on the Linear issue instead: write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: the step continues from the issue;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E6_SWAP_NEEDS_COMMENT": (
            "mi-issue-forge: I need a new comment before I start the step you chose.\n"
            "\n"
            "What happened: you put {label} on the issue, but there is no new comment from you on this issue since I stopped, so I do not know what to change.\n"
            "\n"
            "What I did: I took {label} off again and put the label I had stopped on back; nothing started.\n"
            "\n"
            "What you can do:\n"
            "- write a new comment on this issue (not a reply in Pixi's thread), then swap {gate} for {label} in one change (take {gate} off, put {label} on); I act 5 minutes after your last change;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E6_SWAP_CHECK_FAILED": (
            "mi-issue-forge: the step you chose cannot start yet.\n"
            "\n"
            "What happened: you put the label of a step on the issue, but {failed}.\n"
            "\n"
            "What I did: I did not start Pixi; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- fix what is listed, write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: execution continues from the step Pixi stopped in;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E15_THIRD_ERROR": (
            "mi-issue-forge: Pixi's run failed {runs} times in the {step} step, so I stopped.\n"
            "\n"
            "What happened: in the {step} step Pixi's session ended with an error, or no session opened within 15 minutes, {runs} times.\n"
            "\n"
            "What I did: I did not retry it; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- look at Pixi's sessions on this issue for the cause and fix it, write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: execution continues;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E15_RUN_LIMIT": (
            "mi-issue-forge: Pixi's run hit Porta's 24-hour limit in the {step} step, so I did not retry it.\n"
            "\n"
            "What happened: Pixi's session in the {step} step ended with Porta's run limit error (max_duration_exceeded).\n"
            "\n"
            "What I did: I did not retry it; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- check what Pixi got done in that session; if the step is too big, narrow the issue's Scope or split the issue, write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: execution continues;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E15_TOO_MANY_ACTIVITIES": (
            "mi-issue-forge: I could not find Pixi's reply in its {step} session.\n"
            "\n"
            "What happened: Pixi's session in the {step} step has more than 1000 activities, more than I can read, so I could not read Pixi's reply.\n"
            "\n"
            "What I did: I did not move the issue on; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- read Pixi's reply in the session yourself and act on it, write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: execution continues;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E15_PIXI_MOVED": (
            "mi-issue-forge: Pixi changed the issue in a way only a person or mi-issue-forge may.\n"
            "\n"
            "What happened: after the {step} prompt, Pixi changed a label, or moved the issue to Done, Canceled, Duplicate, Backlog or Triage.\n"
            "\n"
            "What I did: I did not read Pixi's reply; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- set the labels and the status the way you want them;\n"
            "- to continue execution: put the issue in Todo or In Progress, write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: execution continues;\n"
            "- to have the description elaborated again: leave the issue in Triage, write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E15_QUESTION": (
            "mi-issue-forge: Pixi stopped with a question in the {step} step.\n"
            "\n"
            "What happened: Pixi asked a question instead of replying in the expected format.\n"
            "\n"
            "What I did: I did not move the issue on; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- answer the question: write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: execution continues, and the next prompt carries your comment;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E15_STOPPED": (
            "mi-issue-forge: Pixi's run in the {step} step was stopped, so there is no reply to read.\n"
            "\n"
            "What happened: the session was stopped (for example with the Stop button), and no label changed.\n"
            "\n"
            "What I did: I did not retry it; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- if the stop was a mistake, write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: execution continues;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E15_TRUNCATED": (
            "mi-issue-forge: Pixi's reply in the {step} step was too large, so I could not read it.\n"
            "\n"
            "What happened: the reply is above 1 MiB, which is more than Porta hands over, so I got no reply text to read.\n"
            "\n"
            "What I did: I did not move the issue on; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- check what Pixi did (the pull request and the reply; the reply was too large, so ask Pixi in the comment to answer much shorter), write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: execution continues;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E15_UNREADABLE": (
            "mi-issue-forge: Pixi's reply in the {step} step was not in the expected format.\n"
            "\n"
            "What happened: I expected {expected}, and the reply did not follow that format, so I could not read it.\n"
            "\n"
            "What I did: I did not move the issue on; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- read Pixi's reply and act on it, write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: execution continues;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E15_WRONG_STEP": (
            "mi-issue-forge: Pixi's reply does not belong to the {step} step.\n"
            "\n"
            "What happened: I expected {expected}, and the reply has the keywords of another step.\n"
            "\n"
            "What I did: I did not move the issue on; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- read Pixi's reply and act on it, write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: execution continues;\n"
            "- or remove pixi-execute to stop execution."
        ),
        # DECISION (BER-980 E19 redesign, user 2026-10-20, D-51): the stop after the third fix that says Fixed with no new
        # commit on the pull request (the comment is Claude-written, D-22: the texts are ours to write).
        "E13_NO_COMMIT": (
            "mi-issue-forge: Pixi said the fix was done, but no new commit arrived, so I stopped.\n"
            "\n"
            "What happened: in {tries} tries the fix reply said Fixed, but the head of pull request {pr} is still {sha}, the commit the last review checked, so there is nothing new to review.\n"
            "\n"
            "What I did: I did not start the review; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- look at the pull request and at Pixi's reply, push the fix to the pull request's branch yourself or say in your comment what Pixi should do, write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: the same fix continues with your comment;\n"
            "- or remove pixi-execute to stop execution."
        ),
        # DECISION (BER-985, owner 2026-10-21, D-64, D-32): the stop after the third failure of the merge gate (a conflict, a red CI
        # or a Risk basis without a usable quote). The comment is Claude-written (D-22). Away decision 3 (2026-10-21): the program
        # reads the merge gate again when the person answers and starts the step that fits the cause, so the text says that (a fix
        # with the comment for a conflict or a red CI, the merge check again if the person fixed it, the review for a Risk basis).
        "E7_GATE_NEEDS_HUMAN": (
            "mi-issue-forge: the merge gate still fails after {tries} tries, so I stopped.\n"
            "\n"
            "What happened: the review approved {pr_url}, but after {tries} tries this merge condition still fails: {failed}.\n"
            "\n"
            "What I did: I did not merge it and did not send it back to Pixi again; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- say in your comment what is needed, or fix the pull request yourself (bring its branch up to date, or make CI green); write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change and read the merge conditions again: if the cause is a conflict or a red CI, Pixi gets a fix with your comment; if you already fixed it yourself, I check the merge again; for a Risk basis the review runs again;\n"
            "- or remove pixi-execute to stop execution."
        ),
        # DECISION (BER-985 D-90, owner 2026-10-21 18:44 Budapest: "A program saját queue-ja"): the texts of the program's own merge queue.
        # E7_BRANCH_UPDATED and E7_UPDATE_NEW_REVIEW inform (no stop); E7_UPDATE_LIMIT and E25_GITHUB_UPDATE_REFUSED stop and name what a
        # person does. The comments are Claude-written (D-22); the English and the Hungarian say the same thing.
        "E7_BRANCH_UPDATED": (
            "mi-issue-forge: the pull request was behind {base}, so I updated its branch (update {count} of {limit}).\n"
            "\n"
            "What happened: the review approved {pr_url} and every merge condition held, but the branch was {behind} behind {base}.\n"
            "\n"
            "What I did: I asked GitHub to merge {base} into the branch (update-branch, from commit `{from_sha}`). CI now runs again on the new head. When it is green and the branch is no longer behind, I merge it. The approval stays only if the new head adds nothing but what {base} gained; otherwise the review runs again.\n"
            "\n"
            "What you can do:\n"
            "- nothing: this is a normal step;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E7_UPDATE_LIMIT": (
            "mi-issue-forge: the pull request is still behind {base} after {limit} branch updates, so I stopped.\n"
            "\n"
            "What happened: the review approved {pr_url} and every merge condition held. I updated its branch {limit} times, but each time {base} moved on before I could merge; the branch is now {behind} behind {base}.\n"
            "\n"
            "What I did: I did not merge it and did not update the branch again; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- wait until {base} is quieter, or bring the branch up to date yourself; write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change and read the merge conditions again: if the branch is still behind, I update it again, up to {limit} more times; if someone changed the branch in another way, the review runs again first;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E25_GITHUB_UPDATE_REFUSED": (
            "mi-issue-forge: GitHub refused to update the branch of this pull request, so I stopped.\n"
            "\n"
            "What happened: the review approved {pr_url} and every merge condition held, but the branch was {behind} behind {base}. When I asked GitHub to update the branch (PUT /repos/{owner}/{repo}/pulls/{number}/update-branch), it answered {answer}. Likely cause: the GitHub token, or the proxy in front of it, lacks the right to update a pull request's branch: the token needs Pull requests: Read and write for {repo}, and the proxy must let PUT …/pulls/{number}/update-branch through.\n"
            "\n"
            "What I did: I did not update or merge it; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- give the GitHub token (GH_PAT_AGENT_REPOS) Pull requests: Read and write for {repo} and allow PUT …/pulls/…/update-branch in the proxy, or update the branch yourself; write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change and read the merge conditions again;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E7_UPDATE_NEW_REVIEW": (
            "mi-issue-forge: after the branch update I cannot vouch for the new head, so the review runs again.\n"
            "\n"
            "What happened: the review approved {pr_url} at commit {reviewed}. After I updated the branch, its head is {head}, and I cannot show that it adds nothing but what {base} gained: {why}.\n"
            "\n"
            "What I did: I started a new review of the new head; I merge only after a review approves it.\n"
            "\n"
            "What you can do:\n"
            "- nothing: the new review runs by itself;\n"
            "- or remove pixi-execute to stop execution."
        ),
        # DECISION (BER-985, owner 2026-10-21, D-70): the review prompt tells the reviewer to read the method file of the prompts
        # repository first; when the program cannot read that file it does not post the review prompt and asks a person. The
        # comment is Claude-written (D-22). {path} is the file, "en/code-review.md" or "hu/code-review.md"; {owner} is the setting
        # GITHUB_OWNER (task #124), the owner of the prompts repository.
        "REVIEW_METHOD_UNREADABLE": (
            "mi-issue-forge: the review method file cannot be read, so I did not start the review.\n"
            "\n"
            "What happened: the review prompt tells the reviewer to read {path} in mi-issue-forge-prompts first, and I could not read that file.\n"
            "\n"
            "What I did: I did not post the review prompt; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- check that {path} is on the live branch of {owner}/mi-issue-forge-prompts (CI promotes main to live), write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: the review starts;\n"
            "- or remove pixi-execute to stop execution."
        ),
        # The reply format file of a step cannot be used (missing, empty, or its keys differ from what the program reads): the
        # prompt tells Pixi to reply in a format from that file, so the program posts nothing. {step} is implement, review or
        # fix, {path} the file, {owner} the setting GITHUB_OWNER, {detail} what is wrong with the file.
        "REPLY_FORMAT_UNREADABLE": (
            "mi-issue-forge: the reply format file of the {step} step cannot be used, so I did not post the {step} prompt.\n"
            "\n"
            "What happened: the {step} prompt tells Pixi to read {path} in mi-issue-forge-prompts and to reply in a format from it, and the file cannot be used: {detail}.\n"
            "\n"
            "What I did: I did not post the prompt; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- check that {path} is on the live branch of {owner}/mi-issue-forge-prompts (CI promotes main to live) and that its keys are the ones this program reads, write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: the {step} prompt is posted;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E10_ROUNDS_SEND_BACK_LEFT": (
            "mi-issue-forge: the fix rounds are used up.\n"
            "\n"
            "What happened: after {rounds} fix rounds, pull request {pr} still has open blocking findings:\n"
            "{findings}\n"
            "\n"
            "What I did: I did not start another fix; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- send it back once (+{extra} rounds, once per issue), saying what you want: write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: the next prompt carries your comment;\n"
            "- or take the pull request further by hand, and remove pixi-execute;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E11_MANUAL_ONLY": (
            "mi-issue-forge: the send-back rounds are used up; execution has stopped for good.\n"
            "\n"
            "What happened: after the send-back rounds, pull request {pr} still has open blocking findings:\n"
            "{findings}\n"
            "\n"
            "What I did: I did not start another fix; the issue is now pixi-manual-only, and mi-issue-forge will not touch it again.\n"
            "\n"
            "What you can do:\n"
            "- take the pull request further by hand: fix, review and merge it yourself;\n"
            "- or close the pull request if the change is not needed, and remove pixi-execute."
        ),
        "E8_NOT_MERGED": (
            "mi-issue-forge: the review approved the pull request, but I did not merge it.\n"
            "\n"
            "What happened: the review approved {pr_url}, but these merge conditions failed: {failed}.\n"
            "Non-blocking findings:\n"
            "{non_blocking}\n"
            "\n"
            "What I did: I did not merge it; the issue is now pixi-awaiting-merge.\n"
            "\n"
            "What you can do:\n"
            "- merge the pull request yourself: next round I take pixi-awaiting-merge and pixi-execute off;\n"
            "- or send it back (once per issue), saying what you want: write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-awaiting-merge last; I act 5 minutes after your last change;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E25_GITHUB_UNREADABLE": (
            "mi-issue-forge: GitHub refuses to answer for this pull request, so I stopped.\n"
            "\n"
            "What happened: GitHub answered {answer} when I read {what} for pull request {pr}. Likely cause: {cause}. A retry will not change this answer.\n"
            "\n"
            "What I did: I stopped this step; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- {fix}, write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: execution continues;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E25_GITHUB_UNAVAILABLE": (
            "mi-issue-forge: GitHub has not answered for {minutes} minutes, so I stopped.\n"
            "\n"
            "What happened: this step has been waiting since {since}; in this round I read {what} for pull request {pr} twice, and GitHub answered {answer}. Likely cause: {cause}.\n"
            "\n"
            "What I did: I stopped this step; the issue is now pixi-needs-human.\n"
            "\n"
            "What you can do:\n"
            "- {fix}; once GitHub answers again, write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: execution continues;\n"
            "- or remove pixi-execute to stop execution."
        ),
        "E25_GITHUB_UNREADABLE_GATE": (
            "mi-issue-forge: GitHub refuses to answer for this pull request, so I cannot see whether it was merged.\n"
            "\n"
            "What happened: GitHub answered {answer} when I read pull request {pr}. Likely cause: {cause}. A retry will not change this answer.\n"
            "\n"
            "What I did: nothing else; the issue stays pixi-awaiting-merge, and I read the pull request again every round.\n"
            "\n"
            "What you can do:\n"
            "- {fix}: then the next round sees the merge as usual;\n"
            "- or, after you merged it, remove pixi-execute: the next round takes pixi-awaiting-merge off."
        ),
        "SENT_BACK": (
            SENT_BACK_LINE + "\n"
            "The next {kind} prompt carries the request; after these rounds there is no further "
            "send-back."
        ),
        "E7_MERGED": (
            "mi-issue-forge: merged {pr_url} ({method}, commit {sha}). All conditions held:\n"
            "{conditions}\n"
            "Reviewer's risk basis:\n"
            "{risk_basis}\n"
            "pixi-post-review stays until a person has looked at it."
        ),
    },
    "hu": {
        # DECISION (BER-980, 2026-10-20, D-16; the user delegated the approval of the texts, D-22): three-part texts; LANGUAGE is "en", so these are not posted
        "E1_TYPE_LABEL": (
            "mi-issue-forge: a végrehajtás nem indult el: az issue-ra pontosan egy típuscímke kell.\n"
            "\n"
            "Mi történt: a végrehajtáshoz pontosan egy kell az issue-n a pixi-bug, pixi-feature, pixi-improvement közül; most {n} van rajta.\n"
            "\n"
            "Mit tettem: nem indítottam el Pixit; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- hagyj az issue-n pontosan egyet a pixi-bug, pixi-feature, pixi-improvement közül, és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a végrehajtás elindul;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E2_RESEARCH": (
            "mi-issue-forge: a végrehajtás Research issue-t nem visz.\n"
            "\n"
            "Mi történt: az issue-n pixi-research van, és egy Research issue-hoz nincs mihez pull requestet nyitni.\n"
            "\n"
            "Mit tettem: nem indítottam el Pixit; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- vedd le a pixi-execute címkét: az issue kikerül a végrehajtásból, és a következő kör leveszi a pixi-needs-human címkét;\n"
            "- vagy, ha ez nem Research issue, cseréld a pixi-research címkét a pixi-bug, pixi-feature, pixi-improvement egyikére, és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a végrehajtás elindul (ha Pixi már dolgozott az issue-n, írj hozzá egy új kommentet is, ne Pixi szálába válaszolj)."
        ),
        "E4_PR_CHECK": (
            "mi-issue-forge: a Pixi válaszában szereplő pull request nem ment át az ellenőrzésen.\n"
            "\n"
            "Mi történt: a(z) {pr} pull request: {failed}. Pixi próbái eddig: {tries}.\n"
            "\n"
            "Mit tettem: nem indítottam el a reviewt; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- javítsd a pull requestet ({fix}), írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: {next};\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E4_NO_PR": (
            "mi-issue-forge: nem találtam pull requestet, amelyen dolgozni lehet.\n"
            "\n"
            "Mi történt: {failed}.\n"
            "\n"
            "Mit tettem: nem indítottam el a(z) {step} lépést; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: Pixi újra megkapja a megvalósító lépést a kommenteddel, és az issue nyitott pull requestjén folytatja, vagy nyit egyet;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E24_PR_NOT_OPEN": (
            "mi-issue-forge: a pull request már {state}, ezért nem írtam ki a(z) {step} promptot.\n"
            "\n"
            "Mi történt: a(z) {pr} pull request a GitHubon {state}, és a következő lépés a(z) {step} prompt lett volna.\n"
            "\n"
            "Mit tettem: nem írtam ki a promptot; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- ha merge-elték: vedd le a pixi-needs-human címkét (kommentre nincs szükség); 5 perccel az utolsó változtatásod után lépek: látom a merge-et, és leveszem a pixi-execute címkét;\n"
            "- ha tévedésből zárták le: nyisd meg újra, írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a végrehajtás folytatódik;\n"
            "- ha szándékosan zárták le: írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: Pixi újra megvalósítja az issue-t; vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E19_MANUAL_ONLY": (
            "mi-issue-forge: ezt az issue-t már egyszer visszadobták; a végrehajtás végleg leállt.\n"
            "\n"
            "Mi történt: az issue az egyetlen visszadobása után újra a végrehajtáshoz került, és több kör nem jár.\n"
            "\n"
            "Mit tettem: semmit nem indítottam; az issue most pixi-manual-only, és a mi-issue-forge többé nem nyúl hozzá.\n"
            "\n"
            "Mit tehetsz:\n"
            "- vidd tovább a pull requestet kézzel: javítsd, nézd át, és merge-eld magad;\n"
            "- vedd le a pixi-execute címkét, ha már nem kell az issue-n."
        ),
        "E21_MANUAL_ONLY": (
            "mi-issue-forge: ezt az issue-t már egyszer visszadobták; a végrehajtás végleg leállt.\n"
            "\n"
            "Mi történt: az issue az egyetlen visszadobása után újra a végrehajtáshoz került, és több kör nem jár.\n"
            "\n"
            "Mit tettem: semmit nem indítottam; az issue most pixi-manual-only, és a mi-issue-forge többé nem nyúl hozzá.\n"
            "\n"
            "Mit tehetsz:\n"
            "- vidd tovább a pull requestet kézzel: javítsd, nézd át, és merge-eld magad;\n"
            "- vedd le a pixi-execute címkét, ha már nem kell az issue-n."
        ),
        "E5_NEEDS_HUMAN": (
            "mi-issue-forge: Pixi megállt a(z) {step} lépésben, ember kell.\n"
            "\n"
            "Mi történt: a(z) {step} lépésben Pixi nem tudott továbbmenni, és Needs human sorral válaszolt; a válasza a sessionjében van ezen az issue-n.\n"
            "\n"
            "Mit tettem: nem vittem tovább az issue-t; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- olvasd el Pixi válaszát a sessionjében, írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: ugyanaz a lépés folytatódik, és a prompt viszi a kommentedet, és azt, amin Pixi megállt;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E12_NEEDS_HUMAN": (
            "mi-issue-forge: a review nem tudott befejeződni, ember kell.\n"
            "\n"
            "Mi történt: a reviewer Needs human ítéletet adott, és a Blocked by sora megnevezi, mi állította meg; a review a sessionjében van ezen az issue-n.\n"
            "\n"
            "Mit tettem: nem indítottam javítást; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- olvasd el a reviewt, írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a review újra lefut, és a prompt viszi a kommentedet, és azt, amin a reviewer elakadt;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E19_NEEDS_COMMENT": (
            "mi-issue-forge: a folytatás előtt egy új kommentre van szükségem.\n"
            "\n"
            "Mi történt: levetted a(z) {label} címkét, de amióta megálltam, nincs tőled új komment ezen az issue-n, ezért nem tudom, mit változtassak.\n"
            "\n"
            "Mit tettem: visszatettem a(z) {label} címkét; mást nem változtattam.\n"
            "\n"
            "Mit tehetsz:\n"
            "- írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a(z) {label} címkét; 5 perccel az utolsó változtatásod után lépek;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E21_NEEDS_COMMENT": (
            "mi-issue-forge: a pull request visszaküldése előtt egy új kommentre van szükségem.\n"
            "\n"
            "Mi történt: levetted a pixi-awaiting-merge címkét, de amióta a review jóváhagyta a pull requestet, nincs tőled új komment ezen az issue-n, ezért nem tudom, mit változtassak.\n"
            "\n"
            "Mit tettem: visszatettem a pixi-awaiting-merge címkét; a pull requestet nem küldtem vissza.\n"
            "\n"
            "Mit tehetsz:\n"
            "- ha vissza akarod küldeni: írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj) azzal, amit kérsz, és a végén vedd le a pixi-awaiting-merge címkét; 5 perccel az utolsó változtatásod után lépek (issue-nként egyszer);\n"
            "- vagy merge-eld magad a pull requestet: a következő körben leveszem a pixi-awaiting-merge és a pixi-execute címkét;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E21_HEAD_MOVED": (
            "mi-issue-forge: a pull request a review után megváltozott, ezért nem küldtem vissza.\n"
            "\n"
            "Mi történt: a review a(z) {pr} pull request {judged} commitját nézte, de a feje most {head}: a review után új commit érkezett.\n"
            "\n"
            "Mit tettem: visszatettem a pixi-awaiting-merge címkét; Pixi nem kapott semmit.\n"
            "\n"
            "Mit tehetsz:\n"
            "- ha az új commitot át kell nézni: írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), aztán cseréld a pixi-awaiting-merge címkét pixi-code-review-ra; 5 perccel az utolsó változtatásod után lépek: az új fejre új review indul, úgy, hogy nem fogy javítási kör, és visszaküldés sem;\n"
            "- vagy ha vissza akarod küldeni Pixinek: írd meg kommentben, mit kérsz, aztán cseréld a pixi-awaiting-merge címkét pixi-fixing-re (az issue-nkénti egyetlen visszaküldés);\n"
            "- vagy merge-eld magad a pull requestet, vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E23_MANUAL_ONLY_BACK": (
            "mi-issue-forge: a pixi-manual-only rajta marad: írd meg, melyik úton menjek.\n"
            "\n"
            "Mi történt: a pixi-manual-only címkét egyedül vetted le, de az issue körei elfogytak, és a címke önmagában nem mondja meg, mit tegyen Pixi.\n"
            "\n"
            "Mit tettem: visszatettem a pixi-manual-only címkét; mást nem változtattam.\n"
            "\n"
            "Mit tehetsz:\n"
            "- ha Pixi menjen tovább ezen a pull requesten: írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), aztán cseréld a pixi-manual-only címkét a kívánt lépés címkéjére, pixi-fixing-re vagy pixi-code-review-ra; 5 perccel az utolsó változtatásod után lépek: pixi-fixing-gel egy javítás és a review-ja fut le, pixi-code-review-val új review fut, a merge-et ember végzi;\n"
            "- vagy ha elölről akarod kezdeni: vedd le a pixi-manual-only és a pixi-execute címkét, tedd az issue-t Todo-ba, aztán told vissza a pixi-execute címkét (a számlálók nulláról indulnak; a végrehajtás csak Todo-ból indul);\n"
            "- vagy vidd tovább a pull requestet kézzel, és vedd le a pixi-execute címkét."
        ),
        "E26_PIXI_IN_PR": (
            "mi-issue-forge: Pixit a pull requestben is megszólították, ezért megálltam: két Pixi dolgozna egyszerre.\n"
            "\n"
            "Mi történt: a(z) {pr} pull request egy kommentje megemlíti Pixit ({url}), és a GitHubon az említés második Pixit indít a pull requesten, amíg ez a lépés fut. A mi-issue-forge pull requestjeiben ne szólítsd meg Pixit; a Linear-issue-n kérj.\n"
            "\n"
            "Mit tettem: leállítottam ezt a lépést; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- kérj inkább a Linear-issue-n: írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a lépés az issue-ról folytatódik;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E6_SWAP_NEEDS_COMMENT": (
            "mi-issue-forge: a választott lépés előtt egy új kommentre van szükségem.\n"
            "\n"
            "Mi történt: feltetted a(z) {label} címkét az issue-ra, de amióta megálltam, nincs tőled új komment ezen az issue-n, ezért nem tudom, mit változtassak.\n"
            "\n"
            "Mit tettem: újra levettem a(z) {label} címkét, és visszatettem azt a címkét, amelyen megálltam; semmi nem indult el.\n"
            "\n"
            "Mit tehetsz:\n"
            "- írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), aztán egyetlen változtatással cseréld a(z) {gate} címkét a(z) {label} címkére (vedd le a(z) {gate} címkét, tedd fel a(z) {label} címkét); 5 perccel az utolsó változtatásod után lépek;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E6_SWAP_CHECK_FAILED": (
            "mi-issue-forge: a választott lépés még nem indulhat.\n"
            "\n"
            "Mi történt: feltetted egy lépés címkéjét az issue-ra, de {failed}.\n"
            "\n"
            "Mit tettem: nem indítottam el Pixit; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- hárítsd el, ami fent áll, írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a végrehajtás abból a lépésből folytatódik, ahol Pixi megállt;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E15_THIRD_ERROR": (
            "mi-issue-forge: Pixi futása a(z) {step} lépésben {runs} alkalommal hibázott, ezért leálltam.\n"
            "\n"
            "Mi történt: a(z) {step} lépésben Pixi sessionje {runs} alkalommal hibával ért véget, vagy 15 percig nem nyílt hozzá session.\n"
            "\n"
            "Mit tettem: nem próbáltam újra; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- nézd meg Pixi sessionjeiben ezen az issue-n, mi volt az ok, és hárítsd el, írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a végrehajtás folytatódik;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E15_RUN_LIMIT": (
            "mi-issue-forge: Pixi futása a(z) {step} lépésben elérte a Porta 24 órás korlátját, ezért nem próbáltam újra.\n"
            "\n"
            "Mi történt: Pixi sessionje a(z) {step} lépésben a Porta futási korlátjának hibájával ért véget (max_duration_exceeded).\n"
            "\n"
            "Mit tettem: nem próbáltam újra; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- nézd meg, mit végzett el Pixi abban a sessionben; ha a lépés túl nagy, szűkítsd az issue Hatókörét, vagy bontsd több issue-ra, írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a végrehajtás folytatódik;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E15_TOO_MANY_ACTIVITIES": (
            "mi-issue-forge: nem találtam Pixi válaszát a(z) {step} lépés sessionjében.\n"
            "\n"
            "Mi történt: Pixi sessionjében a(z) {step} lépésben több mint 1000 tevékenység van, több, mint amennyit olvasni tudok, ezért nem tudtam elolvasni Pixi válaszát.\n"
            "\n"
            "Mit tettem: nem vittem tovább az issue-t; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- olvasd el Pixi válaszát a sessionben, és járj el aszerint, írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a végrehajtás folytatódik;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E15_PIXI_MOVED": (
            "mi-issue-forge: Pixi olyat változtatott az issue-n, amit csak ember vagy a mi-issue-forge tehet.\n"
            "\n"
            "Mi történt: a(z) {step} prompt után Pixi címkét váltott, vagy Done, Canceled, Duplicate, Backlog vagy Triage státuszba tette az issue-t.\n"
            "\n"
            "Mit tettem: nem olvastam el Pixi válaszát; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- állítsd be a címkéket és a státuszt úgy, ahogy szeretnéd;\n"
            "- ha folytatódjon a végrehajtás: tedd az issue-t Todo-ba vagy In Progressbe, írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a végrehajtás folytatódik;\n"
            "- ha a leírást újra ki kell dolgozni: hagyd az issue-t Triage-ben, írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E15_QUESTION": (
            "mi-issue-forge: Pixi a(z) {step} lépésben kérdéssel megállt.\n"
            "\n"
            "Mi történt: Pixi kérdést tett fel ahelyett, hogy a várt formátumban válaszolt volna.\n"
            "\n"
            "Mit tettem: nem vittem tovább az issue-t; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- válaszolj a kérdésre: írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a végrehajtás folytatódik, és a következő prompt viszi a kommentedet;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E15_STOPPED": (
            "mi-issue-forge: Pixi futását a(z) {step} lépésben leállították, így nincs olvasható válasz.\n"
            "\n"
            "Mi történt: a sessiont leállították (például a Stop gombbal), és címke nem változott.\n"
            "\n"
            "Mit tettem: nem próbáltam újra; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- ha a leállítás tévedés volt, írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a végrehajtás folytatódik;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E15_TRUNCATED": (
            "mi-issue-forge: Pixi válasza a(z) {step} lépésben túl nagy, ezért nem tudtam elolvasni.\n"
            "\n"
            "Mi történt: a válasz 1 MiB fölötti, vagyis nagyobb, mint amit a Porta kiad, ezért nem kaptam olvasható válaszszöveget.\n"
            "\n"
            "Mit tettem: nem vittem tovább az issue-t; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- nézd meg, mit csinált Pixi (a pull requestet és a választ; a válasz túl nagy volt, ezért a kommentben kérd, hogy sokkal rövidebben válaszoljon), írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a végrehajtás folytatódik;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E15_UNREADABLE": (
            "mi-issue-forge: Pixi válasza a(z) {step} lépésben nem a várt formátumú.\n"
            "\n"
            "Mi történt: ezt vártam: {expected}, de a válasz nem ezt a formátumot követte, ezért nem tudtam elolvasni.\n"
            "\n"
            "Mit tettem: nem vittem tovább az issue-t; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- olvasd el Pixi válaszát, és járj el aszerint, írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a végrehajtás folytatódik;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E15_WRONG_STEP": (
            "mi-issue-forge: Pixi válasza nem a(z) {step} lépéshez tartozik.\n"
            "\n"
            "Mi történt: ezt vártam: {expected}, de a válaszban egy másik lépés kulcsszavai vannak.\n"
            "\n"
            "Mit tettem: nem vittem tovább az issue-t; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- olvasd el Pixi válaszát, és járj el aszerint, írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a végrehajtás folytatódik;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E13_NO_COMMIT": (
            "mi-issue-forge: Pixi szerint kész a javítás, de nem jött új commit, ezért leálltam.\n"
            "\n"
            "Mi történt: {tries} próbában a javítás válasza Fixed volt, de a(z) {pr} pull request feje még mindig {sha}, az a commit, amelyet az utolsó review ellenőrzött, így nincs mit újra megnézni.\n"
            "\n"
            "Mit tettem: nem indítottam el a review-t; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- nézd meg a pull requestet és Pixi válaszát, told fel a javítást a pull request ágára magad, vagy a kommentedben írd meg, mit csináljon Pixi, írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: ugyanaz a javítás folytatódik, és a prompt viszi a kommentedet;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E7_GATE_NEEDS_HUMAN": (
            "mi-issue-forge: a merge-kapu {tries} próba után is elbukik, ezért leálltam.\n"
            "\n"
            "Mi történt: a review jóváhagyta ezt: {pr_url}, de {tries} próba után ez a merge-feltétel még mindig nem teljesül: {failed}.\n"
            "\n"
            "Mit tettem: nem merge-eltem, és nem küldtem vissza újra Pixinek; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- írd meg a kommentedben, mire van szükség, vagy javítsd a pull requestet magad (hozd naprakészre az ágát, vagy tedd zöldre a CI-t); írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek, és újra beolvasom a merge-feltételeket: ha az ok konfliktus vagy piros CI, Pixi javítást kap a kommenteddel; ha te már javítottad, újra ellenőrzöm a merge-et; Risk basis esetén a review fut újra;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        # DECISION (BER-985 D-90, owner 2026-10-21 18:44 Budapest: "A program saját queue-ja"): the texts of the program's own merge queue.
        # E7_BRANCH_UPDATED and E7_UPDATE_NEW_REVIEW inform (no stop); E7_UPDATE_LIMIT and E25_GITHUB_UPDATE_REFUSED stop and name what a
        # person does. The comments are Claude-written (D-22); the English and the Hungarian say the same thing.
        "E7_BRANCH_UPDATED": (
            "mi-issue-forge: a pull request le volt maradva a(z) {base} ághoz képest, ezért frissítettem az ágát (frissítés: {count}/{limit}).\n"
            "\n"
            "Mi történt: a review jóváhagyta ezt: {pr_url}, és minden merge-feltétel teljesült, de az ág {behind} lemaradásban volt a(z) {base} ághoz képest.\n"
            "\n"
            "Mit tettem: megkértem a GitHubot, hogy merge-elje a(z) {base} ágat a pull request ágába (update-branch, a(z) `{from_sha}` commitból). A CI most újra lefut az új headen. Ha zöld, és az ág már nincs lemaradva, merge-elem. A jóváhagyás csak akkor marad érvényes, ha az új head semmi mást nem hoz, mint amit a(z) {base} ág kapott; különben a review újra lefut.\n"
            "\n"
            "Mit tehetsz:\n"
            "- semmit: ez a szokásos lépés;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E7_UPDATE_LIMIT": (
            "mi-issue-forge: a pull request {limit} ágfrissítés után is le van maradva a(z) {base} ághoz képest, ezért leálltam.\n"
            "\n"
            "Mi történt: a review jóváhagyta ezt: {pr_url}, és minden merge-feltétel teljesült. {limit}-szor frissítettem az ágát, de a(z) {base} ág minden alkalommal továbblépett, mielőtt merge-elhettem volna; az ág most {behind} lemaradásban van a(z) {base} ághoz képest.\n"
            "\n"
            "Mit tettem: nem merge-eltem, és nem frissítettem újra az ágat; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- várd meg, amíg a(z) {base} ágon csendesebb lesz, vagy hozd naprakészre az ágat magad; írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek, és újra beolvasom a merge-feltételeket: ha az ág még le van maradva, újra frissítem, legfeljebb még {limit}-szor; ha valaki másképp módosította az ágat, előbb a review fut újra;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E25_GITHUB_UPDATE_REFUSED": (
            "mi-issue-forge: a GitHub nem engedte frissíteni ennek a pull requestnek az ágát, ezért leálltam.\n"
            "\n"
            "Mi történt: a review jóváhagyta ezt: {pr_url}, és minden merge-feltétel teljesült, de az ág {behind} lemaradásban volt a(z) {base} ághoz képest. Amikor megkértem a GitHubot, hogy frissítse az ágat (PUT /repos/{owner}/{repo}/pulls/{number}/update-branch), ezt válaszolta: {answer}. A valószínű ok: a GitHub-tokennek vagy az előtte álló proxynak nincs joga frissíteni a pull request ágát: a tokennek Pull requests: Read and write jog kell a(z) {repo} repóhoz, és a proxynak át kell engednie a PUT …/pulls/{number}/update-branch hívást.\n"
            "\n"
            "Mit tettem: nem frissítettem és nem merge-eltem; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- adj a GitHub-tokennek (GH_PAT_AGENT_REPOS) Pull requests: Read and write jogot a(z) {repo} repóhoz, és engedd át a proxyban a PUT …/pulls/…/update-branch hívást, vagy frissítsd az ágat magad; írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek, és újra beolvasom a merge-feltételeket;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E7_UPDATE_NEW_REVIEW": (
            "mi-issue-forge: az ágfrissítés után nem tudok kezeskedni az új headért, ezért a review újra lefut.\n"
            "\n"
            "Mi történt: a review jóváhagyta ezt: {pr_url}, a(z) {reviewed} commitnál. Az ágfrissítés után a head {head}, és nem tudom kimutatni, hogy semmi mást nem hoz, mint amit a(z) {base} ág kapott: {why}.\n"
            "\n"
            "Mit tettem: új review-t indítottam az új headre; csak akkor merge-elek, ha egy review jóváhagyja.\n"
            "\n"
            "Mit tehetsz:\n"
            "- semmit: az új review magától lefut;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "REVIEW_METHOD_UNREADABLE": (
            "mi-issue-forge: a review módszerfájlja nem olvasható, ezért nem indítottam el a review-t.\n"
            "\n"
            "Mi történt: a review-prompt előírja, hogy a reviewer először a mi-issue-forge-prompts {path} fájlját olvassa el, de ezt a fájlt nem tudtam elolvasni.\n"
            "\n"
            "Mit tettem: nem tettem ki a review-promptot; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- nézd meg, hogy a {path} rajta van-e a {owner}/mi-issue-forge-prompts live ágán (a CI emeli a mainről a live-ra), írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a review elindul;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "REPLY_FORMAT_UNREADABLE": (
            "mi-issue-forge: a(z) {step} lépés válaszformátum-fájlja nem használható, ezért nem írtam ki a(z) {step} promptot.\n"
            "\n"
            "Mi történt: a(z) {step} prompt előírja, hogy Pixi olvassa el a mi-issue-forge-prompts {path} fájlját, és annak egy formátumában válaszoljon, de a fájl nem használható: {detail}.\n"
            "\n"
            "Mit tettem: nem tettem ki a promptot; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- nézd meg, hogy a {path} rajta van-e a {owner}/mi-issue-forge-prompts live ágán (a CI emeli a mainről a live-ra), és a kulcsai egyeznek-e azokkal, amelyeket ez a program olvas, írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a(z) {step} prompt kikerül;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E10_ROUNDS_SEND_BACK_LEFT": (
            "mi-issue-forge: a javítási körök elfogytak.\n"
            "\n"
            "Mi történt: {rounds} javítási kör után a(z) {pr} pull requesten még nyitott blokkoló hibák vannak:\n"
            "{findings}\n"
            "\n"
            "Mit tettem: nem indítottam új javítást; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- dobd vissza egyszer (+{extra} kör, issue-nként egyszer), írd meg, mit kérsz: írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a következő prompt viszi a kommentedet;\n"
            "- vagy vidd tovább a pull requestet kézzel, és vedd le a pixi-execute címkét;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E11_MANUAL_ONLY": (
            "mi-issue-forge: a visszadobás utáni körök is elfogytak; a végrehajtás végleg leállt.\n"
            "\n"
            "Mi történt: a visszadobás utáni körök után a(z) {pr} pull requesten még nyitott blokkoló hibák vannak:\n"
            "{findings}\n"
            "\n"
            "Mit tettem: nem indítottam új javítást; az issue most pixi-manual-only, és a mi-issue-forge többé nem nyúl hozzá.\n"
            "\n"
            "Mit tehetsz:\n"
            "- vidd tovább a pull requestet kézzel: javítsd, nézd át, és merge-eld magad;\n"
            "- vagy zárd le a pull requestet, ha a változás nem kell, és vedd le a pixi-execute címkét."
        ),
        "E8_NOT_MERGED": (
            "mi-issue-forge: a review jóváhagyta a pull requestet, de nem merge-eltem.\n"
            "\n"
            "Mi történt: a review jóváhagyta ezt: {pr_url}, de ezek a merge-feltételek nem teljesültek: {failed}.\n"
            "Nem blokkoló hibák:\n"
            "{non_blocking}\n"
            "\n"
            "Mit tettem: nem merge-eltem; az issue most pixi-awaiting-merge.\n"
            "\n"
            "Mit tehetsz:\n"
            "- merge-eld magad a pull requestet: a következő körben leveszem a pixi-awaiting-merge és a pixi-execute címkét;\n"
            "- vagy küldd vissza (issue-nként egyszer), írd meg, mit kérsz: írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-awaiting-merge címkét; 5 perccel az utolsó változtatásod után lépek;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E25_GITHUB_UNREADABLE": (
            "mi-issue-forge: a GitHub nem ad választ erre a pull requestre, ezért leálltam.\n"
            "\n"
            "Mi történt: amikor a(z) {pr} pull requesthez {what} olvastam, a GitHub ezt válaszolta: {answer}. A valószínű ok: {cause}. Újrapróbálva sem változna a válasz.\n"
            "\n"
            "Mit tettem: leállítottam ezt a lépést; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- {fix}, írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a végrehajtás folytatódik;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E25_GITHUB_UNAVAILABLE": (
            "mi-issue-forge: a GitHub {minutes} perce nem válaszol, ezért leálltam.\n"
            "\n"
            "Mi történt: ez a lépés {since} óta vár; ebben a körben kétszer olvastam {what} a(z) {pr} pull requesthez, és a GitHub ezt válaszolta: {answer}. A valószínű ok: {cause}.\n"
            "\n"
            "Mit tettem: leállítottam ezt a lépést; az issue most pixi-needs-human.\n"
            "\n"
            "Mit tehetsz:\n"
            "- {fix}; ha a GitHub újra válaszol, írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek: a végrehajtás folytatódik;\n"
            "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
        ),
        "E25_GITHUB_UNREADABLE_GATE": (
            "mi-issue-forge: a GitHub nem ad választ erre a pull requestre, ezért nem látom, merge-elték-e.\n"
            "\n"
            "Mi történt: amikor a(z) {pr} pull requestet olvastam, a GitHub ezt válaszolta: {answer}. A valószínű ok: {cause}. Újrapróbálva sem változna a válasz.\n"
            "\n"
            "Mit tettem: mást nem; az issue pixi-awaiting-merge marad, és minden körben újra olvasom a pull requestet.\n"
            "\n"
            "Mit tehetsz:\n"
            "- {fix}: utána a következő kör a szokott módon látja a merge-et;\n"
            "- vagy, ha már merge-elted, vedd le a pixi-execute címkét: a következő kör leveszi a pixi-awaiting-merge címkét."
        ),
        "SENT_BACK": (
            SENT_BACK_LINE + "\n"
            "A következő {kind} prompt viszi a kérést; ezek után a körök után több visszadobás nincs."
        ),
        "E7_MERGED": (
            "mi-issue-forge: merge-eltem a(z) {pr_url} PR-t ({method}, commit {sha}). "
            "Minden feltétel teljesült:\n"
            "{conditions}\n"
            "A reviewer kockázati indoklása:\n"
            "{risk_basis}\n"
            "A pixi-post-review addig marad, amíg ember át nem nézte."
        ),
    },
}

# Parameter values the texts take as English words; the Hungarian texts show their own words.
EXEC_WORDS: dict[str, dict[str, str]] = {
    "en": {},
    "hu": {
        "merged": "merge-elve",
        "closed": "lezárva",
        "implement": "megvalósító",
        "review": "review",
        "fix": "javító",
        "merge check": "merge-ellenőrző",
    },
}
_LOCALIZED_PARAMS = ("state", "step", "kind")
# The word before a check name in an E4 comment.
CHECK_WORD = {"en": "check", "hu": "ellenőrzés"}
# {next} of E4_PR_CHECK: what happens once the person has fixed the pull request and removed pixi-needs-human.
NEXT_TEXT: dict[str, dict[str, str]] = {
    "en": {"review": "the review starts next round", "continue": "the review of the fix starts next round"},
    "hu": {
        "review": "a következő körben indul a review",
        "continue": "a következő körben indul a javítás review-ja",
    },
}

# E4 building blocks: code -> (what, check name, fix). The first three have no check and no fix;
# they say why no pull request could be read (E4_NO_PR). ``{url}``, ``{owner}``, ``{pr}``, ``{base}``,
# ``{default}``, ``{head}`` and ``{identifier}`` are filled in by the decision.
PR_CHECK_TEXT: dict[str, dict[str, tuple[str, str, str]]] = {
    "en": {
        "url": ("Pixi's reply gives {url}, which is not a pull request URL of the form https://github.com/{owner}/<repo>/pull/<number>", "", ""),
        "not_found": ("pull request {pr} was not found on GitHub (the repository is readable)", "", ""),
        "no_pr": ("no pull request is known for this issue", "", ""),
        "not_open": ("is not open", "open", "reopen it"),
        "draft": ("is still a draft", "not draft", "mark it ready"),
        "base": ("has base {base}, not the repository's default branch {default}", "base is the default branch", "change its base to {default}"),
        "base_unknown": ("has a base I could not compare: the repository's default branch could not be read", "base is the default branch", "check the repository on GitHub"),
        "head_ref": ("is on branch {head}, whose name does not contain {identifier}", "branch names the issue", "open it from a branch whose name contains {identifier}"),
    },
    "hu": {
        "url": ("Pixi válasza ezt adja: {url}, ez nem https://github.com/{owner}/<repo>/pull/<szám> alakú pull request-URL", "", ""),
        "not_found": ("a(z) {pr} pull request nincs meg a GitHubon (a repó olvasható)", "", ""),
        "no_pr": ("ehhez az issue-hoz nem ismerek pull requestet", "", ""),
        "not_open": ("nincs nyitva", "nyitott", "nyisd meg újra"),
        "draft": ("még draft", "nem draft", "tedd reviewra késszé (ready)"),
        "base": ("az alapága {base}, nem a repó alapértelmezett ága, a(z) {default}", "az alapág a repó alapértelmezett ága", "állítsd az alapágát erre: {default}"),
        "base_unknown": ("az alapágát nem tudtam összevetni: a repó alapértelmezett ágát nem tudtam kiolvasni", "az alapág a repó alapértelmezett ága", "nézd meg a repót a GitHubon"),
        "head_ref": ("a(z) {head} branchen van, amelynek a nevében nincs benne a(z) {identifier}", "a branch neve tartalmazza az issue azonosítóját", "nyisd meg egy olyan branchről, amelynek a nevében benne van a(z) {identifier}"),
    },
}

# GitHub read kinds (``GhTransient.read``) as the comment names them.
GITHUB_READS: dict[str, dict[str, str]] = {
    "en": {
        "pull": "the pull request",
        "repo": "the repository",
        "pull_files": "the file list",
        "workflow_runs": "the GitHub Actions runs",
        "pr_conversation": "the comments on the pull request",
        "user": "the token's own login",
        "vouch": "the commits of the branch update",
        "compare": "the comparison with the base branch",
    },
    "hu": {
        "pull": "a pull requestet",
        "repo": "a repót",
        "pull_files": "a fájllistát",
        "workflow_runs": "a GitHub Actions-futásokat",
        "pr_conversation": "a pull request kommentjeit",
        "user": "a token saját felhasználónevét",
        "vouch": "a branch-frissítés commitjait",
        "compare": "az alapággal való összevetést",
    },
}

# GitHub causes: cause key (``GhTransient.cause_key``) -> (likely cause, what to do). ``{repo}`` is the
# repository name.
GITHUB_CAUSES: dict[str, dict[str, tuple[str, str]]] = {
    "en": {
        "repo_not_visible": ("the token cannot see the repository {repo}", "give the GitHub token (GH_PAT_AGENT_REPOS) read access to {repo}"),
        "gone": ("the repository or the pull request is gone", "check that {repo} and the pull request still exist"),
        "invalid": ("GitHub refused the request as invalid", "check the pull request on GitHub, and if it looks fine, tell the mi-issue-forge maintainer"),
        "refused": ("GitHub refuses this request", "check the pull request on GitHub, and if it looks fine, tell the mi-issue-forge maintainer"),
        "network": ("GitHub could not be reached (network error or timeout)", "check GitHub's status and the sandbox's network"),
        "server": ("GitHub has a server error", "wait until GitHub works again"),
        "auth": ("the GitHub token is not accepted: it expired or was revoked", "renew the GitHub token (GH_PAT_AGENT_REPOS, Pixi's org token in 1Password vault berek, owned by {login})"),
        "forbidden": ("the GitHub token lacks a permission for {repo}, or GitHub's rate limit was hit", "check the token's (GH_PAT_AGENT_REPOS) permissions for {repo}, such as Actions: Read-only for the workflow runs, or wait for the rate limit to reset"),
        "timeout": ("GitHub timed out", "wait until GitHub answers again"),
        "rate_limit": ("GitHub's rate limit was hit", "wait for the rate limit to reset"),
        "not_found": ("GitHub answers 404 for something that should exist", "check that the pull request and its last commit still exist"),
        "no_client": ("the program has no GitHub client: the GitHub token is not set up", "set up the GitHub token (GH_PAT_AGENT_REPOS, Pixi's org token in 1Password vault berek) for the workflow"),
    },
    "hu": {
        "repo_not_visible": ("a token nem látja a(z) {repo} repót", "adj a GitHub-tokennek (GH_PAT_AGENT_REPOS) olvasási jogot a(z) {repo} repóhoz"),
        "gone": ("a repó vagy a pull request megszűnt", "nézd meg, megvan-e még a(z) {repo} és a pull request"),
        "invalid": ("a GitHub érvénytelennek vette a kérést", "nézd meg a pull requestet a GitHubon, és ha rendben van, szólj a mi-issue-forge karbantartójának"),
        "refused": ("a GitHub elutasítja ezt a kérést", "nézd meg a pull requestet a GitHubon, és ha rendben van, szólj a mi-issue-forge karbantartójának"),
        "network": ("a GitHub nem volt elérhető (hálózati hiba vagy időtúllépés)", "nézd meg a GitHub állapotát és a sandbox hálózatát"),
        "server": ("a GitHubon szerverhiba van", "várd meg, amíg a GitHub újra működik"),
        "auth": ("a GitHub nem fogadja el a tokent: lejárt vagy visszavonták", "újítsd meg a GitHub-tokent (GH_PAT_AGENT_REPOS, Pixi szervezeti tokenje a berek 1Password-tárolóban, a {login} fiók tulajdona)"),
        "forbidden": ("a tokennek nincs meg egy joga a(z) {repo} repóhoz, vagy elérte a GitHub sebességkorlátját", "nézd meg a token (GH_PAT_AGENT_REPOS) jogait a(z) {repo} repóhoz, például az Actions: Read-only jogot a workflow-futásokhoz, vagy várd meg, amíg a sebességkorlát lejár"),
        "timeout": ("a GitHub időtúllépéssel válaszolt", "várd meg, amíg a GitHub újra válaszol"),
        "rate_limit": ("elérte a GitHub sebességkorlátját", "várd meg, amíg a sebességkorlát lejár"),
        "not_found": ("a GitHub 404-et ad valamire, aminek léteznie kell", "nézd meg, megvan-e még a pull request és az utolsó commitja"),
        "no_client": ("a programnak nincs GitHub-kliense: a GitHub-token nincs beállítva", "állítsd be a workflow GitHub-tokenjét (GH_PAT_AGENT_REPOS, Pixi szervezeti tokenje a berek 1Password-tárolóban)"),
    },
}


# Recognition of the program's own comments (BER-980 M1): the first line of every text, normalised. A
# ``{name}`` in a first line (E15_*, E24, E25_GITHUB_UNAVAILABLE) is a wildcard, so each code is told apart
# by its fixed words. The two MANUAL_ONLY codes share one text and read back as ``E19_MANUAL_ONLY``.
EXEC_FIRST_LINES: dict[str, dict[str, str]] = {
    lang: {code: normalize(text.partition("\n")[0]) for code, text in texts.items()}
    for lang, texts in EXEC_TEXTS.items()
}


_FIRST_LINE_RES: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (code, first_line_re(line))
    for lang in EXEC_FIRST_LINES
    for code, line in EXEC_FIRST_LINES[lang].items()
)


def exec_comment_code(body: str) -> str | None:
    """The code of a program comment (a key of ``EXEC_TEXTS``), read back from its first line; None for any
    other comment. Both languages count. ``E21_MANUAL_ONLY`` reads as ``E19_MANUAL_ONLY`` (the same text)."""
    first = normalize(body.partition("\n")[0])
    for code, pattern in _FIRST_LINE_RES:
        if pattern.fullmatch(first):
            return code
    return None


def exec_program_text(code: str, lang: str, **params: object) -> str:
    """A program comment. ``state`` (merged | closed), ``step`` and ``kind`` (implement | review |
    fix) are English words and are shown in the language of the text."""
    words = EXEC_WORDS[lang]
    shown = {
        k: words.get(v, v) if k in _LOCALIZED_PARAMS and isinstance(v, str) else v
        for k, v in params.items()
    }
    return EXEC_TEXTS[lang][code].format(**shown)
