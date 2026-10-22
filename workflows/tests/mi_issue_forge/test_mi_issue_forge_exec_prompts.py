"""Stage 2 prompts: assembly bytes, recognition, meta read-back, reply parsers, program texts (BER-980).

The goldens in ``fixtures/golden_execute/`` are produced by the spec repo's ``tools/assemble.py`` (BER-985 U2: the
spec draft copy of it, see the fixtures README) and never by ``exec_prompts``.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import re
import shutil
import string
from functools import lru_cache

import pytest
from _mi_issue_forge_fakes import FIXTURES, heads as stage1_heads, make_cfg

import mi_issue_forge.exec_prompts as ep
import mi_issue_forge.prompts as prompts

GOLDEN = FIXTURES / "golden_execute"
EXAMPLES = FIXTURES / "execute_examples"
PKG_PROMPTS = FIXTURES / "execute_package_prompts"
PKG_GOLDEN = FIXTURES / "execute_package_golden"

EXAMPLE_KIND = {"implement": "implement", "review": "pr_review", "code-review": "pr_review", "fix": "fix"}
EXAMPLE_NAMES = sorted(p.stem for p in EXAMPLES.glob("*.json"))
# BER-980 E19 redesign (D-38, D-30, D-57) and BER-985 (D-64, D-49): the examples that are not in the package (the spec repo adds them).
NEW_EXAMPLE_STEMS = (
    "implement-continue", "code-review-continue", "fix-continue", "code-review-retry-format",
    "code-review-nopreview-why",
    # BER-985 (D-64, D-49): the merge gate sends a conflict and a missing quote back
    "fix-gate-conflict", "fix-gate-retry-format", "code-review-retry-risk-none",
    # BER-980 D-96 (temporary): the repository is on GUIDES_REPOS (the spec assembler does not know the guides yet)
    "implement-guides", "implement-request-guides", "implement-continue-guides", "code-review-guides",
    "code-review-guides-preview", "fix-guides", "fix-request-guides",
)
NEW_EXAMPLE_NAMES = sorted(f"{stem}.{lang}" for stem in NEW_EXAMPLE_STEMS for lang in ("en", "hu"))
PACKAGE_EXAMPLE_NAMES = [n for n in EXAMPLE_NAMES if n not in NEW_EXAMPLE_NAMES]

# The replacements that turn a package prompt into the data file. D-1 (BER-980): the description is the
# description, "plan" is only the plan document. D-11 (BER-980 K6 and V13, user 2026-10-20), the three last
# pairs of "review": the risk is judged by a separate fresh-context subagent, and a pull request whose last
# commit has no CI run gets the repository's checks run by the reviewer. BER-985 U2 (the pairs after those): the
# description is checked against the code (D-66), the Trace and the no-runtime-effect case (D-67, D-68), the review
# method file and the blocking definition (D-69, D-70), the review's exemption from the running app (Q18) and the
# Translation-only line (D-76), in implement 5, review 10 and fix 2 pairs per language.
PROMPT_REPLACEMENTS = {
    "en": {
        "implement": [
            ("deliver the change its description plans", "deliver the change its description describes"),
            ("The description is the approved plan;", "The description is approved;"),
            ("check that the plan still holds", "check that the description still holds"),
            ("If the plan no longer matches the code", "If the description no longer matches the code"),
            # BER-985 U2 (D-66, D-67, D-68, D-76): step 1 traces before it trusts, step 4 has a Trace and a
            # no-runtime-effect case, and the reply format gets the Translation-only line.
            (
                (
                    "1. Before you change anything, check that the description still holds: "
                    "the repository under Context › Repository, the code the description cites, every decision under Assumptions, and the recommended option of every open question. "
                    "If the description no longer matches the code, contradicts itself, needs more than the one repository it names, or needs access you don't have, don't improvise: "
                    "change nothing, and reply Needs human."
                ),
                (
                    "1. Before you change anything, check the description against the code. "
                    "The description cites code at the commit under Context › Code read at. Check whether the default branch has moved since: open every cited file on the default branch now, find each quoted line, and work from where it is now; where a quote is gone, the code decides. "
                    "What it says about the code (what a line refers to, which function runs, the root cause) is a hypothesis: "
                    "trace everything your change rests on yourself, along the path the test or the user actually takes, on the current default branch. "
                    "Check as well the repository under Context › Repository, every decision under Assumptions, and the recommended option of every open question. "
                    "If your trace differs only in a fact (a wrong function name or line) and the goal and the Scope stay the same, work by the code, and name every difference in the pull request's description and in your reply, above its last lines. "
                    "If it changes the Scope or the root cause, or the description contradicts itself, needs more than the one repository it names, or needs access you don't have, don't improvise: "
                    "change nothing, and reply Needs human."
                ),
            ),
            (
                (
                    "4. "
                    "Verify on the running app that every acceptance criterion holds, the way its \"Verified by\" says."
                ),
                (
                    "4. Verify that every acceptance criterion holds, the way its \"Verified by\" says; "
                    "for a Trace, follow the named path in the code yourself and quote file:line for every step of it. "
                    "If the change has no runtime effect (only comments or docs), skip the preview and the browser: "
                    "for every claim you changed, show the command whose output proves it (for example a search that finds the named function, or a test run with temporary logging that shows the named function runs), and take the temporary logging out before you push. "
                    "Verify any other change on the running app."
                ),
            ),
            (
                "Otherwise, show that the app starts",
                "For a change that is neither, show that the app starts",
            ),
            (
                "If the pull request is ready for review and every acceptance criterion held on the running app, reply:",
                (
                    "In the Translation-only line, write yes only if every changed file of the pull request changes only translated text, followed by the command of the project's own check that every key exists in every language and the placeholders match, and its output; "
                    "if anything else changed, or the project has no such check, write no.\n\nIf the pull request is ready for review and every acceptance criterion held, verified as step 4 says, reply:"
                ),
            ),
            (
                "<why this repository has no preview>>\n\nIn every other case, including",
                (
                    "<why this repository has no preview>>\nTranslation-only: <yes: "
                    "<the check's command> → <its output> | no>\n\nIn every other case, including"
                ),
            ),
        ],
        "review": [
            ("or the plan in the description is itself wrong.", "or the description itself is wrong."),
            (
                "and CI is green on the last commit.",
                "and CI is green on the last commit. If the pull request's last commit has no CI run, run the "
                "repository's checks yourself, as the per-repository checks list of your drill says; a failing "
                "check is a blocking finding.",
            ),
            (
                "- Previous findings: check each one below in the code and on the running app.",
                "- Previous findings: check each one below in the code and on the running app.\n"
                "- Risk: this subagent sees only the diff against the base branch, nothing else, and judges the "
                "risk of merging this without a person. It first quotes the diff lines its judgement rests on, "
                "then decides: HIGH if the change is architectural (a new service or component, a new connection "
                "between systems, a change to the data model); if it touches authentication, permissions, "
                "secrets, payments, data integrity, a database schema or migration, CI, deployment or "
                "infrastructure, a public API contract or dependencies; and whenever it is unsure. LOW otherwise.",
            ),
            (
                "Judge the risk of merging this without a person: first quote the diff lines the judgement rests "
                "on, then decide. HIGH if the change is architectural (a new service or component, a new "
                "connection between systems, a change to the data model); if it touches authentication, "
                "permissions, secrets, payments, data integrity, a database schema or migration, CI, deployment "
                "or infrastructure, a public API contract or dependencies; and whenever you are unsure. LOW "
                "otherwise.",
                "Write the risk subagent's decision into the Risk line, and the diff lines it quoted under Risk "
                "basis. Your verdict doesn't change them.",
            ),
            # BER-985 U2 (D-66..D-70, D-76, Q18): the code decides, Acceptance and Approve without the app for a
            # comment-only diff, the method file, the blocking definition, the Translation-only line.
            (
                "and you judge it only by the issue, the pull request, the running app and the findings below",
                "and you judge it by the code, the issue, the pull request, the running app and the findings below",
            ),
            (
                "\n\nThe issue's description is the contract: its Scope",
                (
                    "\n\nRead {{review_method}} first: "
                    "it is the method of this review; "
                    "the Acceptance, Code and Previous findings subagents below follow it, the Risk subagent does not.\n\nThe issue's description is the contract: "
                    "its Scope"
                ),
            ),
            (
                "together with any request above.",
                (
                    "together with any request above. What it says about the code is a claim to check, not a fact: "
                    "where the description and the code disagree, the code decides, and the difference is a finding."
                ),
            ),
            (
                (
                    "- Acceptance: "
                    "every acceptance criterion holds on the running app, checked the way its \"Verified by\" says."
                ),
                (
                    "- Acceptance: every acceptance criterion holds, checked the way its \"Verified by\" says; "
                    "for a Trace, follow the named path in the code yourself and quote file:line for every step of it. "
                    "Decide from the diff yourself whether the change has a runtime effect: "
                    "if it changes only comments or docs, prove every changed claim with a command you run and its output, without the running app; "
                    "otherwise check on the running app."
                ),
            ),
            (
                (
                    "- Code: "
                    "read the whole diff against the base branch for correctness, regressions outside the change, security, and whether it stays within Scope."
                ),
                (
                    "- Code (run this subagent at high reasoning effort): "
                    "read the whole diff against the base branch as the method says, for correctness, regressions outside the change, security, and whether it stays within Scope. "
                    "Trace yourself the path the tests named under Proof actually take, from the test to the code it runs; "
                    "every new or changed comment, doc and message must be true to the code."
                ),
            ),
            (
                "Every other finding is non-blocking.",
                (
                    "A new or changed comment, doc or message that states something untrue about the code is blocking when it sends the reader to the wrong place or the wrong behavior (a wrong function, default or path); "
                    "loose wording that misleads no one is non-blocking. "
                    "A blocking finding quotes in its Evidence the code line it rests on, as file:line `code`, or, for a red check or a failing test, the command and its output; "
                    "without that it is not blocking. A Translation-only: "
                    "yes in the implement or fix reply that is not true is blocking. "
                    "Every other finding is non-blocking."
                ),
            ),
            (
                (
                    "- Approve: "
                    "no blocking finding is open, and you verified every acceptance criterion on the running app."
                ),
                (
                    "- Approve: "
                    "no blocking finding is open, and you verified every acceptance criterion as the Acceptance check above says (on the running app, unless the diff changes only comments or docs)."
                ),
            ),
            (
                "Evidence: <what you ran or saw>",
                (
                    "Evidence: <what you ran or saw; "
                    "for a blocking finding the quoted code line as file:line `code`, or the failing command and its output>"
                ),
            ),
            (
                "Reply in exactly this format, and end the reply with its last line",
                (
                    "Translation-only: "
                    "write confirmed only if the implement or fix reply on this issue says Translation-only: "
                    "yes, every changed file in the diff changes only translated text, and you ran the project's own key and placeholder check yourself and it passed; "
                    "otherwise write not confirmed.\n\nReply in exactly this format, and end the reply with its last line"
                ),
            ),
            (
                "Blocked by: <with Needs human, what stops the review; otherwise \"None\">",
                (
                    "Blocked by: <with Needs human, what stops the review; otherwise \"None\">\nTranslation-only: "
                    "<confirmed | not confirmed>"
                ),
            ),
            # BER-985 D-85, D-86, D-89 (owner 2026-10-21, "Legyen, most épül"): the second classifier (Needs a person), the security subagent, and the Code subagent reading the code first; the format line and the keyword stay English.
            (
                'the Acceptance, Code and Previous findings subagents below follow it, the Risk subagent does not.',
                'the Acceptance, Code, Previous findings and Security subagents below follow it, the Risk and Needs a person subagents do not.',
            ),
            (
                '- Code (run this subagent at high reasoning effort): read the whole diff against the base branch as the method says, for correctness, regressions outside the change, security, and whether it stays within Scope.',
                "- Code (run this subagent at high reasoning effort): start from the diff and the code. Read the whole diff against the base branch as the method says, for correctness, regressions outside the change and security, and write down your own findings first; only then read the issue's Scope and check that the change stays within it; read the pull request's description and Pixi's implement and fix replies on this issue last, only to compare them with what you found.",
            ),
            (
                'and whenever it is unsure. LOW otherwise.',
                "and whenever it is unsure. LOW otherwise.\n- Needs a person: this subagent sees only the diff against the base branch, nothing else, not even the Risk subagent's decision, and decides only whether this particular change needs a person before it merges even where the Risk rules above would call it LOW. It first quotes the one diff line its decision rests on most, then decides: yes if it needs a person, and whenever it is unsure; no otherwise.\n- Security (run this subagent at high reasoning effort): read the whole diff against the base branch as the method says, with the code it touches, only for security: permissions and authentication, secrets, input handling and injection, data exposure, and whether a limit, check or guard can be bypassed. A security problem it finds is a blocking finding like any other, with the code line it rests on quoted in its Evidence.",
            ),
            (
                "Write the risk subagent's decision into the Risk line, and the diff lines it quoted under Risk basis. Your verdict doesn't change them.",
                "Write the risk subagent's decision into the Risk line, and the diff lines it quoted under Risk basis; write the Needs a person subagent's decision, with the diff line it quoted, into the Needs a person line. Your verdict doesn't change them.",
            ),
            (
                '- `<quoted diff line>` (<file>) — <what it means for the risk>, one per line\nPrevious findings:',
                '- `<quoted diff line>` (<file>) — <what it means for the risk>, one per line\nNeeds a person: <yes | no> — `<quoted diff line>` (<file>) — <why this change does or does not need a person>\nPrevious findings:',
            ),
        ],
        "fix": [
            # BER-985 U2 (D-76): the Translation-only line in the fix reply.
            (
                "If you pushed your fix, or everything turned out to need no change, reply:",
                (
                    "In the Translation-only line, write yes only if every changed file of the pull request, after your fix, changes only translated text, followed by the command of the project's own check that every key exists in every language and the placeholders match, and its output; "
                    "if anything else changed, or the project has no such check, write no.\n\nIf you pushed your fix, or everything turned out to need no change, reply:"
                ),
            ),
            (
                "<why this repository has no preview>>\n\nIn every other case, reply:",
                (
                    "<why this repository has no preview>>\nTranslation-only: <yes: "
                    "<the check's command> → <its output> | no>\n\nIn every other case, reply:"
                ),
            ),
        ],
    },
    "hu": {
        "implement": [
            ("a leírásában tervezett változást", "a leírásában szereplő változást"),
            ("A leírás a jóváhagyott terv;", "A leírás jóvá van hagyva;"),
            ("ellenőrizd, hogy a terv még érvényes", "ellenőrizd, hogy a leírás még érvényes"),
            ("Ha a terv már nem egyezik a kóddal", "Ha a leírás már nem egyezik a kóddal"),
            # BER-985 U2 (D-66, D-67, D-68, D-76): step 1 traces before it trusts, step 4 has a Trace and a
            # no-runtime-effect case, and the reply format gets the Translation-only line.
            (
                (
                    "1. Mielőtt bármit változtatsz, ellenőrizd, hogy a leírás még érvényes: "
                    "a Háttér › Repó alatt megnevezett repó, a kód, amelyre a leírás hivatkozik, a Feltételezések minden döntése és minden nyitott kérdés javasolt lehetősége. "
                    "Ha a leírás már nem egyezik a kóddal, ellentmond önmagának, több repót igényel annál az egynél, amelyet megnevez, vagy olyan hozzáférést igényel, amellyel nem rendelkezel, ne rögtönözz: "
                    "semmit ne változtass, és Needs human választ adj."
                ),
                (
                    "1. Mielőtt bármit változtatsz, vesd össze a leírást a kóddal. "
                    "A leírás a Háttér › Kód olvasva alatti commiton idézi a kódot. Nézd meg, elmozdult-e azóta az alapág: minden hivatkozott fájlt nyiss meg most az alapágon, keresd meg az idézett sorokat, és onnan dolgozz, ahol most vannak; ahol egy idézet eltűnt, a kód dönt. "
                    "Amit a kódról állít (mire mutat egy sor, melyik függvény fut, mi a kiváltó ok), az feltételezés: "
                    "mindent, amire a változtatásod épül, magad kövess végig azon az úton, amelyet a teszt vagy a felhasználó ténylegesen bejár, a repó mostani alapágán. "
                    "Ellenőrizd a Háttér › Repó alatt megnevezett repót, a Feltételezések minden döntését és minden nyitott kérdés javasolt lehetőségét is. "
                    "Ha a követésed csak egy tényben tér el (rossz függvénynév vagy sor), és a cél és a Hatókör ugyanaz marad, a kód szerint dolgozz, és minden eltérést nevezz meg a pull request leírásában és a válaszodban, az utolsó sorai fölött. "
                    "Ha a Hatókört vagy a kiváltó okot változtatja meg, vagy a leírás ellentmond önmagának, több repót igényel annál az egynél, amelyet megnevez, vagy olyan hozzáférést, amellyel nem rendelkezel, ne rögtönözz: "
                    "semmit ne változtass, és Needs human választ adj."
                ),
            ),
            (
                (
                    "4. "
                    "A futó alkalmazáson ellenőrizd, hogy minden elfogadási feltétel teljesül, úgy, ahogy az „Igazolja” mezője mondja."
                ),
                (
                    "4. "
                    "Ellenőrizd, hogy minden elfogadási feltétel teljesül, úgy, ahogy az „Igazolja” mezője mondja; "
                    "Követésnél a megnevezett utat magad kövesd végig a kódban, és minden lépéséhez idézz fájl:sort. "
                    "Ha a változásnak nincs futási hatása (csak komment vagy doksi), a preview és a böngésző elmarad: "
                    "minden megváltoztatott állításhoz mutasd meg azt a parancsot, amelynek a kimenete bizonyítja (például egy keresést, amely megtalálja a megnevezett függvényt, vagy egy tesztfuttatást ideiglenes naplózással, amely megmutatja, hogy a megnevezett függvény fut), és az ideiglenes naplózást pusholás előtt vedd ki. "
                    "Minden más változást a futó alkalmazáson ellenőrizz."
                ),
            ),
            (
                "Egyébként mutasd meg, hogy az alkalmazás elindul",
                "Ha a változás egyik sem, mutasd meg, hogy az alkalmazás elindul",
            ),
            (
                "Ha a pull request reviewra kész, és minden elfogadási feltétel teljesült a futó alkalmazáson, ezt válaszold:",
                (
                    "A Translation-only sorba yes csak akkor kerül, ha a pull request minden megváltozott fájljában csak fordított szöveg változott, utána a projekt saját ellenőrzésének parancsa (minden kulcs minden nyelven megvan, a helyőrzők egyeznek) és a kimenete; "
                    "ha bármi más is változott, vagy a projektnek nincs ilyen ellenőrzése, no.\n\nHa a pull request reviewra kész, és minden elfogadási feltétel teljesült, a 4. "
                    "lépés szerint ellenőrizve, ezt válaszold:"
                ),
            ),
            (
                "<miért nincs ennek a repónak preview-ja>>\n\nMinden más esetben, akkor is",
                (
                    "<miért nincs ennek a repónak preview-ja>>\nTranslation-only: <yes: "
                    "<az ellenőrzés parancsa> → <a kimenete> | no>\n\nMinden más esetben, akkor is"
                ),
            ),
        ],
        "review": [
            ("vagy maga a leírásban álló terv hibás.", "vagy maga a leírás hibás."),
            (
                "a CI zöld az utolsó commiton.",
                "a CI zöld az utolsó commiton. Ha a pull request utolsó commitján nem futott CI, a repó "
                "ellenőrzéseit magad futtasd, ahogy a szállítási rended repónkénti ellenőrzéslistája mondja; "
                "egy elbukó ellenőrzés blokkoló hiba.",
            ),
            (
                "- Korábbi hibák: mindegyiket ellenőrizd a kódban és a futó alkalmazáson.",
                "- Korábbi hibák: mindegyiket ellenőrizd a kódban és a futó alkalmazáson.\n"
                "- Kockázat: ez a subagent csak a diffet látja az alapághoz képest, mást nem, és azt ítéli meg, "
                "mekkora a kockázata annak, ha ez ember nélkül kerül be. Előbb idézi a diff azon sorait, "
                "amelyekre az ítélete épül, és csak utána dönt: HIGH, ha a változás architektúrális (új "
                "szolgáltatás vagy komponens, új kapcsolat rendszerek között, az adatmodell változása); ha "
                "hitelesítést, jogosultságot, titkokat, fizetést, adatintegritást, adatbázis-sémát vagy "
                "migrációt, CI-t, deployt vagy infrastruktúrát, nyilvános API-szerződést vagy függőségeket "
                "érint; és minden olyan esetben, amikor bizonytalan. Egyébként LOW.",
            ),
            (
                "Ítéld meg, mekkora a kockázata annak, ha ez ember nélkül kerül be: előbb idézd a diff azon "
                "sorait, amelyekre az ítéleted épül, és csak utána dönts. HIGH, ha a változás architektúrális "
                "(új szolgáltatás vagy komponens, új kapcsolat rendszerek között, az adatmodell változása); ha "
                "hitelesítést, jogosultságot, titkokat, fizetést, adatintegritást, adatbázis-sémát vagy "
                "migrációt, CI-t, deployt vagy infrastruktúrát, nyilvános API-szerződést vagy függőségeket "
                "érint; és minden olyan esetben, amikor bizonytalan vagy. Egyébként LOW.",
                "A kockázati subagent döntését írd a Risk sorba, az általa idézett diff-sorokat pedig a Risk "
                "basis alá. A verdikted ezeken nem változtat.",
            ),
            # BER-985 U2 (D-66..D-70, D-76, Q18): the code decides, Acceptance and Approve without the app for a
            # comment-only diff, the method file, the blocking definition, the Translation-only line.
            (
                "és csak az issue, a pull request, a futó alkalmazás és a lenti hibák alapján ítélsz",
                "és a kód, az issue, a pull request, a futó alkalmazás és a lenti hibák alapján ítélsz",
            ),
            (
                "\n\nAz issue leírása a szerződés:",
                (
                    "\n\nElőször olvasd el a {{review_method}} fájlt: "
                    "ez ennek a reviewnak a módszere; "
                    "a lenti Elfogadás, Kód és Korábbi hibák subagent ezt követi, a Kockázat subagent nem.\n\nAz issue leírása a szerződés:"
                ),
            ),
            (
                "a fenti kéréssel együtt, ha van.",
                (
                    "a fenti kéréssel együtt, ha van. Amit a kódról állít, az ellenőrizendő állítás, nem tény: "
                    "ahol a leírás és a kód ellentmond, a kód dönt, és az eltérés hiba."
                ),
            ),
            (
                (
                    "- Elfogadás: "
                    "minden elfogadási feltétel teljesül a futó alkalmazáson, úgy ellenőrizve, ahogy az „Igazolja” mezője mondja."
                ),
                (
                    "- Elfogadás: "
                    "minden elfogadási feltétel teljesül, úgy ellenőrizve, ahogy az „Igazolja” mezője mondja; "
                    "Követésnél a megnevezett utat magad kövesd végig a kódban, és minden lépéséhez idézz fájl:sort. "
                    "A diffből magad döntsd el, van-e a változásnak futási hatása: "
                    "ha csak kommentet vagy doksit változtat, minden megváltozott állítást egy általad futtatott parancs kimenetével bizonyíts, futó alkalmazás nélkül; "
                    "minden más esetben a futó alkalmazáson ellenőrizz."
                ),
            ),
            (
                (
                    "- Kód: olvasd végig a teljes diffet az alapághoz képest: "
                    "helyesség, regresszió a változáson kívül, biztonság, és hogy a Hatókörön belül marad-e."
                ),
                (
                    "- Kód (ezt a subagentet magas reasoning efforttal futtasd): "
                    "olvasd végig a teljes diffet az alapághoz képest, ahogy a módszer mondja: "
                    "helyesség, regresszió a változáson kívül, biztonság, és hogy a Hatókörön belül marad-e. "
                    "Magad kövesd végig az utat, amelyet az Igazolásban megnevezett tesztek ténylegesen bejárnak, a teszttől a kódig, amelyet futtatnak; "
                    "minden új vagy módosított kommentnek, doksinak és üzenetnek igaznak kell lennie a kódra."
                ),
            ),
            (
                "Minden más hiba nem blokkoló.",
                (
                    "Egy új vagy módosított komment, doksi vagy üzenet, amely nem igazat állít a kódról, blokkoló, ha rossz helyre vagy rossz működéshez vezeti az olvasót (rossz függvény, alapérték vagy út); "
                    "a laza, de senkit félre nem vezető megfogalmazás nem blokkoló. "
                    "A blokkoló hiba Evidence mezője idézi azt a kódsort, amelyre épül, fájl:sor `kód` alakban, piros ellenőrzésnél vagy elbukó tesztnél a parancsot és a kimenetét; "
                    "enélkül nem blokkoló. A megvalósító vagy a javító válasz nem igaz Translation-only: "
                    "yes sora blokkoló. Minden más hiba nem blokkoló."
                ),
            ),
            (
                (
                    "- Approve: "
                    "nincs nyitott blokkoló hiba, és minden elfogadási feltételt ellenőriztél a futó alkalmazáson."
                ),
                (
                    "- Approve: "
                    "nincs nyitott blokkoló hiba, és minden elfogadási feltételt ellenőriztél, ahogy a fenti Elfogadás pont mondja (a futó alkalmazáson, kivéve ha a diff csak kommentet vagy doksit változtat)."
                ),
            ),
            (
                "Evidence: <mit futtattál vagy láttál>",
                (
                    "Evidence: <mit futtattál vagy láttál; "
                    "blokkoló hibánál az idézett kódsor fájl:sor `kód` alakban, vagy az elbukó parancs és a kimenete>"
                ),
            ),
            (
                "Pontosan ebben a formátumban válaszolj",
                (
                    "Translation-only: "
                    "confirmed csak akkor, ha az issue megvalósító vagy javító válasza Translation-only: "
                    "yes, a diff minden megváltozott fájljában csak fordított szöveg változott, és a projekt saját kulcs- és helyőrző-ellenőrzését magad futtattad, és átment; "
                    "egyébként not confirmed.\n\nPontosan ebben a formátumban válaszolj"
                ),
            ),
            (
                "Blocked by: <Needs human esetén: mi akadályozza a reviewt; egyébként „None”>",
                (
                    "Blocked by: <Needs human esetén: mi akadályozza a reviewt; egyébként „None”>\nTranslation-only: "
                    "<confirmed | not confirmed>"
                ),
            ),
            # BER-985 D-85, D-86, D-89 (owner 2026-10-21, "Legyen, most épül"): the second classifier (Needs a person), the security subagent, and the Code subagent reading the code first; the format line and the keyword stay English.
            (
                'a lenti Elfogadás, Kód és Korábbi hibák subagent ezt követi, a Kockázat subagent nem.',
                'a lenti Elfogadás, Kód, Korábbi hibák és Biztonság subagent ezt követi, a Kockázat és az Ember kell subagent nem.',
            ),
            (
                '- Kód (ezt a subagentet magas reasoning efforttal futtasd): olvasd végig a teljes diffet az alapághoz képest, ahogy a módszer mondja: helyesség, regresszió a változáson kívül, biztonság, és hogy a Hatókörön belül marad-e.',
                '- Kód (ezt a subagentet magas reasoning efforttal futtasd): a diffből és a kódból indulj. Olvasd végig a teljes diffet az alapághoz képest, ahogy a módszer mondja: helyesség, regresszió a változáson kívül és biztonság, és előbb írd le az általad talált hibákat; csak utána olvasd el az issue Hatókörét, és ellenőrizd, hogy a változás azon belül marad-e; a pull request leírását és Pixi megvalósító és javító válaszait ezen az issue-n a végén olvasd el, csak összevetésre azzal, amit találtál.',
            ),
            (
                'Egyébként LOW.',
                'Egyébként LOW.\n- Ember kell: ez a subagent csak a diffet látja az alapághoz képest, mást nem, a Kockázat subagent döntését sem, és csak azt dönti el, kell-e ehhez a változáshoz ember a merge előtt akkor is, ha a fenti Kockázat-szabályok szerint LOW volna. Előbb idézi a diff azt az egy sorát, amelyre a döntése leginkább épül, és csak utána dönt: yes (kell ember), ha kell, és minden olyan esetben, amikor bizonytalan; egyébként no (nem kell).\n- Biztonság (ezt a subagentet magas reasoning efforttal futtasd): olvasd végig a teljes diffet az alapághoz képest, ahogy a módszer mondja, a kóddal együtt, amelyet érint, csak biztonsági szemmel: jogosultság és hitelesítés, titkok, bemenetkezelés és injekció, adatszivárgás, és hogy megkerülhető-e egy korlát, ellenőrzés vagy védelem. Az általa talált biztonsági probléma ugyanúgy blokkoló hiba, mint a többi: az Evidence mezője idézi azt a kódsort, amelyre épül.',
            ),
            (
                'A kockázati subagent döntését írd a Risk sorba, az általa idézett diff-sorokat pedig a Risk basis alá. A verdikted ezeken nem változtat.',
                'A kockázati subagent döntését írd a Risk sorba, az általa idézett diff-sorokat pedig a Risk basis alá; az Ember kell subagent döntését az általa idézett diff-sorral együtt a Needs a person sorba. A verdikted ezeken nem változtat.',
            ),
            (
                '- `<idézett diff-sor>` (<fájl>) — <mit jelent a kockázatra nézve>, soronként egy\nPrevious findings:',
                '- `<idézett diff-sor>` (<fájl>) — <mit jelent a kockázatra nézve>, soronként egy\nNeeds a person: <yes | no> — `<idézett diff-sor>` (<fájl>) — <miért kell vagy nem kell ehhez a változáshoz ember>\nPrevious findings:',
            ),
        ],
        "fix": [
            # BER-985 U2 (D-76): the Translation-only line in the fix reply.
            (
                "Ha pusholtad a javításodat, vagy kiderült, hogy semmit nem kell változtatni, ezt válaszold:",
                (
                    "A Translation-only sorba yes csak akkor kerül, ha a pull request minden megváltozott fájljában a javításod után is csak fordított szöveg változott, utána a projekt saját ellenőrzésének parancsa (minden kulcs minden nyelven megvan, a helyőrzők egyeznek) és a kimenete; "
                    "ha bármi más is változott, vagy a projektnek nincs ilyen ellenőrzése, no.\n\nHa pusholtad a javításodat, vagy kiderült, hogy semmit nem kell változtatni, ezt válaszold:"
                ),
            ),
            (
                "<miért nincs ennek a repónak preview-ja>>\n\nMinden más esetben ezt válaszold:",
                (
                    "<miért nincs ennek a repónak preview-ja>>\nTranslation-only: <yes: "
                    "<az ellenőrzés parancsa> → <a kimenete> | no>\n\nMinden más esetben ezt válaszold:"
                ),
            ),
        ],
    },
}

# BER-985 Q19 (owner answer, 2026-10-21): the package assembler's later-review rule drops the non-blocking findings;
# the spec repo's assembler asks for every new finding. Round 1 goldens do not hold the old sentence.
ASSEMBLY_REPLACEMENTS = {
    "en": [(
        "This is not the first review: report a new finding only if it is blocking.",
        "This is not the first review: report every new finding, as blocking or non-blocking; "
        "only a blocking finding starts a new round.",
    )],
    "hu": [(
        "Ez nem az első review: új hibát csak akkor jelezz, ha blokkoló.",
        "Ez nem az első review: minden új hibát jelezz, blokkolóként vagy nem blokkolóként; "
        "új kört csak a blokkoló indít.",
    )],
}

# The reply format of the three stage-2 prompts is one ```json block at the end of the reply.
# Applied after ``PROMPT_REPLACEMENTS`` and before ``GUIDE_PLACEHOLDERS``, to the package text with the literal Preview line, so
# the package golden gets the same pairs (``test_exec_golden_is_package_golden_with_d1``). Per language: implement 4, review 5, fix 4.
JSON_REPLY_REPLACEMENTS = {
    'en': {
        'implement': [
            (
                "Reply in exactly one of these formats, and end the reply with the format's last line, without a Linear-Status line: the program reads the format to move the issue on. Post no other comment on this issue: Linear posts your reply as a comment.",
                'Reply in exactly one of these formats, as one ```json block at the end of the reply, with nothing after the block and without a Linear-Status line: the program reads the block to move the issue on. Anything you want a person to read goes before the block. The keys and values stay in English. Post no other comment on this issue: Linear posts your reply as a comment.',
            ),
            (
                'In the Translation-only line, write yes only if every changed file of the pull request changes only',
                'In Translation-only, write yes only if every changed file of the pull request changes only',
            ),
            (
                'reply:\n'
                '\n'
                'PR: <pull request URL>\n'
                'Preview: <preview URL | None: <why this repository has no preview>>\n'
                "Translation-only: <yes: <the check's command> → <its output> | no>\n",
                'reply:\n'
                '\n'
                '```json\n'
                '{\n'
                '  "PR": "<pull request URL>",\n'
                '  "Preview": "<preview URL | None: <why this repository has no preview>>",\n'
                '  "Translation-only": "<yes: <the check\'s command> → <its output> | no>"\n'
                '}\n'
                '```\n',
            ),
            (
                'reply:\n'
                '\n'
                'Needs human: <what stops you, with the pull request URL if there is one>',
                'reply:\n'
                '\n'
                '```json\n'
                '{"Needs human": "<what stops you, with the pull request URL if there is one>"}\n'
                '```',
            ),
        ],
        'review': [
            (
                'A Translation-only: yes in the implement or fix reply that is not true is blocking.',
                'A "Translation-only": "yes: …" in the implement or fix reply that is not true is blocking.',
            ),
            (
                "Write the risk subagent's decision into the Risk line, and the diff lines it quoted under Risk basis; write the Needs a person subagent's decision, with the diff line it quoted, into the Needs a person line.",
                "Write the risk subagent's decision into Risk, and the diff lines it quoted into Risk basis; write the Needs a person subagent's decision, with the diff line it quoted, into Needs a person.",
            ),
            (
                'write confirmed only if the implement or fix reply on this issue says Translation-only: yes, every changed file',
                'write confirmed only if the implement or fix reply on this issue says "Translation-only": "yes: …", every changed file',
            ),
            (
                'Reply in exactly this format, and end the reply with its last line, without a Linear-Status line: the program reads the format to move the issue on. Post no other comment: Linear posts your reply as a comment on the issue.',
                'Reply in exactly this format, as one ```json block at the end of the reply, with nothing after the block and without a Linear-Status line: the program reads the block to move the issue on. Anything you want a person to read goes before the block. The keys and values stay in English. Post no other comment: Linear posts your reply as a comment on the issue.',
            ),
            (
                'comment on the issue.\n'
                '\n'
                'Verdict: <Approve | Changes requested | Needs human>\n'
                'Risk: <LOW | HIGH>\n'
                'Risk basis:\n'
                '- `<quoted diff line>` (<file>) — <what it means for the risk>, one per line\n'
                'Needs a person: <yes | no> — `<quoted diff line>` (<file>) — <why this change does or does not need a person>\n'
                'Previous findings:\n'
                '- F<n>: <Resolved | Open> — <what you checked and saw>; Resolved if it is fixed or turned out not to be a problem, one per line, or the single line "- None"\n'
                'New findings:\n'
                '- F<n> [<blocking | non-blocking>] <file>:<line> | <file> | - — <what is wrong> — Evidence: <what you ran or saw; for a blocking finding the quoted code line as file:line `code`, or the failing command and its output>, one per line, numbered on from F{{next_finding}}, or the single line "- None"\n'
                'Blocked by: <with Needs human, what stops the review; otherwise "None">\n'
                'Translation-only: <confirmed | not confirmed>',
                'comment on the issue.\n'
                '\n'
                '```json\n'
                '{\n'
                '  "Verdict": "<Approve | Changes requested | Needs human>",\n'
                '  "Risk": "<LOW | HIGH>",\n'
                '  "Risk basis": ["`<quoted diff line>` (<file>) — <what it means for the risk>", one per item],\n'
                '  "Needs a person": "<yes | no> — `<quoted diff line>` (<file>) — <why this change does or does not need a person>",\n'
                '  "Previous findings": [{"id": "F<n>", "state": "<Resolved | Open>", "note": "<what you checked and saw; Resolved if it is fixed or turned out not to be a problem>"}, one per item, or [] if there is none],\n'
                '  "New findings": [{"id": "F<n>", "severity": "<blocking | non-blocking>", "location": "<file>:<line> | <file> | -", "problem": "<what is wrong>", "Evidence": "<what you ran or saw; for a blocking finding the quoted code line as file:line `code`, or the failing command and its output>"}, one per item, numbered on from F{{next_finding}}, or [] if there is none],\n'
                '  "Blocked by": "<with Needs human, what stops the review; otherwise None>",\n'
                '  "Translation-only": "<confirmed | not confirmed>"\n'
                '}\n'
                '```',
            ),
        ],
        'fix': [
            (
                "Reply in exactly one of these formats, and end the reply with the format's last line, without a Linear-Status line: the program reads the format to move the issue on. Post no other comment on this issue: Linear posts your reply as a comment.",
                'Reply in exactly one of these formats, as one ```json block at the end of the reply, with nothing after the block and without a Linear-Status line: the program reads the block to move the issue on. Anything you want a person to read goes before the block. The keys and values stay in English. Post no other comment on this issue: Linear posts your reply as a comment.',
            ),
            (
                'In the Translation-only line, write yes only if every changed file of the pull request, after your fix,',
                'In Translation-only, write yes only if every changed file of the pull request, after your fix,',
            ),
            (
                'reply:\n'
                '\n'
                'Fixes:\n'
                '- F<n>: <Fixed | Not fixed> — <what you changed, or why not>, one per finding\n'
                '- Request: <Fixed | Not fixed> — <what you changed, or why not>, only if there is a request above\n'
                'CI: <green | red: <the failing checks>>\n'
                'Preview: <preview URL | None: <why this repository has no preview>>\n'
                "Translation-only: <yes: <the check's command> → <its output> | no>\n",
                'reply:\n'
                '\n'
                '```json\n'
                '{\n'
                '  "Fixes": [\n'
                '    {"id": "F<n>", "status": "<Fixed | Not fixed>", "note": "<what you changed, or why not>"}, one per finding,\n'
                '    {"id": "Request", "status": "<Fixed | Not fixed>", "note": "<what you changed, or why not>"}, only if there is a request above\n'
                '  ],\n'
                '  "CI": "<green | red: <the failing checks>>",\n'
                '  "Preview": "<preview URL | None: <why this repository has no preview>>",\n'
                '  "Translation-only": "<yes: <the check\'s command> → <its output> | no>"\n'
                '}\n'
                '```\n',
            ),
            (
                'reply:\n'
                '\n'
                'Needs human: <what stops you>',
                'reply:\n'
                '\n'
                '```json\n'
                '{"Needs human": "<what stops you>"}\n'
                '```',
            ),
        ],
    },
    'hu': {
        'implement': [
            (
                'Pontosan az alábbi formátumok egyikében válaszolj, és a válaszod a formátum utolsó sorával érjen véget, Linear-Status sor nélkül: a program ebből a formátumból viszi tovább az issue-t, ezért a kulcsszavak és az értékek angolul maradnak. Más kommentet ne írj ide: a válaszodat a Linear kommentként teszi ki az issue-ra.',
                'Pontosan az alábbi formátumok egyikében válaszolj, egyetlen ```json blokkban a válaszod végén; a blokk után már semmi ne álljon, Linear-Status sor sem: a program ebből a blokkból viszi tovább az issue-t, ezért a kulcsok és az értékek angolul maradnak. Amit embernek szánsz, a blokk elé írd. Más kommentet ne írj ide: a válaszodat a Linear kommentként teszi ki az issue-ra.',
            ),
            (
                'A Translation-only sorba yes csak akkor kerül, ha a pull request minden megváltozott fájljában csak',
                'A Translation-only értékébe yes csak akkor kerül, ha a pull request minden megváltozott fájljában csak',
            ),
            (
                'ezt válaszold:\n'
                '\n'
                'PR: <a pull request URL-je>\n'
                'Preview: <a preview URL-je | None: <miért nincs ennek a repónak preview-ja>>\n'
                'Translation-only: <yes: <az ellenőrzés parancsa> → <a kimenete> | no>\n',
                'ezt válaszold:\n'
                '\n'
                '```json\n'
                '{\n'
                '  "PR": "<a pull request URL-je>",\n'
                '  "Preview": "<a preview URL-je | None: <miért nincs ennek a repónak preview-ja>>",\n'
                '  "Translation-only": "<yes: <az ellenőrzés parancsa> → <a kimenete> | no>"\n'
                '}\n'
                '```\n',
            ),
            (
                'ezt válaszold:\n'
                '\n'
                'Needs human: <mi akadályoz, a pull request URL-jével, ha van>',
                'ezt válaszold:\n'
                '\n'
                '```json\n'
                '{"Needs human": "<mi akadályoz, a pull request URL-jével, ha van>"}\n'
                '```',
            ),
        ],
        'review': [
            (
                'A megvalósító vagy a javító válasz nem igaz Translation-only: yes sora blokkoló.',
                'A megvalósító vagy a javító válasz nem igaz "Translation-only": "yes: …" értéke blokkoló.',
            ),
            (
                'A kockázati subagent döntését írd a Risk sorba, az általa idézett diff-sorokat pedig a Risk basis alá; az Ember kell subagent döntését az általa idézett diff-sorral együtt a Needs a person sorba.',
                'A kockázati subagent döntését írd a Risk értékébe, az általa idézett diff-sorokat pedig a Risk basis listájába; az Ember kell subagent döntését az általa idézett diff-sorral együtt a Needs a person értékébe.',
            ),
            (
                'Translation-only: confirmed csak akkor, ha az issue megvalósító vagy javító válasza Translation-only: yes, a diff',
                'Translation-only: confirmed csak akkor, ha az issue megvalósító vagy javító válasza "Translation-only": "yes: …", a diff',
            ),
            (
                'Pontosan ebben a formátumban válaszolj, és a válaszod a formátum utolsó sorával érjen véget, Linear-Status sor nélkül: a program ebből a formátumból viszi tovább az issue-t, ezért a kulcsszavak és az értékek angolul maradnak. Más kommentet ne írj: a válaszodat a Linear kommentként teszi ki az issue-ra.',
                'Pontosan ebben a formátumban válaszolj, egyetlen ```json blokkban a válaszod végén; a blokk után már semmi ne álljon, Linear-Status sor sem: a program ebből a blokkból viszi tovább az issue-t, ezért a kulcsok és az értékek angolul maradnak. Amit embernek szánsz, a blokk elé írd. Más kommentet ne írj: a válaszodat a Linear kommentként teszi ki az issue-ra.',
            ),
            (
                'kommentként teszi ki az issue-ra.\n'
                '\n'
                'Verdict: <Approve | Changes requested | Needs human>\n'
                'Risk: <LOW | HIGH>\n'
                'Risk basis:\n'
                '- `<idézett diff-sor>` (<fájl>) — <mit jelent a kockázatra nézve>, soronként egy\n'
                'Needs a person: <yes | no> — `<idézett diff-sor>` (<fájl>) — <miért kell vagy nem kell ehhez a változáshoz ember>\n'
                'Previous findings:\n'
                '- F<n>: <Resolved | Open> — <mit ellenőriztél, és mit láttál>; Resolved, ha javítva van, vagy kiderült, hogy nem hiba, soronként egy, vagy egyetlen sor: „- None”\n'
                'New findings:\n'
                '- F<n> [<blocking | non-blocking>] <fájl>:<sor> | <fájl> | - — <mi a hiba> — Evidence: <mit futtattál vagy láttál; blokkoló hibánál az idézett kódsor fájl:sor `kód` alakban, vagy az elbukó parancs és a kimenete>, soronként egy, F{{next_finding}}-tól tovább számozva, vagy egyetlen sor: „- None”\n'
                'Blocked by: <Needs human esetén: mi akadályozza a reviewt; egyébként „None”>\n'
                'Translation-only: <confirmed | not confirmed>',
                'kommentként teszi ki az issue-ra.\n'
                '\n'
                '```json\n'
                '{\n'
                '  "Verdict": "<Approve | Changes requested | Needs human>",\n'
                '  "Risk": "<LOW | HIGH>",\n'
                '  "Risk basis": ["`<idézett diff-sor>` (<fájl>) — <mit jelent a kockázatra nézve>", elemenként egy],\n'
                '  "Needs a person": "<yes | no> — `<idézett diff-sor>` (<fájl>) — <miért kell vagy nem kell ehhez a változáshoz ember>",\n'
                '  "Previous findings": [{"id": "F<n>", "state": "<Resolved | Open>", "note": "<mit ellenőriztél, és mit láttál; Resolved, ha javítva van, vagy kiderült, hogy nem hiba>"}, elemenként egy, vagy üres lista: []],\n'
                '  "New findings": [{"id": "F<n>", "severity": "<blocking | non-blocking>", "location": "<fájl>:<sor> | <fájl> | -", "problem": "<mi a hiba>", "Evidence": "<mit futtattál vagy láttál; blokkoló hibánál az idézett kódsor fájl:sor `kód` alakban, vagy az elbukó parancs és a kimenete>"}, elemenként egy, F{{next_finding}}-tól tovább számozva, vagy üres lista: []],\n'
                '  "Blocked by": "<Needs human esetén: mi akadályozza a reviewt; egyébként None>",\n'
                '  "Translation-only": "<confirmed | not confirmed>"\n'
                '}\n'
                '```',
            ),
        ],
        'fix': [
            (
                'Pontosan az alábbi formátumok egyikében válaszolj, és a válaszod a formátum utolsó sorával érjen véget, Linear-Status sor nélkül: a program ebből a formátumból viszi tovább az issue-t, ezért a kulcsszavak és az értékek angolul maradnak. Más kommentet ne írj ide: a válaszodat a Linear kommentként teszi ki az issue-ra.',
                'Pontosan az alábbi formátumok egyikében válaszolj, egyetlen ```json blokkban a válaszod végén; a blokk után már semmi ne álljon, Linear-Status sor sem: a program ebből a blokkból viszi tovább az issue-t, ezért a kulcsok és az értékek angolul maradnak. Amit embernek szánsz, a blokk elé írd. Más kommentet ne írj ide: a válaszodat a Linear kommentként teszi ki az issue-ra.',
            ),
            (
                'A Translation-only sorba yes csak akkor kerül, ha a pull request minden megváltozott fájljában a javításod után is',
                'A Translation-only értékébe yes csak akkor kerül, ha a pull request minden megváltozott fájljában a javításod után is',
            ),
            (
                'ezt válaszold:\n'
                '\n'
                'Fixes:\n'
                '- F<n>: <Fixed | Not fixed> — <mit változtattál, vagy miért nem>, hibánként egy sor\n'
                '- Request: <Fixed | Not fixed> — <mit változtattál, vagy miért nem>, csak ha fent van kérés\n'
                'CI: <green | red: <a piros ellenőrzések>>\n'
                'Preview: <a preview URL-je | None: <miért nincs ennek a repónak preview-ja>>\n'
                'Translation-only: <yes: <az ellenőrzés parancsa> → <a kimenete> | no>\n',
                'ezt válaszold:\n'
                '\n'
                '```json\n'
                '{\n'
                '  "Fixes": [\n'
                '    {"id": "F<n>", "status": "<Fixed | Not fixed>", "note": "<mit változtattál, vagy miért nem>"}, hibánként egy elem,\n'
                '    {"id": "Request", "status": "<Fixed | Not fixed>", "note": "<mit változtattál, vagy miért nem>"}, csak ha fent van kérés\n'
                '  ],\n'
                '  "CI": "<green | red: <a piros ellenőrzések>>",\n'
                '  "Preview": "<a preview URL-je | None: <miért nincs ennek a repónak preview-ja>>",\n'
                '  "Translation-only": "<yes: <az ellenőrzés parancsa> → <a kimenete> | no>"\n'
                '}\n'
                '```\n',
            ),
            (
                'ezt válaszold:\n'
                '\n'
                'Needs human: <mi akadályoz>',
                'ezt válaszold:\n'
                '\n'
                '```json\n'
                '{"Needs human": "<mi akadályoz>"}\n'
                '```',
            ),
        ],
    },
}

# BER-980 M2 (user 2026-10-20): the package assembler knows only the send-back heading. The implement-request
# example is a continuation after pixi-needs-human, so its golden carries the "answered" heading instead.
HEADER_REPLACEMENTS = {
    "en": ("Sent back by ", "Answered by "),
    "hu": ("Visszaküldte: ", "Válaszolt: "),
}

# BER-980 D-96 (temporary): the data files hold placeholders where a repository on GUIDES_REPOS gets other words. Applied after
# ``PROMPT_REPLACEMENTS``: (the text the file said before D-96, what the file says now). A placeholder whose value is the old
# text for every other repository is checked against ``ASSEMBLY_TEXT`` by test_guide_placeholders_hold_the_old_text_for_other_repositories.
VERIFY_OLD = {
    "en": (
        "Where the repository has a preview, deploy the pull request's preview as your drill describes and verify there; "
        "where it has none, run the app and the tests in your sandbox."
    ),
    "hu": (
        "Ahol a repónak van preview-ja, a pull request preview-ját a szállítási rended szerint telepítsd, és ott ellenőrizz; "
        "ahol nincs, a sandboxodban futtasd az alkalmazást és a teszteket."
    ),
}
IMPLEMENT_STOP_OLD = {
    "en": "If the preview can't be deployed (for example every preview slot is taken), reply Needs human.",
    "hu": "Ha a preview nem telepíthető (például minden preview-hely foglalt), Needs human választ adj.",
}
FIX_STOP_OLD = {
    "en": "If the preview can't be deployed, reply Needs human.",
    "hu": "Ha a preview nem telepíthető, Needs human választ adj.",
}
PREVIEW_LINK_OLD = {
    "en": ", with the preview link added once the preview runs",
    "hu": ", és tedd bele a preview linkjét, amint a preview fut",
}
# The text of the Preview rule (the last placeholder of the implement and fix prompts) for every other repository.
PREVIEW_RULE_OLD = {
    "en": 'In Preview, write the preview URL, or "None: <why this repository has no preview>".',
    "hu": 'A Preview értékébe a preview URL-jét írd, vagy azt, hogy "None: <miért nincs ennek a repónak preview-ja>".',
}
GUIDE_PLACEHOLDERS = {
    "en": {
        "implement": [
            ("3. Implement exactly the Scope", "3. {{develop_guide}}Implement exactly the Scope"),
            (VERIFY_OLD["en"], "{{verify_on}}"),
            (IMPLEMENT_STOP_OLD["en"], "{{verify_stop}}"),
            ("written when you open it" + PREVIEW_LINK_OLD["en"] + ";", "written when you open it{{preview_link}};"),
        ],
        "review": [
            (
                "the Risk and Needs a person subagents do not.\n",
                "the Risk and Needs a person subagents do not.{{review_guide}}\n",
            ),
        ],
        "fix": [
            ("2. Fix it with the smallest change", "2. {{develop_guide}}Fix it with the smallest change"),
            ("{{verify_on}} " + FIX_STOP_OLD["en"], "{{verify_on}} {{verify_stop}}"),
        ],
    },
    "hu": {
        "implement": [
            ("3. Pontosan a Hatókört valósítsd meg", "3. {{develop_guide}}Pontosan a Hatókört valósítsd meg"),
            (VERIFY_OLD["hu"], "{{verify_on}}"),
            (IMPLEMENT_STOP_OLD["hu"], "{{verify_stop}}"),
            ("megnyitásakor írd meg" + PREVIEW_LINK_OLD["hu"] + ";", "megnyitásakor írd meg{{preview_link}};"),
        ],
        "review": [
            (
                "a Kockázat és az Ember kell subagent nem.\n",
                "a Kockázat és az Ember kell subagent nem.{{review_guide}}\n",
            ),
        ],
        "fix": [
            ("2. A lehető legkisebb változtatással", "2. {{develop_guide}}A lehető legkisebb változtatással"),
            ("{{verify_on}} " + FIX_STOP_OLD["hu"], "{{verify_on}} {{verify_stop}}"),
        ],
    },
}

# The prompt of the era when the reply formats were inside it, turned into today's: the format section (from the Translation-only
# paragraph of the review, or the paragraph that opens the formats of implement and fix, to the end) is replaced by the
# paragraph that names the step's reply format file, and then by the Preview rule (implement, fix) or the sentence that numbers
# the new findings (review). The texts are written out here on purpose, a second copy of the data files'.
REPLY_SECTION_START = {
    "en": {"implement": "Reply in exactly one of these formats", "fix": "Reply in exactly one of these formats", "review": "Translation-only: write confirmed"},
    "hu": {"implement": "Pontosan az alábbi formátumok egyikében", "fix": "Pontosan az alábbi formátumok egyikében", "review": "Translation-only: confirmed csak"},
}
REPLY_PARAGRAPH = {
    "en": {
        "one of": (
            "Reply in exactly one of the formats in {path}: read that file before you reply. Reply as one ```json block at the end "
            "of the reply, with nothing after the block and without a Linear-Status line: the program reads the block to move the issue on. "
            "Anything you want a person to read goes before the block. Post no other comment: Linear posts your reply as a comment on the issue."
        ),
        "the": (
            "Reply in exactly the format in {path}: read that file before you reply. Reply as one ```json block at the end "
            "of the reply, with nothing after the block and without a Linear-Status line: the program reads the block to move the issue on. "
            "Anything you want a person to read goes before the block. Post no other comment: Linear posts your reply as a comment on the issue."
        ),
    },
    "hu": {
        "one of": (
            "Pontosan a(z) {path} fájl egyik formátumában válaszolj: válasz előtt olvasd el. Válaszolj egyetlen ```json blokkban a "
            "válaszod végén; a blokk után már semmi ne álljon, Linear-Status sor sem: a program ebből a blokkból viszi tovább az issue-t. "
            "Amit embernek szánsz, a blokk elé írd. Más kommentet ne írj: a válaszodat a Linear kommentként teszi ki az issue-ra."
        ),
        "the": (
            "Pontosan a(z) {path} fájl formátumában válaszolj: válasz előtt olvasd el. Válaszolj egyetlen ```json blokkban a "
            "válaszod végén; a blokk után már semmi ne álljon, Linear-Status sor sem: a program ebből a blokkból viszi tovább az issue-t. "
            "Amit embernek szánsz, a blokk elé írd. Más kommentet ne írj: a válaszodat a Linear kommentként teszi ki az issue-ra."
        ),
    },
}
NEXT_FINDING_SENTENCE = {
    "en": "In New findings, the ids are numbered on from F{number}, one per finding.",
    "hu": "A New findings azonosítói F{number}-tól tovább számozva következnek, hibánként egy.",
}


def with_reply_format_file(stem: str, lang: str, text: str, *, path: str, preview_rule: str, number: str) -> str:
    """``text`` (the era with the formats inside the prompt) as today's prompt; ``path`` is the file's path as the prompt
    names it (``{{reply_format}}`` for a template), ``number`` the number the new findings go on from."""
    start = REPLY_SECTION_START[lang][stem]
    assert text.count(start) == 1 and text.endswith("```\n"), (stem, lang)
    paragraph = REPLY_PARAGRAPH[lang]["the" if stem == "review" else "one of"].format(path=path)
    tail = NEXT_FINDING_SENTENCE[lang].format(number=number) if stem == "review" else preview_rule
    return text[: text.index(start)] + paragraph + "\n\n" + tail + "\n"


# Checked once by hand against the spec repo ``golden/`` (no cross-repo read at test time). BER-985 U2: every hash was
# renewed from the spec draft assembler's output (the prompts, the Translation-only lines and the Q19 later-review rule),
# the same files go to the spec repo.
GOLDEN_SHA256 = {
    "code-review-1.en.md": "7e8ff34f800882df1739768904abca7c1483e1de42c2910f9e2b504fb4f27603",
    "code-review-1.hu.md": "0f67892e471631cf7984c0f18f292492845035945ed18cd3bd2e12d40411a601",
    "code-review-2.en.md": "c40f9897e5577450c132f23fb536de6f5bbd639b7942581e2c3951ddae55a081",
    "code-review-2.hu.md": "37718aeac29108b1bfb97854c0b73f91d0a93539bb09390a33a47d1ebc916b8d",
    "code-review-request-nopreview.en.md": "273ccbf83ccd9c559f364d14bdcc51b5606b21a323dd42b5ea40ced3d6f0976f",
    "code-review-request-nopreview.hu.md": "65a2945fffed0cfbf216daf2932ae59dd3dc1626ec9194a202cbaa63be4ca573",
    "fix-1.en.md": "b1de769233f8db70756ad2134aaee3aac0ece5f31defe8db56ee2c2bbf40ceaa",
    "fix-1.hu.md": "189637541843bc728d1f5a3feed7a26018db138e03b582e5622f2df68c94c61f",
    "fix-request.en.md": "02b61244830fc61fc47f9a5d335dee3d9c521b9aaa22ab5968fc24d269ea3d53",
    "fix-request.hu.md": "9aff18646fe61a77c1cc0e6cd724fc85201115b155cfc22176a8c4481eba3fa4",
    "implement-request.en.md": "4d6d366c3b44f36df350d4cae2f1518aa1bf1520f461a726609b7fb303e21ce7",
    "implement-request.hu.md": "80a5b0a7dbc8b34b92c1fa7f20aed6a4b6c8280708b56ad59d0a1e9faa8d37cc",
    "implement.en.md": "3aba71c7619db5d54858c97e3d385ec1b19e5c556512f8b37f0a6154c884c5b1",
    "implement.hu.md": "20ba3d44f58adc3b8d71968d3a616d6aa3d87c447f6af0b272cd87b5c00fa75b",
    # BER-980 E19 redesign: the spec repo goldens of commit 2954a8c (the stop line, the send-back paragraph, D-57)
    "code-review-continue.en.md": "7b581450d03d8679def49a714ee576b44ccfda1df424ac75ba8021620cec8e50",
    "code-review-continue.hu.md": "5bbb57db31a63414c629804d0fbfaa02114c1a1230066224c08446f9e23c29b0",
    "code-review-nopreview-why.en.md": "5678559b6a34540b39f7a79d18a0272287c349b9cad8b60c2545820a6ebc608f",
    "code-review-nopreview-why.hu.md": "afc0e1a95a1e534b3a8f8b51fbb70cedf8683781f7d9550106a8c7e9dc214a69",
    "code-review-retry-format.en.md": "a922527823485a562095da31836e1dca4196529177a84e3260ecbfa6a15db858",
    "code-review-retry-format.hu.md": "23ec6ab5bde994db4ee936394584dcbf0d81e774f05174a06b0bdc2acc3b38e7",
    "fix-continue.en.md": "5f77d6b7a065332838052ce6b50554cb80f3f6957e4041a153cafb4d302ff0a1",
    "fix-continue.hu.md": "997e818c95e418545d968cccb8c06d53bc270203963d34521e6960a2c688109f",
    "implement-continue.en.md": "165058396618e2ba19b3a65684ef9c3e87fc00ad579f9e7d1a77b7fc693a09b7",
    "implement-continue.hu.md": "749dcce140a143f89a69a2d67513015638d7455e6963209dccdf3852621574cb",
    # BER-985 (D-64, D-49): made by the spec draft assembler (spec commit aceb775 + the draft sentences), then the same
    # files go to the spec repo
    "code-review-retry-risk-none.en.md": "d5aeec4d79e66a0e530705f96136f5f4a5cd1b48ef657af983dade100a3b48a1",
    "code-review-retry-risk-none.hu.md": "974235e749f85dbec1715785eed3db1b6eaad7b5bb96ac96a00d1d634faa6300",
    "fix-gate-conflict.en.md": "486f18a16f8f433d1f3688b21885507060f30ef8f3bf8718a4b07e1c03d52d0e",
    "fix-gate-conflict.hu.md": "b19ff185edaf0c9e5b1e88abf80832dbf270087dd85531c535afe82ecd818dd0",
    "fix-gate-retry-format.en.md": "4c6c459b75f0470c5df9eb44b279ea804b687187ce465d1f9df61edb943531ae",
    "fix-gate-retry-format.hu.md": "31dc9b0a9b9d4bd1c6ca0ba2e2831eeed7ed9df83c601b21d03c5c3a8bba3b8a",
    # BER-980 D-96 (temporary): not from the spec repo, whose assembler does not know the guides yet; made by the overlay
    # and proven by test_exec_guides_goldens_are_the_not_listed_golden_with_the_guide_texts, which builds each one from a
    # golden above with literal replacements
    "code-review-guides-preview.en.md": "062b9bea3f6df04d96d61a9331f3f678c1dc9afdea59cafed2f1ddc0269e0325",
    "code-review-guides-preview.hu.md": "81f8dcaa1ce4900b074bc77382de166925f04c6958103d14b457fb153444aed2",
    "code-review-guides.en.md": "062b9bea3f6df04d96d61a9331f3f678c1dc9afdea59cafed2f1ddc0269e0325",
    "code-review-guides.hu.md": "81f8dcaa1ce4900b074bc77382de166925f04c6958103d14b457fb153444aed2",
    "fix-guides.en.md": "0ab7b6d045842ef8914191520c7fb0219e9dd2954f7d340b2e96697cb59b80a4",
    "fix-guides.hu.md": "9aad595a6de7cf424ec266be3646980b24039adf95f1baee3da6b5673a8e88ea",
    "fix-request-guides.en.md": "8a7d6bb32fbd4852565da8acf9946991e21af2093d1698d255b2c5f0148ec417",
    "fix-request-guides.hu.md": "da9d8638dc4369e1e26a529845db8524d40301e7978f309eef405809de15ccef",
    "implement-continue-guides.en.md": "e3a399a374c14a6d7213227ddcdb4ccc50d3c563f0ba48267fea1264c83fc307",
    "implement-continue-guides.hu.md": "928e87f2fd0447b6c365b338b2f78a0dc1ac90c0d3d2fef4a43419c3a71605ab",
    "implement-guides.en.md": "49b856a257eaaf50cc4ad6afd07ac42fe5ba00317cf2fc9c7153783be7b031c3",
    "implement-guides.hu.md": "4f0e45864fb1a3cefe4b6480e30265aac5bf00f72722d9fa1f0129bdca25e4b8",
    "implement-request-guides.en.md": "5877df3090e349dd62a36d4e2a0ea013ac3c88505c635b249fedff8a2201ec27",
    "implement-request-guides.hu.md": "a134314ea75558a82f9cc5aaa35b187460b30b1d9b5cb46e303971a8dc477bed",
}


@lru_cache(maxsize=1)
def etexts() -> ep.ExecTexts:
    return ep.load_exec_texts(make_cfg().data_dir)


@lru_cache(maxsize=1)
def eheads() -> dict[tuple[str, str], str]:
    return ep.exec_heads(etexts())


def load_example(name: str) -> dict:
    return json.loads((EXAMPLES / f"{name}.json").read_text(encoding="utf-8"))


def ctx_from_example(ex: dict) -> tuple[str, str, ep.ExecContext]:
    kind = EXAMPLE_KIND[ex["kind"]]

    def finding(d: dict) -> ep.Finding:
        return ep.Finding(d["id"], d["severity"], d["location"], d["text"], d["evidence"])

    stopped = ex.get("stopped")
    fix_first = ex.get("fix_first")
    params = dict(fix_first["params"]) if fix_first else {}
    if fix_first and fix_first["code"] == "format":
        params["problem"] = ep.ReplyProblem(params["problem"], params.pop("problem_params", {}))
    text = ep.fix_first_text(fix_first["code"], kind, ex["lang"], **params) if fix_first else ""
    also = fix_first.get("also") if fix_first else None
    if also:  # BER-985 D-64: a retry of a merge-gate send-back keeps the gate sentence and adds its own
        also_params = dict(also["params"])
        also_params["problem"] = ep.ReplyProblem(also_params["problem"], also_params.pop("problem_params", {}))
        text += ep.ASSEMBLY_TEXT[ex["lang"]]["fix_first_also"].format(
            text=ep.fix_first_text(also["code"], kind, ex["lang"], **also_params)
        )
    return kind, ex["lang"], ep.ExecContext(
        kind=kind,
        stopped=ep.StopLine(stopped["step"], stopped["text"], stopped["source"]) if stopped else None,
        fix_first=ep.FixFirst(fix_first["try"], fix_first["max"], fix_first["code"], text) if fix_first else None,
        preview_note=ex.get("preview_none_why"),
        requests=tuple(
            ep.Request(r["name"], r["date"], r["body"], sent_back=r.get("head", "sent_back") != "answered")
            for r in ex.get("requests", [])
        ),
        guides=ex.get("guides", False),
        pr_url=ex.get("pr_url"),
        round=ex.get("round"),
        preview=ex.get("preview"),
        head_sha=ex.get("head_sha"),
        github_owner=ex.get("github_owner"),
        previous_findings=tuple(
            ep.PrevFinding(finding(f), f["fix_status"], f["fix_note"]) for f in ex.get("previous_findings", [])
        ),
        next_finding=ex.get("next_finding"),
        findings=tuple(finding(f) for f in ex.get("findings", [])),
    )


def golden_name(example: str) -> str:
    return f"{example}.md"


def build(example: str) -> str:
    kind, lang, ctx = ctx_from_example(load_example(example))
    return ep.exec_prompt_body(etexts(), kind, lang, ctx)


def escape_markdown(body: str) -> str:
    """What a Markdown store may do: backslash-escape ASCII punctuation (stage 1's ``normalize`` undoes it)."""
    return re.sub(r"([<>\[\]()_*.\-+!#`|])", r"\\\1", body)


# --- files ---------------------------------------------------------------------


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_exec_data_holds_the_six_prompt_files() -> None:
    data = make_cfg().data_dir
    assert len(ep.exec_expected_paths()) == 6
    for rel in ep.exec_expected_paths():
        assert (data / rel).is_file(), rel
    assert sorted(p.name for p in (data / "execute").iterdir()) == [
        "code-review.en.md", "code-review.hu.md", "fix.en.md", "fix.hu.md", "implement.en.md", "implement.hu.md",
    ]
    assert sorted(p.name for p in (data / "prompts").iterdir()) == [
        "elaborate.en.md", "elaborate.hu.md", "review.en.md", "review.hu.md",
    ]  # stage 1 is untouched


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_load_exec_texts_records_sha256_and_translates_no_newlines() -> None:
    loaded = etexts()
    assert set(loaded.sha256) == set(ep.exec_expected_paths())
    assert all(re.fullmatch(r"[0-9a-f]{64}", d) for d in loaded.sha256.values())
    raw = (make_cfg().data_dir / "execute" / "fix.en.md").read_bytes()
    assert loaded.files["execute/fix.en.md"].encode("utf-8") == raw
    assert hashlib.sha256(raw).hexdigest() == loaded.sha256["execute/fix.en.md"]


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_load_exec_texts_fails_on_a_missing_or_undecodable_file(tmp_path) -> None:
    with pytest.raises(prompts.PromptFilesError):
        ep.load_exec_texts(tmp_path)
    copy = tmp_path / "data"
    shutil.copytree(make_cfg().data_dir, copy)
    (copy / "execute" / "code-review.hu.md").write_bytes(b"\xff\xfe\x00bad")
    with pytest.raises(prompts.PromptFilesError):
        ep.load_exec_texts(copy)


@pytest.mark.rule("D-1")
@pytest.mark.parametrize("lang", ["en", "hu"])
@pytest.mark.parametrize("stem", ["implement", "review", "fix"])
def test_exec_data_file_is_the_package_prompt_with_d1(stem: str, lang: str) -> None:
    """The diff test: package text with the exact replacements (D-1, and D-11 for the review), each exactly
    once, is the data file."""
    package = (PKG_PROMPTS / f"{stem}.{lang}.md").read_text(encoding="utf-8")
    data_name = {"review": "code-review"}.get(stem, stem)
    data = (make_cfg().data_dir / "execute" / f"{data_name}.{lang}.md").read_text(encoding="utf-8")
    expected = package
    for old, new in PROMPT_REPLACEMENTS[lang][stem]:
        assert expected.count(old) == 1, old
        expected = expected.replace(old, new)
    for old, new in JSON_REPLY_REPLACEMENTS[lang][stem]:  # the reply is one json block
        assert expected.count(old) == 1, old
        expected = expected.replace(old, new)
    for old, new in GUIDE_PLACEHOLDERS[lang][stem]:  # D-96: the placeholders of a repository on GUIDES_REPOS
        assert expected.count(old) == 1, old
        expected = expected.replace(old, new)
    # the reply formats are in the prompts repository: the prompt names the file ({{next_finding}} stays a placeholder)
    expected = with_reply_format_file(
        stem, lang, expected, path="{{reply_format}}", preview_rule="{{preview_rule}}", number="{{next_finding}}"
    )
    assert expected == data
    assert package != data  # every prompt now differs from the package (BER-985 U2 changed the fix prompts too)


@pytest.mark.rule("D-1")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_d1_set_is_complete(lang: str) -> None:
    # D-1, then K6 and V13, then the 17 of BER-985 U2 (implement 5, review 10, fix 2), then the 5 of D-85, D-86, D-89 (review)
    assert sum(len(v) for v in PROMPT_REPLACEMENTS[lang].values()) == 5 + 3 + 17 + 5


@pytest.mark.rule("D-1")
def test_exec_prompts_use_plan_and_terv_for_nothing_and_never_name_the_plan_app() -> None:
    for rel in ep.exec_expected_paths():
        text = etexts().files[rel]
        assert not re.search(r"\bplan\b|\bterv\b|\bterv[a-zé]*\b", text, re.IGNORECASE), rel
        assert "Plan app" not in text, rel


# --- golden bytes ---------------------------------------------------------------


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_exec_golden_set_is_every_example() -> None:
    """14 package examples, plus sixteen of BER-980 and BER-985 (D-38 stop line x3, D-30 send-back, D-57 Pixi's no-preview
    reason, D-64 and D-49 merge-gate send-backs x3), plus fourteen of D-96 (seven cases of a listed repository, en and hu)."""
    assert len(EXAMPLE_NAMES) == 44 and len(NEW_EXAMPLE_NAMES) == 30 and len(PACKAGE_EXAMPLE_NAMES) == 14
    assert set(NEW_EXAMPLE_NAMES) <= set(EXAMPLE_NAMES)
    assert sorted(p.name for p in GOLDEN.iterdir()) == sorted(golden_name(n) for n in EXAMPLE_NAMES)
    assert sorted(GOLDEN_SHA256) == sorted(p.name for p in GOLDEN.iterdir())


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
@pytest.mark.parametrize("example", EXAMPLE_NAMES)
def test_exec_golden(example: str) -> None:
    assert build(example).encode("utf-8") == (GOLDEN / golden_name(example)).read_bytes()


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_exec_goldens_equal_spec_repo_goldens() -> None:
    for name, digest in GOLDEN_SHA256.items():
        assert hashlib.sha256((GOLDEN / name).read_bytes()).hexdigest() == digest, name


@pytest.mark.rule("D-1")
def test_exec_golden_is_package_golden_with_d1() -> None:
    """The second, independent check: the package golden with the D-1 replacements is the new golden."""
    assert len(list(PKG_GOLDEN.iterdir())) == 14
    for example in PACKAGE_EXAMPLE_NAMES:  # the BER-980 and BER-985 examples have no package golden
        kind, lang, _ = ctx_from_example(load_example(example))
        owner = load_example(example).get("github_owner")
        pkg_name = example.replace("code-review", "review") + ".md"
        text = (PKG_GOLDEN / pkg_name).read_text(encoding="utf-8")
        stem = {"implement": "implement", "pr_review": "review", "fix": "fix"}[kind]
        for old, new in PROMPT_REPLACEMENTS[lang][stem]:
            assert text.count(old) == 1, (example, old)
            text = text.replace(old, new)
        if kind == "pr_review":  # task #124: the method file's path is built from the example's owner, as the assembler does
            text = text.replace("{{review_method}}", f"~/github/{owner}/mi-issue-forge-prompts/{lang}/code-review.md")
        if example.startswith("implement-request"):  # M2: the continuation heading
            old, new = HEADER_REPLACEMENTS[lang]
            assert text.count(old) == 1, (example, old)
            text = text.replace(old, new)
        for old, new in ASSEMBLY_REPLACEMENTS[lang]:  # Q19: only a round 2+ review holds the later-review rule
            assert text.count(old) in (0, 1), (example, old)
            text = text.replace(old, new)
        for old, new in JSON_REPLY_REPLACEMENTS[lang][stem]:  # the reply is one json block (the golden has the number filled in)
            number = str(load_example(example).get("next_finding"))
            old, new = old.replace("{{next_finding}}", number), new.replace("{{next_finding}}", number)
            assert text.count(old) == 1, (example, old)
            text = text.replace(old, new)
        file_stem = {"implement": "implement", "review": "code-review", "fix": "fix"}[stem]
        text = with_reply_format_file(
            stem, lang, text, path=f"~/github/{owner}/mi-issue-forge-prompts/{lang}/reply-{file_stem}.md",
            preview_rule=PREVIEW_RULE_OLD[lang], number=str(load_example(example).get("next_finding")),
        )
        for stem_other, pairs in PROMPT_REPLACEMENTS[lang].items():
            if stem_other != stem:
                assert all(old not in text for old, _ in pairs), (example, stem_other)
        assert text.encode("utf-8") == (GOLDEN / golden_name(example)).read_bytes(), example


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_examples_are_the_package_examples_but_for_the_review_name() -> None:
    for example in EXAMPLE_NAMES:
        ex = load_example(example)
        assert ex["kind"] in EXAMPLE_KIND
        assert ex["lang"] in ("en", "hu")


# --- assembly rules ---------------------------------------------------------------


def review_ctx(**overrides) -> ep.ExecContext:
    base = dict(
        kind="pr_review", pr_url="https://github.com/mimukodik/mi-bolt/pull/431", round=1, preview=None,
        head_sha="a" * 40, next_finding=1, github_owner="mimukodik",
    )
    base.update(overrides)
    return ep.ExecContext(**base)


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_no_request_drops_the_paragraph_and_its_blank_line() -> None:
    body = ep.exec_prompt_body(etexts(), "implement", "en", ep.ExecContext(kind="implement", github_owner="mimukodik"))
    assert "{{" not in body and "Sent back by" not in body
    assert "\n\n\n" not in body
    assert body.endswith("\n") and not body.endswith("\n\n")


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_request_blocks_are_quoted_with_empty_lines_and_joined_by_a_blank_line() -> None:
    reqs = (ep.Request("Ada", "2026-10-20", "one\n\ntwo"), ep.Request("Bo", "2026-10-21", "three"))
    out = ep.human_request("en", reqs)
    head = ep.ASSEMBLY_TEXT["en"]["request_head"]
    assert out == (
        head.format(name="Ada", date="2026-10-20") + "\n\n> one\n>\n> two\n\n"
        + head.format(name="Bo", date="2026-10-21") + "\n\n> three"
    )
    assert ep.human_request("hu", ()) == ""


@pytest.mark.rule("E19", "E21", "D-12")
@pytest.mark.parametrize("lang,sent,answered", [
    ("en", "Sent back by Ada on 2026-10-20, with the request below. Follow it; where it conflicts with the description, the request wins:",
     "Answered by Ada on 2026-10-20, with the request below. Follow it; where it conflicts with the description, the request wins:"),
    ("hu", "Visszaküldte: Ada, 2026-10-20. A kérése az alábbi; kövesd, és ahol ellentmond a leírásnak, a kérés az irányadó:",
     "Válaszolt: Ada, 2026-10-20. A kérése az alábbi; kövesd, és ahol ellentmond a leírásnak, a kérés az irányadó:"),
])
def test_the_request_heading_follows_the_situation(lang: str, sent: str, answered: str) -> None:
    """BER-980 M2: a send-back says "Sent back by", a continuation after pixi-needs-human "Answered by"; the
    default is the send-back, and the read-back recognises both."""
    assert ep.human_request(lang, (ep.Request("Ada", "2026-10-20", "x"),)).splitlines()[0] == sent
    assert ep.human_request(lang, (ep.Request("Ada", "2026-10-20", "x", sent_back=True),)).splitlines()[0] == sent
    assert ep.human_request(lang, (ep.Request("Ada", "2026-10-20", "x", sent_back=False),)).splitlines()[0] == answered
    for flag in (True, False):
        body = ep.exec_prompt_body(etexts(), "implement", lang, ep.ExecContext(
            kind="implement", github_owner="mimukodik", requests=(ep.Request("Ada", "2026-10-20", "x", sent_back=flag),)))
        assert ep.parse_exec_prompt("implement", body).has_request
        assert ep.parse_exec_prompt("implement", escape_markdown(body)).has_request
    plain = ep.exec_prompt_body(etexts(), "implement", lang, ep.ExecContext(kind="implement", github_owner="mimukodik"))
    assert not ep.parse_exec_prompt("implement", plain).has_request


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_round_one_gets_the_first_rule_and_later_rounds_the_later_one() -> None:
    first = ep.exec_fill(etexts(), "pr_review", "en", review_ctx(round=1))
    later = ep.exec_fill(etexts(), "pr_review", "en", review_ctx(round=2))
    assert ep.ASSEMBLY_TEXT["en"]["rule_first"] in first and ep.ASSEMBLY_TEXT["en"]["rule_later"] not in first
    assert ep.ASSEMBLY_TEXT["en"]["rule_later"] in later and ep.ASSEMBLY_TEXT["en"]["rule_first"] not in later


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_preview_sentence_or_the_none_sentence() -> None:
    with_preview = ep.exec_fill(etexts(), "fix", "hu", ep.ExecContext(kind="fix", github_owner="mimukodik", pr_url="u", round=1, preview="https://p"))
    without = ep.exec_fill(etexts(), "fix", "hu", ep.ExecContext(kind="fix", github_owner="mimukodik", pr_url="u", round=1))
    assert "A preview-n ellenőrizz: https://p;" in with_preview
    assert ep.ASSEMBLY_TEXT["hu"]["verify_none"] in without


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_missing_context_value_raises_value_error() -> None:
    with pytest.raises(ValueError):
        ep.exec_fill(etexts(), "pr_review", "en", review_ctx(head_sha=None))
    with pytest.raises(ValueError):
        ep.exec_fill(etexts(), "pr_review", "en", review_ctx(next_finding=None))
    with pytest.raises(ValueError):
        ep.exec_fill(etexts(), "fix", "en", ep.ExecContext(kind="fix", github_owner="mimukodik", round=1))
    with pytest.raises(ValueError):
        ep.exec_fill(etexts(), "fix", "en", ep.ExecContext(kind="fix", github_owner="mimukodik", pr_url="u"))


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_unknown_kind_or_language_raises() -> None:
    with pytest.raises(ValueError):
        ep.exec_fill(etexts(), "elaborate", "en", ep.ExecContext(kind="elaborate"))
    with pytest.raises(ValueError):
        ep.exec_fill(etexts(), "implement", "de", ep.ExecContext(kind="implement", github_owner="mimukodik"))


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_placeholder_guards() -> None:
    loaded = etexts()
    ctx = ep.ExecContext(kind="implement", github_owner="mimukodik")
    for broken, why in (
        (loaded.files["execute/implement.en.md"] + "\n{{human_request}}\n", "twice"),
        (loaded.files["execute/implement.en.md"].replace("{{human_request}}", "gone"), "missing"),
        (loaded.files["execute/implement.en.md"] + "\n{{surprise}}\n", "unknown"),
        (loaded.files["execute/implement.en.md"].replace("{{human_request}}\n\n", "{{human_request}} "), "no blank line"),
    ):
        files = dict(loaded.files)
        files["execute/implement.en.md"] = broken
        with pytest.raises(ValueError):
            ep.exec_fill(dataclasses.replace(loaded, files=files), "implement", "en", ctx)


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_a_value_is_never_read_as_a_template() -> None:
    """The reference script would stop on a request that contains ``{{``, or substitute inside it."""
    request = ep.Request("Ada", "2026-10-20", "use {{round}} and {{verify_on}} literally")
    body = ep.exec_fill(etexts(), "fix", "en", ep.ExecContext(kind="fix", github_owner="mimukodik", pr_url="u", round=7, requests=(request,)))
    assert "> use {{round}} and {{verify_on}} literally" in body
    assert "this is fix 7" in body


# --- recognition ----------------------------------------------------------------


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_exec_heads_are_the_constant_prefixes_and_distinct() -> None:
    heads = eheads()
    assert heads[("pr_review", "en")] == "Review pull request"
    assert heads[("fix", "en")] == "Fix pull request"
    assert heads[("pr_review", "hu")] == "Nézd át ennek az issue-nak a pull requestjét:"
    assert heads[("fix", "hu")] == "Javítsd ennek az issue-nak a pull requestjét:"
    assert heads[("implement", "en")].startswith("Implement this issue: deliver the change its description describes")
    assert heads[("implement", "hu")].startswith("Valósítsd meg ezt az issue-t: a leírásában szereplő változást")
    assert len(heads[("implement", "en")]) == ep.HEAD_CHARS == len(heads[("implement", "hu")])
    assert len(set(heads.values())) == 6
    for a in heads:
        for b in heads:
            if a != b:
                assert not heads[a].startswith(heads[b]), (a, b)


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_exec_heads_distinct_per_kind_and_language() -> None:
    kinds = {(kind, lang): ep.exec_prompt_kind(build(f"{name}"), eheads())
             for name in EXAMPLE_NAMES
             for kind, lang in [(EXAMPLE_KIND[load_example(name)["kind"]], load_example(name)["lang"])]}
    assert sorted(kinds) == sorted((k, lang) for k in ep.EXEC_KINDS for lang in ("en", "hu"))
    assert all(k == key[0] for key, k in kinds.items())


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_lang_markers_and_section_labels_and_patterns_match_the_files() -> None:
    for (kind, lang), head in eheads().items():
        assert head.startswith(ep.LANG_MARKERS[kind][lang]), (kind, lang)
    for (kind, lang), label in ep.SECTION_LABELS.items():
        lines = etexts().files[f"execute/{ep.FILE_STEM[kind]}.{lang}.md"].split("\n")
        placeholder = "{{previous_findings}}" if kind == "pr_review" else "{{findings}}"
        assert lines[lines.index(placeholder) - 1] == label, (kind, lang)
    fragments = {
        "execute/code-review.en.md": ["commit {{head_sha}})", "this is review {{round}}", "numbered on from F{{next_finding}},"],
        "execute/code-review.hu.md": ["(commit: {{head_sha}})", "A review sorszáma: {{round}}.", "F{{next_finding}}-tól tovább számozva"],
        "execute/fix.en.md": ["this is fix {{round}}"],
        "execute/fix.hu.md": ["A javítás sorszáma: {{round}}."],
    }
    for rel, parts in fragments.items():
        for part in parts:
            assert part in etexts().files[rel], (rel, part)
    assert ep.REQUEST_PREFIXES == {"en": ("Sent back by ", "Answered by "), "hu": ("Visszaküldte: ", "Válaszolt: ")}


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_no_prompt_file_has_a_paragraph_that_starts_like_a_request() -> None:
    for rel, text in etexts().files.items():
        lang = "en" if ".en." in rel else "hu"
        assert not any(p.lstrip().startswith(ep.REQUEST_PREFIXES[lang]) for p in re.split(r"\n\s*\n", text)), rel


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
@pytest.mark.parametrize("example", EXAMPLE_NAMES)
def test_every_golden_is_recognised_as_its_own_kind(example: str) -> None:
    kind, _, _ = ctx_from_example(load_example(example))
    body = (GOLDEN / golden_name(example)).read_text(encoding="utf-8")
    assert ep.exec_prompt_kind(body, eheads()) == kind


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
@pytest.mark.parametrize("example", EXAMPLE_NAMES)
def test_an_already_posted_prompt_with_the_old_first_line_is_still_recognised(example: str) -> None:
    kind, _, _ = ctx_from_example(load_example(example))
    body = (GOLDEN / golden_name(example)).read_text(encoding="utf-8")
    old = "@pixi -rsn=high" + body[len("@pixi") :]
    assert old != body
    assert ep.exec_prompt_kind(old, eheads()) == kind


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_no_stage1_golden_is_an_exec_prompt() -> None:
    goldens = sorted((FIXTURES / "golden").iterdir())
    assert len(goldens) == 16  # the ten spec files and the six of D-96
    for path in goldens:
        assert ep.exec_prompt_kind(path.read_text(encoding="utf-8"), eheads()) is None, path.name


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_no_exec_golden_is_a_stage1_prompt() -> None:
    goldens = sorted(GOLDEN.iterdir())
    assert len(goldens) == 44
    for path in goldens:
        assert prompts.prompt_kind(path.read_text(encoding="utf-8"), stage1_heads()) is None, path.name
    # and the data files themselves
    for rel, text in etexts().files.items():
        assert prompts.prompt_kind(text, stage1_heads()) is None, rel


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_manual_mention_and_other_author_not_recognised() -> None:
    body = (GOLDEN / "code-review-1.en.md").read_text(encoding="utf-8")
    rest = body.partition("\n")[2]
    assert ep.exec_prompt_kind(body, eheads()) == "pr_review"
    assert ep.exec_prompt_kind("hello\n" + rest, eheads()) is None
    assert ep.exec_prompt_kind(rest, eheads()) is None
    assert ep.exec_prompt_kind("Please review pull request https://github.com/mimukodik/mi-bolt/pull/1", eheads()) is None
    assert ep.exec_prompt_kind("", eheads()) is None
    assert ep.exec_prompt_kind("@pixi\n\nSome other request about " + rest[:40], eheads()) is None


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
@pytest.mark.parametrize("example", EXAMPLE_NAMES)
def test_escaped_body_still_recognised(example: str) -> None:
    kind, _, _ = ctx_from_example(load_example(example))
    body = (GOLDEN / golden_name(example)).read_text(encoding="utf-8")
    assert ep.exec_prompt_kind(body.replace("<", "\\<"), eheads()) == kind
    assert ep.exec_prompt_kind(escape_markdown(body), eheads()) == kind


@pytest.mark.rule("E15_UNREADABLE")
@pytest.mark.parametrize("lang", ["en", "hu"])
@pytest.mark.parametrize("kind", ["pr_review", "fix"])
def test_review_and_fix_need_a_url_after_the_head(kind: str, lang: str) -> None:
    head = eheads()[(kind, lang)]
    url = "https://github.com/mimukodik/mi-bolt/pull/431"
    for linked in (url, f"<{url}>", f"[{url}]({url})"):
        assert ep.exec_prompt_kind(f"@pixi\n\n{head} {linked}. More.", eheads()) == kind
    for bad in (head, f"{head}.", f"{head} the pull request", f"{head}{url}", f"{head} {url[:7]}", f"{head} http://x"):
        assert ep.exec_prompt_kind(f"@pixi\n\n{bad}", eheads()) is None


# --- meta read-back ----------------------------------------------------------------


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
@pytest.mark.parametrize("example", EXAMPLE_NAMES)
@pytest.mark.parametrize("escaped", [False, True])
def test_meta_round_trip_for_every_golden(example: str, escaped: bool) -> None:
    ex = load_example(example)
    kind, lang, _ = ctx_from_example(ex)
    body = (GOLDEN / golden_name(example)).read_text(encoding="utf-8")
    meta = ep.parse_exec_prompt(kind, escape_markdown(body) if escaped else body)
    assert meta.lang == lang
    assert meta.has_request == bool(ex.get("requests"))
    assert meta.pr_url == ex.get("pr_url")
    assert meta.head_sha == ex.get("head_sha")
    assert meta.round == ex.get("round")
    assert meta.next_finding == ex.get("next_finding")
    assert meta.previous_ids == frozenset(f["id"] for f in ex.get("previous_findings", []))
    assert meta.finding_ids == frozenset(f["id"] for f in ex.get("findings", []))


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_the_read_back_follows_the_github_owner_of_the_config() -> None:
    # The prompt read-back does not hard-code the owner: parse_pr_url (GITHUB_OWNER) decides what is valid.
    from mi_issue_forge.exec_logic import parse_pr_url

    other = dataclasses.replace(make_cfg(), github_owner="other-org")
    url = "https://github.com/other-org/mi-bolt/pull/431"
    body = (GOLDEN / "code-review-1.en.md").read_text(encoding="utf-8").replace(
        "https://github.com/mimukodik/mi-bolt/pull/431", url
    )
    assert url in body
    meta = ep.parse_exec_prompt("pr_review", body)
    assert meta.pr_url == url and parse_pr_url(meta.pr_url, other) == ("mi-bolt", 431)
    assert parse_pr_url(meta.pr_url, make_cfg()) is None  # the default owner refuses a foreign URL


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_meta_non_empty_sets_are_covered_by_the_goldens() -> None:
    metas = [ep.parse_exec_prompt(*(ctx_from_example(load_example(n))[0], (GOLDEN / f"{n}.md").read_text(encoding="utf-8")))
             for n in EXAMPLE_NAMES]
    assert any(m.previous_ids for m in metas) and any(m.finding_ids for m in metas)
    assert any(m.has_request for m in metas) and any(not m.has_request for m in metas)


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_meta_reads_the_posted_body_not_the_current_files() -> None:
    """A reworded label falls back to every finding line of the body; a different body is read as posted."""
    ids = frozenset(f["id"] for f in load_example("fix-1.en")["findings"])
    body = (GOLDEN / "fix-1.en.md").read_text(encoding="utf-8")
    assert ep.parse_exec_prompt("fix", body).finding_ids == ids
    assert ep.parse_exec_prompt("fix", body.replace("Findings to resolve:", "Reworded label:")).finding_ids == ids
    more = body.replace("\n\n1. Reproduce", "\n- F9 [blocking] a.py:1 — x — Evidence: y\n\n1. Reproduce")
    assert more != body and ep.parse_exec_prompt("fix", more).finding_ids == ids | {9}


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_request_lines_and_format_lines_are_not_findings() -> None:
    request = ep.Request("Ada", "2026-10-20", "- F5 [blocking] a.py:1 — a quoted line — Evidence: none\nand more")
    ctx = review_ctx(round=2, previous_findings=(), requests=(request,))
    body = ep.exec_prompt_body(etexts(), "pr_review", "en", ctx)
    meta = ep.parse_exec_prompt("pr_review", body)
    assert meta.previous_ids == frozenset() and meta.has_request
    assert meta.next_finding == 1


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_meta_refuses_a_body_of_another_kind() -> None:
    body = (GOLDEN / "fix-1.en.md").read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        ep.parse_exec_prompt("pr_review", body)
    with pytest.raises(ValueError):
        ep.parse_exec_prompt("elaborate", body)


@pytest.mark.rule("E19", "E21", "D-12")
def test_is_sent_back_reads_the_fixed_first_line_for_any_round_count() -> None:
    assert ep.SENT_BACK_LINE.format(extra=2) == "mi-issue-forge: sent back (+2 rounds, once per issue)"
    for extra in (1, 2, 5, 12):
        for lang in ("en", "hu"):
            assert ep.is_sent_back(ep.exec_program_text("SENT_BACK", lang, extra=extra, kind="fix"))
    assert ep.is_sent_back("mi-issue-forge: sent back (\\+2 rounds, once per issue)\nrest")
    assert not ep.is_sent_back("mi-issue-forge: sent back (+x rounds, once per issue)")
    assert not ep.is_sent_back("Note: mi-issue-forge: sent back (+2 rounds, once per issue)")
    assert not ep.is_sent_back("first\nmi-issue-forge: sent back (+2 rounds, once per issue)")
    assert not ep.is_sent_back("")


# --- reply parsers ---------------------------------------------------------------


def reply_body(name: str) -> str:
    doc = json.loads((FIXTURES / f"s2_synthetic_reply_{name}.json").read_text(encoding="utf-8"))
    assert "_synthetic" in doc
    nodes = doc["data"]["agentSession"]["activities"]["nodes"]
    return next(n["content"]["body"] for n in nodes if n["content"]["__typename"] == "AgentActivityResponseContent")


PR = "PR: https://github.com/mimukodik/mi-bolt/pull/431"
PV = "Preview: https://bolt-pr-431.mimukodik.hu"


@pytest.mark.rule("E3")
def test_implement_reply_ok_pr_preview_url_and_none() -> None:
    r = ep.parse_implement_reply(reply_body("implement_pr"))
    assert r == ep.ImplementReply("ok", "https://github.com/mimukodik/mi-bolt/pull/431", "https://bolt-pr-431.mimukodik.hu")
    r = ep.parse_implement_reply("PR: https://github.com/mimukodik/mi-bolt/pull/431\nPreview: None: the repository has no preview")
    assert r.status == "ok" and r.preview is None and r.preview_note == "the repository has no preview"
    # text before and after the block, blank lines between the two lines
    r = ep.parse_implement_reply(f"Summary text.\n\n{PR}\n\n{PV}\n\nThanks.")
    assert r.status == "ok"
    # the URL form is the PR check's business, not the parser's
    assert ep.parse_implement_reply("PR: not-a-url\nPreview: None: x").pr_url == "not-a-url"


@pytest.mark.rule("E5")
def test_implement_reply_needs_human() -> None:
    r = ep.parse_implement_reply(reply_body("implement_needs_human"))
    assert r.status == "ok" and r.needs_human.startswith("the description names two repositories")
    assert r.pr_url is None


@pytest.mark.rule("E15_UNREADABLE")
@pytest.mark.parametrize(
    "body",
    [
        f"{PR}",  # no Preview
        f"{PV}",  # no PR
        f"{PR}\nOne line in between.\n{PV}",  # Preview not on the next line
        f"{PV}\n{PR}",  # wrong order
        f"{PR}\nPreview: soon",  # neither a URL nor None: <why>
        f"{PR}\nPreview: None:",  # no reason
        f"{PR} extra\n{PV}",  # PR value is not one token
        f"{PR}\n{PV}\nNeeds human: both",  # both formats
        "Needs human:",  # no reason
        "Needs human: a\nNeeds human: b",
        "",
        "   \n  ",
        "OK",
    ],
)
def test_implement_reply_unreadable(body: str) -> None:
    assert ep.parse_implement_reply(body).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_two_blocks_are_unreadable_implement() -> None:
    other = "PR: https://github.com/mimukodik/mi-bolt/pull/432\nPreview: None: x"
    assert ep.parse_implement_reply(f"{PR}\n{PV}\n\n{other}").status == "unreadable"
    assert ep.parse_implement_reply(f"{PR}\n{PV}\n{PV}").status == "unreadable"
    assert ep.parse_implement_reply("Needs human: a\n\n" + f"{PR}\n{PV}").status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_two_blocks_are_unreadable_review() -> None:
    body = reply_body("review_changes")
    assert ep.parse_review_reply(body, True, frozenset(), 1).status == "ok"
    assert ep.parse_review_reply(body + "\n\n" + body, True, frozenset(), 1).status == "unreadable"
    assert ep.parse_review_reply(body + "\nBlocked by: None", True, frozenset(), 1).status == "unreadable"
    assert ep.parse_review_reply(body.replace("Verdict:", "Verdict: Approve\nVerdict:", 1), True, frozenset(), 1).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_two_blocks_are_unreadable_fix() -> None:
    body = reply_body("fix")
    assert ep.parse_fix_reply(body, True, frozenset({1}), False).status == "ok"
    assert ep.parse_fix_reply(body + "\n\n" + body, True, frozenset({1}), False).status == "unreadable"
    assert ep.parse_fix_reply(body + "\nCI: red: x", True, frozenset({1}), False).status == "unreadable"
    assert ep.parse_fix_reply(body + "\nNeeds human: x", True, frozenset({1}), False).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_keyword_in_fence_ignored_implement() -> None:
    fenced = f"```\n{PR}\n{PV}\n```\n{PR}\n{PV}"
    assert ep.parse_implement_reply(fenced).status == "ok"
    assert ep.parse_implement_reply(fenced, ignore_fences=False).status == "unreadable"
    assert ep.parse_implement_reply(f"```\n{PR}\n{PV}\n```").status == "unreadable"
    assert ep.parse_implement_reply(f"```text\nNeeds human: no\n```\n{PR}\n{PV}").status == "ok"


@pytest.mark.rule("E15_UNREADABLE")
def test_keyword_in_fence_ignored_review() -> None:
    body = reply_body("review_changes")
    with_example = "Here is what I would write:\n```\nVerdict: Approve\nRisk: HIGH\n```\n" + body
    assert ep.parse_review_reply(with_example, True, frozenset(), 1).status == "ok"
    assert ep.parse_review_reply(with_example, False, frozenset(), 1).status == "unreadable"
    assert ep.parse_review_reply(f"```\n{body}\n```", True, frozenset(), 1).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_keyword_in_fence_ignored_fix() -> None:
    body = reply_body("fix")
    with_example = "```\nFixes:\nCI: red: x\n```\n" + body
    assert ep.parse_fix_reply(with_example, True, frozenset({1}), False).status == "ok"
    assert ep.parse_fix_reply(with_example, False, frozenset({1}), False).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_markdown_bold_is_unreadable() -> None:
    assert ep.parse_implement_reply(f"**PR:** https://x/pull/1\n{PV}").status == "unreadable"
    assert ep.parse_implement_reply(f"{PR}\n**Preview:** https://x").status == "unreadable"
    assert ep.parse_review_reply(reply_body("review_changes").replace("Verdict:", "**Verdict:**"), True, frozenset(), 1).status == "unreadable"
    assert ep.parse_fix_reply(reply_body("fix").replace("CI:", "**CI:**"), True, frozenset({1}), False).status == "unreadable"


@pytest.mark.rule("E15_TRUNCATED")
def test_truncated_suffix() -> None:
    assert ep.parse_implement_reply(reply_body("truncated")).status == "truncated"
    ok = reply_body("implement_pr")
    assert ep.parse_implement_reply(ok + "\n[truncated]").status == "truncated"
    assert ep.parse_review_reply(reply_body("review_changes") + "\n[truncated]", True, frozenset(), 1).status == "truncated"
    assert ep.parse_fix_reply(reply_body("fix") + "\n[truncated]", True, frozenset({1}), False).status == "truncated"
    assert ep.parse_implement_reply(ok + "\n[truncated]\n").status == "truncated"
    assert ep.parse_implement_reply("[truncated] is a word I use").status == "unreadable"


@pytest.mark.rule("E15_WRONG_STEP")
def test_wrong_step_each_direction() -> None:
    impl, review, fix = reply_body("implement_pr"), reply_body("review_changes"), reply_body("fix")
    review_args = (True, frozenset(), 1)
    assert ep.parse_implement_reply(review).status == "wrong_step"
    assert ep.parse_implement_reply(fix).status == "wrong_step"
    assert ep.parse_review_reply(impl, *review_args).status == "wrong_step"
    assert ep.parse_review_reply(fix, *review_args).status == "wrong_step"
    assert ep.parse_review_reply("Needs human: cannot", *review_args).status == "unreadable"
    assert ep.parse_fix_reply(impl, True, frozenset({1}), False).status == "wrong_step"
    assert ep.parse_fix_reply(review, True, frozenset({1}), False).status == "wrong_step"
    assert ep.parse_implement_reply("Verdict: Approve").status == "wrong_step"
    # a shared keyword alone never decides, and a good reply of the own step is not touched by a stray line
    assert ep.parse_implement_reply("Needs human: x\nCI: red").status == "ok"
    assert ep.parse_fix_reply("Needs human: x\nPR: none").status == "ok"
    assert ep.parse_implement_reply("Preview: https://x").status == "unreadable"


PERSON = "Needs a person: no — `+ a` (f.py) — a small edit\n"  # BER-985 D-85
REVIEW_HEAD = "Verdict: {v}\nRisk: LOW\nRisk basis:\n- `+ a` (f.py) — small\n" + PERSON
NEW1 = "- F1 [blocking] f.py:3 — wrong — Evidence: ran it"


def review(v: str = "Changes requested", previous: str = "- None", new: str = NEW1, blocked: str = "Blocked by: None") -> str:
    return REVIEW_HEAD.format(v=v) + f"Previous findings:\n{previous}\nNew findings:\n{new}\n{blocked}"


def parse_review(body: str, prev: frozenset[int] = frozenset(), nxt: int = 1) -> ep.ReviewReply:
    return ep.parse_review_reply(body, True, prev, nxt)


@pytest.mark.rule("E15_UNREADABLE")
def test_review_grammar_order() -> None:
    r = parse_review(reply_body("review_changes"))
    assert r.status == "ok" and r.verdict == "Changes requested" and r.risk == "LOW"
    assert r.risk_basis == ("- `+ width: 100%;` (frontend/src/cart/CartButton.tsx) — a style change in one component",)
    assert [f.id for f in r.new_findings] == [1, 2] and r.blocked_by == "None"
    approve = parse_review(reply_body("review_approve"), frozenset({1}), 3)
    assert approve.status == "ok" and approve.verdict == "Approve" and approve.previous[0] == ep.PreviousResult(
        1, "Resolved", "rechecked at 360 px on the preview; the label wraps"
    )
    good = review()
    assert parse_review(good).status == "ok"
    lines = good.split("\n")
    # swap Risk and Risk basis, drop a line, put the sections in another order
    swapped = "\n".join([lines[0], lines[2], lines[1], *lines[3:]])
    assert parse_review(swapped).status == "unreadable"
    for drop in range(len(lines)):
        assert parse_review("\n".join(lines[:drop] + lines[drop + 1 :])).status == "unreadable", lines[drop]
    reorder = good.replace("Previous findings:\n- None\nNew findings:\n" + NEW1, "New findings:\n" + NEW1 + "\nPrevious findings:\n- None")
    assert parse_review(reorder).status == "unreadable"
    assert parse_review("Some summary.\n\nMore text.\n\n" + good + "\n\nThat is all.").status == "ok"


@pytest.mark.rule("E15_UNREADABLE")
@pytest.mark.parametrize(
    "mutate",
    [
        lambda s: s.replace("Verdict: Changes requested", "Verdict: Maybe"),
        lambda s: s.replace("Risk: LOW", "Risk: MEDIUM"),
        lambda s: s.replace("Risk basis:\n- `+ a` (f.py) — small\n", "Risk basis:\n"),
        lambda s: s.replace("- `+ a` (f.py) — small", "`+ a` (f.py) — small"),
        lambda s: s.replace("Blocked by: None", "Blocked by:"),
        lambda s: s.replace(" — Evidence: ran it", " - Evidence: ran it"),
        lambda s: s.replace(" — wrong — ", " - wrong - "),
        lambda s: s.replace("[blocking]", "[major]"),
        lambda s: s.replace("- F1 [blocking] f.py:3", "- F1 [blocking]"),
        lambda s: s.replace("Previous findings:\n- None", "Previous findings:\nNone"),
    ],
)
def test_review_format_violations_are_unreadable(mutate) -> None:
    assert parse_review(mutate(review())).status == "unreadable"


# BER-985 D-85: the second classifier's line, read strictly: yes or no, then `quote` (file) — reason, all required.
GOOD_PERSON = "Needs a person: no — `+ a` (f.py) — a small edit"


@pytest.mark.rule("D-85", "E15_UNREADABLE")
@pytest.mark.parametrize(
    "line",
    [
        "Needs a person: no",  # no reason
        "Needs a person: no —",
        "Needs a person: maybe — `+ a` (f.py) — a small edit",  # not yes or no
        "Needs a person: no — + a (f.py) — a small edit",  # the quote has no backticks
        "Needs a person: no — `+ a` — a small edit",  # no (file)
        "Needs a person: no - `+ a` (f.py) - a small edit",  # hyphens instead of the dashes
        "needs a person: no — `+ a` (f.py) — a small edit",  # the keyword is case-sensitive
        "Needs a person: No — `+ a` (f.py) — a small edit",  # so are the values
        "Needs a person: no — `` (f.py) — a small edit",  # an empty quote
        "Needs a person: no — `+ a` (f.py) — ",  # an empty reason after the last dash
        "Needs a person: no — `+ a` (f.py) —   x",  # a reason that starts with blank space only
    ],
)
def test_needs_a_person_line_is_read_strictly(line: str) -> None:
    assert parse_review(review()).status == "ok"
    assert parse_review(review().replace(GOOD_PERSON, line)).status == "unreadable", line


@pytest.mark.rule("D-85")
def test_review_reads_needs_a_person() -> None:
    no = parse_review(review())
    assert no.status == "ok" and no.needs_person == "no" and no.needs_person_basis == "`+ a` (f.py) — a small edit"
    yes_line = "Needs a person: yes — `- \"maxSeats\": 5,` (config/plans.json) — changes what every customer may buy"
    yes = parse_review(review().replace(GOOD_PERSON, yes_line))
    assert yes.status == "ok" and yes.needs_person == "yes"
    assert yes.needs_person_basis == "`- \"maxSeats\": 5,` (config/plans.json) — changes what every customer may buy"
    assert yes.risk == "LOW"  # the second classifier does not see, and does not change, the Risk line
    # an unreadable reply carries no value
    bad = parse_review(review().replace(GOOD_PERSON, ""))
    assert bad.status == "unreadable" and bad.needs_person is None and bad.needs_person_basis is None


@pytest.mark.rule("D-85", "E15_WRONG_STEP")
def test_needs_a_person_in_an_implement_reply_is_wrong_step() -> None:
    assert ep.parse_implement_reply(GOOD_PERSON).status == "wrong_step"
    assert ep.parse_fix_reply(GOOD_PERSON, True, frozenset({1}), False).status == "wrong_step"


@pytest.mark.rule("D-85", "E15_UNREADABLE")
def test_format_retry_names_the_missing_needs_a_person_line() -> None:
    params = {"problem": "missing", "problem_params": {"keyword": "Needs a person"}}
    assert ep.fix_first_text("format", "pr_review", "en", **params) == (
        "your previous reply could not be read: Needs a person is missing. "
        "Reply again in exactly the format above."
    )
    assert ep.fix_first_text("format", "pr_review", "hu", **params) == (
        "az előző válaszod nem olvasható: hiányzik: Needs a person. Válaszolj újra, pontosan a fenti formában."
    )


@pytest.mark.rule("E15_UNREADABLE")
def test_review_rule_1_previous_ids_exact() -> None:
    prev = "- F1: Resolved — saw it\n- F2: Open — still there"
    body = review(previous=prev, new="- None")
    assert parse_review(body, frozenset({1, 2})).status == "ok"
    assert parse_review(body, frozenset({1})).status == "unreadable"  # an id the program did not pass
    assert parse_review(body, frozenset({1, 2, 3})).status == "unreadable"  # a passed finding is missing
    assert parse_review(review(previous="- None", new="- None", v="Approve"), frozenset({1})).status == "unreadable"
    assert parse_review(review(previous=prev + "\n- F2: Open — twice", new="- None"), frozenset({1, 2})).status == "unreadable"
    assert parse_review(review(previous="- F1: Resolved — a", new=NEW1.replace("F1", "F2")), frozenset(), 2).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_review_rule_2_numbering_from_next_finding() -> None:
    two = "- F4 [blocking] a.py — x — Evidence: y\n- F5 [non-blocking] - — z — Evidence: w"
    assert parse_review(review(new=two), frozenset(), 4).status == "ok"
    assert parse_review(review(new=two), frozenset(), 3).status == "unreadable"
    gap = "- F4 [blocking] a.py — x — Evidence: y\n- F6 [non-blocking] - — z — Evidence: w"
    assert parse_review(review(new=gap), frozenset(), 4).status == "unreadable"
    swapped = "- F5 [blocking] a.py — x — Evidence: y\n- F4 [non-blocking] - — z — Evidence: w"
    assert parse_review(review(new=swapped), frozenset(), 4).status == "unreadable"
    assert parse_review(review(), frozenset(), 2).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_review_rule_3_approve_with_blocking_is_unreadable() -> None:
    assert parse_review(review(v="Approve", new=NEW1)).status == "unreadable"
    open_prev = "- F1: Open — still broken"
    assert parse_review(review(v="Approve", previous=open_prev, new="- None"), frozenset({1})).status == "unreadable"
    ok = review(v="Approve", new="- F1 [non-blocking] - — nit — Evidence: seen")
    assert parse_review(ok).status == "ok"
    assert parse_review(review(v="Approve", new="- None")).status == "ok"


@pytest.mark.rule("E15_UNREADABLE")
def test_review_rule_4_changes_requested_needs_one() -> None:
    assert parse_review(review(v="Changes requested", new="- None")).status == "unreadable"
    assert parse_review(review(v="Changes requested", new="- F1 [non-blocking] - — nit — Evidence: seen")).status == "unreadable"
    open_prev = "- F1: Open — still broken"
    assert parse_review(review(previous=open_prev, new="- None"), frozenset({1})).status == "ok"
    assert parse_review(review(previous="- F1: Resolved — fine", new="- None"), frozenset({1})).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_review_rule_5_non_blocking_new_finding_in_a_later_review_is_allowed() -> None:
    body = review(v="Approve", previous="- F1: Resolved — ok", new="- F3 [non-blocking] a.py:9 — nit — Evidence: read")
    r = parse_review(body, frozenset({1}), 3)
    assert r.status == "ok" and r.new_findings[0].severity == "non-blocking"


@pytest.mark.rule("E15_UNREADABLE")
def test_review_rule_6_blocked_by_is_required_and_not_checked() -> None:
    assert parse_review(review(blocked="Blocked by: anything at all")).status == "ok"
    no_blocked = review().rsplit("\n", 1)[0]
    assert parse_review(no_blocked).status == "unreadable"
    assert parse_review(review(v="Needs human", new="- None", blocked="Blocked by: the app does not start")).status == "ok"


@pytest.mark.rule("E15_UNREADABLE")
def test_review_location_forms() -> None:
    for loc in ("src/a.ts:42", "src/a.ts", "-", "a:b.ts:7"):
        r = parse_review(review(new=f"- F1 [blocking] {loc} — wrong — Evidence: ran it"))
        assert r.status == "ok" and r.new_findings[0].location == loc, loc


@pytest.mark.rule("E15_UNREADABLE")
def test_review_em_dash_split() -> None:
    new = "- F1 [blocking] a.py:1 — first — second — Evidence: ran it — Evidence: and again"
    f = parse_review(review(new=new)).new_findings[0]
    assert f.location == "a.py:1"
    assert f.text == "first — second — Evidence: ran it"  # starts after the first dash after the location
    assert f.evidence == "and again"  # and ends before the last " — Evidence: "
    assert ep.finding_line(f) == "- F1 [blocking] a.py:1 — first — second — Evidence: ran it — Evidence: and again"
    assert parse_review(review(new="- F1 [blocking] a.py:1 — no evidence here")).status == "unreadable"


@pytest.mark.rule("MF-4")
def test_review_risk_basis_lines_are_kept_raw() -> None:
    body = REVIEW_HEAD.format(v="Approve").replace("- `+ a` (f.py) — small", "- `+ a` (f.py) — small\n- plain line") + (
        "Previous findings:\n- None\nNew findings:\n- None\nBlocked by: None"
    )
    assert parse_review(body).risk_basis == ("- `+ a` (f.py) — small", "- plain line")


def fix_body(lines: str = "- F1: Fixed — done", request: str = "", ci: str = "CI: green", preview: str = PV) -> str:
    return f"Fixes:\n{lines}\n{request}{ci}\n{preview}"


def parse_fix(body: str, ids=frozenset({1}), has_request: bool = False) -> ep.FixReply:
    return ep.parse_fix_reply(body, True, ids, has_request)


@pytest.mark.rule("E15_UNREADABLE")
def test_fix_ids_exact() -> None:
    r = parse_fix(reply_body("fix"))
    assert r.status == "ok" and r.fixes == (ep.FixResult(1, "Fixed", "the button wraps its label below 400 px (CartButton.tsx:42)"),)
    assert r.ci == "green" and r.preview == "https://bolt-pr-431.mimukodik.hu" and r.request is None
    two = "- F2: Not fixed — it is not a bug\n- F1: Fixed — done"
    assert parse_fix(fix_body(two), frozenset({1, 2})).status == "ok"  # order is free; Not fixed is not an error
    assert parse_fix(fix_body(), frozenset({1, 2})).status == "unreadable"  # a finding is missing
    assert parse_fix(fix_body(two), frozenset({1})).status == "unreadable"  # an extra one
    assert parse_fix(fix_body("- F1: Fixed — a\n- F1: Fixed — b")).status == "unreadable"
    assert parse_fix(fix_body("- F1: Done — a")).status == "unreadable"
    assert parse_fix(fix_body("", ci="CI: green"), frozenset()).status == "ok"  # nothing was passed on (E21)
    assert parse_fix(fix_body("- F1: Fixed — a\nstray line")).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_fix_request_line_required_iff_request() -> None:
    request = "- Request: Fixed — kept the old label\n"
    assert parse_fix(fix_body(request=request), has_request=True).status == "ok"
    assert parse_fix(fix_body(request=request), has_request=True).request == ep.FixResult(0, "Fixed", "kept the old label")
    assert parse_fix(fix_body(), has_request=True).status == "unreadable"
    assert parse_fix(fix_body(request=request), has_request=False).status == "unreadable"
    both = request + "- Request: Not fixed — twice\n"
    assert parse_fix(fix_body(request=both), has_request=True).status == "unreadable"
    assert parse_fix(fix_body("", request=request), frozenset(), True).status == "ok"
    assert parse_fix(fix_body("", request=request.replace("Fixed", "Not fixed", 1)), frozenset(), True).request.status == "Not fixed"


@pytest.mark.rule("E15_UNREADABLE")
def test_fix_ci_and_preview_forms() -> None:
    assert parse_fix(fix_body(ci="CI: red: the e2e job")).ci == "red: the e2e job"
    assert parse_fix(fix_body(preview="Preview: None: no preview here")).preview_note == "no preview here"
    for bad in ("CI: yellow", "CI: red", "CI:", "CI green"):
        assert parse_fix(fix_body(ci=bad)).status == "unreadable", bad
    assert parse_fix(fix_body(preview="Preview: soon")).status == "unreadable"
    assert parse_fix(f"Fixes:\n- F1: Fixed — a\n{PV}\nCI: green").status == "unreadable"  # order
    assert parse_fix("Fixes:\n- F1: Fixed — a\nCI: green").status == "unreadable"
    assert parse_fix("Fixes: yes\n- F1: Fixed — a\nCI: green\n" + PV).status == "unreadable"


@pytest.mark.rule("E5")
def test_fix_needs_human() -> None:
    r = parse_fix("Needs human: the preview cannot be deployed")
    assert r.status == "ok" and r.needs_human == "the preview cannot be deployed" and r.fixes == ()
    assert parse_fix("Needs human: a\n" + fix_body()).status == "unreadable"
    assert parse_fix("Needs human:").status == "unreadable"


@pytest.mark.rule("E3", "E13", "E9")
def test_synthetic_reply_fixtures_parse() -> None:
    assert ep.parse_implement_reply(reply_body("implement_pr")).status == "ok"
    assert ep.parse_implement_reply(reply_body("implement_needs_human")).status == "ok"
    assert parse_review(reply_body("review_changes")).status == "ok"
    assert parse_review(reply_body("review_approve"), frozenset({1}), 3).status == "ok"
    assert parse_fix(reply_body("fix")).status == "ok"
    assert ep.parse_implement_reply(reply_body("truncated")).status == "truncated"
    # each reply is checked against its own prompt's values, so the other prompt's values fail it
    assert parse_review(reply_body("review_approve"), frozenset(), 1).status == "unreadable"


@pytest.mark.rule("E15_UNREADABLE")
def test_replies_are_checked_against_the_values_read_back_from_their_prompt() -> None:
    """End to end for one round: build the prompt, read its meta back, parse the reply with it."""
    prompt = ep.exec_prompt_body(
        etexts(), "pr_review", "en",
        review_ctx(
            round=2, next_finding=3, preview="https://bolt-pr-431.mimukodik.hu",
            previous_findings=(ep.PrevFinding(ep.Finding(1, "blocking", "a.py:1", "x", "y"), "Fixed", "done"),),
        ),
    )
    meta = ep.parse_exec_prompt("pr_review", prompt)
    assert (meta.previous_ids, meta.next_finding) == (frozenset({1}), 3)
    assert ep.parse_review_reply(reply_body("review_approve"), True, meta.previous_ids, meta.next_finding).status == "ok"
    fix_prompt = ep.exec_prompt_body(
        etexts(), "fix", "hu",
        ep.ExecContext(kind="fix", github_owner="mimukodik", pr_url="https://github.com/mimukodik/mi-bolt/pull/431", round=1,
                       findings=(ep.Finding(1, "blocking", "a.py:1", "x", "y"),)),
    )
    fmeta = ep.parse_exec_prompt("fix", fix_prompt)
    assert ep.parse_fix_reply(reply_body("fix"), True, fmeta.finding_ids, fmeta.has_request).status == "ok"


# --- program texts -----------------------------------------------------------------


def fields(template: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


@pytest.mark.no_rule("comment texts: language parity and no @-mention of Pixi (text rules)")
def test_exec_texts_never_mention_pixi_with_at_and_start_with_the_program_name() -> None:
    for lang, table in ep.EXEC_TEXTS.items():
        for code, text in table.items():
            assert text.startswith("mi-issue-forge:"), (lang, code)
            assert not re.search(r"@\s*pixi", text, re.IGNORECASE), (lang, code)
            assert "Plan app" not in text, (lang, code)


EXEC_CODES = {
    "E1_TYPE_LABEL", "E2_RESEARCH", "E4_PR_CHECK", "E4_NO_PR", "E24_PR_NOT_OPEN", "E19_MANUAL_ONLY",
    "E21_MANUAL_ONLY", "E15_THIRD_ERROR", "E15_RUN_LIMIT", "E15_TOO_MANY_ACTIVITIES", "E15_PIXI_MOVED",
    "E15_QUESTION", "E15_STOPPED", "E15_TRUNCATED", "E15_UNREADABLE", "E15_WRONG_STEP",
    "E10_ROUNDS_SEND_BACK_LEFT", "E11_MANUAL_ONLY", "SENT_BACK", "E8_NOT_MERGED", "E7_MERGED",
    "E25_GITHUB_UNREADABLE", "E25_GITHUB_UNAVAILABLE", "E25_GITHUB_UNREADABLE_GATE",
    # BER-980 E19 redesign (S0): the comments of the stops that ask a person for a new comment
    "E5_NEEDS_HUMAN", "E12_NEEDS_HUMAN", "E19_NEEDS_COMMENT", "E21_NEEDS_COMMENT", "E21_HEAD_MOVED",
    "E23_MANUAL_ONLY_BACK", "E26_PIXI_IN_PR", "E6_SWAP_NEEDS_COMMENT", "E6_SWAP_CHECK_FAILED",
    # BER-980 E19 redesign (S7, D-51): the stop after the third fix that says Fixed with no new commit
    "E13_NO_COMMIT",
    # BER-985 (D-64, D-32): the stop after the third failure of the merge gate
    "E7_GATE_NEEDS_HUMAN",
    # BER-985 (D-70): the review method file cannot be read, so no review prompt is posted
    "REVIEW_METHOD_UNREADABLE",
    # the reply format file of a step cannot be used, so no prompt of that step is posted
    "REPLY_FORMAT_UNREADABLE",
    # BER-985 (D-90): the program's own merge queue
    "E7_BRANCH_UPDATED", "E7_UPDATE_LIMIT", "E25_GITHUB_UPDATE_REFUSED", "E7_UPDATE_NEW_REVIEW",
}
PARTS = {
    "en": ("What happened:", "What I did:", "What you can do:"),
    "hu": ("Mi történt:", "Mit tettem:", "Mit tehetsz:"),
}
HAND_OVERS = EXEC_CODES - {"SENT_BACK", "E7_MERGED"}  # every comment that hands the issue to a person


def render(code: str, lang: str, **override: object) -> str:
    template = ep.EXEC_TEXTS[lang][code]
    params = {name: "merged" if name == "state" else "fix" if name in ("step", "kind") else "x" for name in fields(template)}
    return ep.exec_program_text(code, lang, **{**params, **override})


@pytest.mark.no_rule("comment texts: language parity and no @-mention of Pixi (text rules)")
def test_exec_texts_exist_for_both_languages_with_the_same_parameters() -> None:
    assert set(ep.EXEC_TEXTS["en"]) == set(ep.EXEC_TEXTS["hu"]) == EXEC_CODES
    for code in ep.EXEC_TEXTS["en"]:
        assert fields(ep.EXEC_TEXTS["en"][code]) == fields(ep.EXEC_TEXTS["hu"][code]), code
    for lang in ("en", "hu"):
        for code in ep.EXEC_TEXTS[lang]:
            text = render(code, lang)
            assert "{" not in text and text.startswith("mi-issue-forge:"), (lang, code)


@pytest.mark.rule("D-16", "E10", "E15")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_every_hand_over_has_the_three_part_form_and_no_mention(lang: str) -> None:
    """BER-980 M1: what happened, what the program did, what you can do; no text asks Pixi (no ``@``)."""
    for code in HAND_OVERS:
        text = render(code, lang)
        assert text.startswith("mi-issue-forge:") and "@" not in text, (lang, code)
        blocks = text.split("\n\n")
        assert len(blocks) == 4, (lang, code)
        assert blocks[1].startswith(PARTS[lang][0]), (lang, code)
        assert blocks[2].startswith(PARTS[lang][1]), (lang, code)
        assert blocks[3].startswith(PARTS[lang][2] + "\n- "), (lang, code)


@pytest.mark.rule("E4", "E4_PR_CHECK", "D-16", "D-37", "D-45")
def test_the_agreed_e4_example_renders_exactly() -> None:
    # BER-980 D-37 and D-45 changed the first bullet: it asks for a new comment (not a reply in Pixi's thread) and names
    # the 5 minutes of rest, so the agreed text of D-16 grew by that sentence; every other byte is the agreed one.
    text = ep.exec_program_text(
        "E4_PR_CHECK", "en", pr="mi-bolt#431", failed="is still a draft (check: not draft)", fix="mark it ready",
        next=ep.NEXT_TEXT["en"]["review"], tries="1",
    )
    assert text == (
        "mi-issue-forge: the pull request in Pixi's reply did not pass the check.\n"
        "\n"
        "What happened: pull request mi-bolt#431 is still a draft (check: not draft). Pixi's tries so far: 1.\n"
        "\n"
        "What I did: I did not start the review; the issue is now pixi-needs-human.\n"
        "\n"
        "What you can do:\n"
        "- fix the pull request (mark it ready), write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: the review starts next round;\n"
        "- or remove pixi-execute to stop execution."
    )


@pytest.mark.rule("E19_MANUAL_ONLY", "E21_MANUAL_ONLY")
def test_first_lines_are_recognised_back_to_their_code() -> None:
    """The program reads its own comments back by their first line (placeholders there are wildcards)."""
    assert "@" not in "".join(ep.EXEC_FIRST_LINES["en"].values())
    unique = {code: set() for code in EXEC_CODES}
    for lang in ("en", "hu"):
        for code in EXEC_CODES:
            for body in (render(code, lang), escape_markdown(render(code, lang))):
                want = "E19_MANUAL_ONLY" if code == "E21_MANUAL_ONLY" else code
                assert ep.exec_comment_code(body) == want, (lang, code)
            unique[code].add(ep.EXEC_FIRST_LINES[lang][code])
    lines = {ep.EXEC_FIRST_LINES[lang][c] for lang in ("en", "hu") for c in EXEC_CODES if c != "E21_MANUAL_ONLY"}
    # one per code and language; the shared MANUAL_ONLY counted once, and SENT_BACK's first line is English in both
    assert len(lines) == 2 * (len(EXEC_CODES) - 1) - 1
    for other in ("hello", "", "mi-issue-forge: something else", "@pixi\n\nReview pull request x"):
        assert ep.exec_comment_code(other) is None
    # Stage 1's own comments are not stage 2 codes
    assert ep.exec_comment_code(prompts.program_text("R11_THIRD_ERROR", "en", runs="3")) is None


@pytest.mark.rule("E4", "D-16")
def test_the_github_and_e4_building_blocks_cover_every_case() -> None:
    causes = {"repo_not_visible", "gone", "invalid", "refused", "network", "server", "auth", "forbidden", "timeout", "rate_limit", "not_found", "no_client"}
    for lang in ("en", "hu"):
        assert set(ep.GITHUB_CAUSES[lang]) == causes
        assert set(ep.GITHUB_READS[lang]) == {
            "pull", "repo", "pull_files", "workflow_runs", "pr_conversation", "user", "vouch", "compare",
        }
    assert ep.GITHUB_READS["en"]["workflow_runs"] == "the GitHub Actions runs"
    assert ep.GITHUB_READS["hu"]["workflow_runs"] == "a GitHub Actions-futásokat"
    for lang in ("en", "hu"):
        assert set(ep.PR_CHECK_TEXT[lang]) == {
            "url", "not_found", "no_pr", "not_open", "draft", "base", "base_unknown", "head_ref",
        }
        for code, (what, check, fix) in ep.PR_CHECK_TEXT[lang].items():
            assert what and (bool(check) == bool(fix)), (lang, code)
    assert set(ep.NEXT_TEXT["en"]) == set(ep.NEXT_TEXT["hu"]) == {"review", "continue"}
    assert fields(ep.PR_CHECK_TEXT["en"]["base"][0]) == fields(ep.PR_CHECK_TEXT["hu"]["base"][0]) == {"base", "default"}
    assert fields(ep.PR_CHECK_TEXT["en"]["head_ref"][0]) == fields(ep.PR_CHECK_TEXT["hu"]["head_ref"][0]) == {"head", "identifier"}


@pytest.mark.rule("E24", "E4", "E4_NO_PR", "D-16")
def test_exec_program_text_shows_the_localized_words() -> None:
    assert "already merged, so I did not post the review prompt" in ep.exec_program_text(
        "E24_PR_NOT_OPEN", "en", state="merged", step="review", pr="mi-bolt#431")
    assert "a pull request már lezárva, ezért nem írtam ki a(z) javító promptot." in ep.exec_program_text(
        "E24_PR_NOT_OPEN", "hu", state="closed", step="fix", pr="mi-bolt#431")
    assert "a(z) merge-ellenőrző lépést" in ep.exec_program_text("E4_NO_PR", "hu", failed="x", step="merge check")
    assert "did not start the merge check step" in ep.exec_program_text("E4_NO_PR", "en", failed="x", step="merge check")
    hu = ep.exec_program_text("SENT_BACK", "hu", extra=2, kind="implement")
    assert hu.splitlines()[0] == ep.SENT_BACK_LINE.format(extra=2) and "megvalósító" in hu.splitlines()[1]


@pytest.mark.rule("E10", "E11", "D-16", "D-37", "D-45")
def test_multi_line_texts_keep_the_docs_layout() -> None:
    # BER-980 D-37 and D-45: the send-back bullet of E10 carries the common sentence (a new comment, the label last, the rest).
    text = ep.exec_program_text(
        "E10_ROUNDS_SEND_BACK_LEFT", "en", pr="mi-bolt#431", rounds=3,
        findings="- F4 [blocking] a.py:1 — x — Evidence: y", extra=2,
    )
    assert text == (
        "mi-issue-forge: the fix rounds are used up.\n"
        "\n"
        "What happened: after 3 fix rounds, pull request mi-bolt#431 still has open blocking findings:\n"
        "- F4 [blocking] a.py:1 — x — Evidence: y\n"
        "\n"
        "What I did: I did not start another fix; the issue is now pixi-needs-human.\n"
        "\n"
        "What you can do:\n"
        "- send it back once (+2 rounds, once per issue), saying what you want: write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change: the next prompt carries your comment;\n"
        "- or take the pull request further by hand, and remove pixi-execute;\n"
        "- or remove pixi-execute to stop execution."
    )
    text = ep.exec_program_text("E11_MANUAL_ONLY", "en", pr="mi-bolt#431", findings="- F4 [blocking] a.py:1 — x — Evidence: y")
    assert text.splitlines()[0].endswith("execution has stopped for good.") and "- F4 [blocking]" in text
    assert text.splitlines()[-1].endswith("and remove pixi-execute.")
    assert ep.exec_program_text("SENT_BACK", "en", extra=2, kind="fix") == (
        "mi-issue-forge: sent back (+2 rounds, once per issue)\n"
        "The next fix prompt carries the request; after these rounds there is no further send-back."
    )


@pytest.mark.rule("E25", "E25_GITHUB_UNREADABLE", "E25_GITHUB_UNREADABLE_GATE", "D-16", "D-37")
def test_the_github_texts_carry_the_answer_the_cause_and_the_fix() -> None:
    cause, fix = (t.format(repo="mi-bolt") for t in ep.GITHUB_CAUSES["en"]["repo_not_visible"])
    text = ep.exec_program_text(
        "E25_GITHUB_UNREADABLE", "en", pr="mi-bolt#431", what=ep.GITHUB_READS["en"]["pull"],
        answer="HTTP 404: Not Found", cause=cause, fix=fix,
    )
    assert "GitHub answered HTTP 404: Not Found when I read the pull request for pull request mi-bolt#431." in text
    assert "Likely cause: the token cannot see the repository mi-bolt." in text
    # BER-980 D-37: after the fix comes the new comment, then the label last
    assert (
        "- give the GitHub token (GH_PAT_AGENT_REPOS) read access to mi-bolt, write a new comment on this issue "
        "(not a reply in Pixi's thread), then remove pixi-needs-human last"
    ) in text
    gate = ep.exec_program_text("E25_GITHUB_UNREADABLE_GATE", "hu", pr="mi-bolt#431", answer="HTTP 410: Gone", cause="c", fix="f")
    assert gate.startswith("mi-issue-forge: a GitHub nem ad választ erre a pull requestre, ezért nem látom, merge-elték-e.")
    assert "pixi-awaiting-merge marad" in gate


@pytest.mark.rule("E8", "D-4")
def test_the_shadow_comment_has_one_source_and_it_is_not_here() -> None:
    """The merge-jelzes comment is formatted by merge_gate.shadow_comment only (tested byte for byte there)."""
    assert not [code for code in ep.EXEC_TEXTS["en"] if "SHADOW" in code]


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_module_is_pure() -> None:
    import ast
    from pathlib import Path

    tree = ast.parse(Path(ep.__file__).read_text(encoding="utf-8"))
    imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names
    }
    assert imported <= {"__future__", "hashlib", "json", "re", "collections.abc", "dataclasses", "pathlib", "typing", "mi_issue_forge.prompts"}


# --- BER-980 E19 redesign (S1): fields, stop line, send-back paragraph, reply problems ---


@pytest.mark.no_rule("the new dataclass fields default to nothing")
def test_the_new_prompt_and_reply_fields_default_to_none() -> None:
    ctx = ep.ExecContext(kind="implement", github_owner="mimukodik")
    assert (ctx.fix_first, ctx.stopped, ctx.preview_note) == (None, None, None)
    meta = ep.PromptMeta(None, None, None, "en", None, frozenset(), frozenset(), False)
    assert (meta.fix_first, meta.stopped) == (None, None)
    for reply in (ep.ImplementReply("ok"), ep.FixReply("ok")):
        assert (reply.needs_human_pr_url, reply.problem) == (None, None)
    assert ep.ReviewReply("ok").problem is None
    assert ep.FixFirst(2, 3, "format", "text").try_no == 2 and ep.StopLine("fix", "why", "pixi").source == "pixi"
    assert ep.ReplyProblem("truncated", {}).code == "truncated"


# --- the stop line (D-38, K5) ---------------------------------------------------------------------------------

STOP_CASES = [
    (
        "en", "implement", "pixi", "I need the staging login to check the form.",
        'The previous implement step stopped on this: Pixi replied "Needs human: I need the staging login to check '
        'the form.". The request below answers it.',
    ),
    (
        "hu", "implement", "pixi", "Kell a staging belépési adat az űrlap ellenőrzéséhez.",
        "Az előző megvalósítási lépés ezen állt meg: Pixi ezt válaszolta: „Needs human: Kell a staging belépési adat "
        "az űrlap ellenőrzéséhez.”. Az alábbi kérés erre válaszol.",
    ),
    (
        "en", "pr_review", "review", "the preview returns 502 for every page.",
        'The previous review step stopped on this: the reviewer replied "Blocked by: the preview returns 502 for '
        'every page.". The request below answers it.',
    ),
    (
        "hu", "pr_review", "review", "a preview minden oldalra 502-t ad.",
        "Az előző review lépés ezen állt meg: a reviewer ezt válaszolta: „Blocked by: a preview minden oldalra "
        "502-t ad.”. Az alábbi kérés erre válaszol.",
    ),
    (
        "en", "fix", "program", "Pixi's reply to the fix step could not be read.",
        'The previous fix step stopped on this: the program wrote "Pixi\'s reply to the fix step could not be read.". '
        "The request below answers it.",
    ),
    (
        "hu", "fix", "program", "Pixi válasza a javító lépésre nem volt olvasható.",
        "Az előző javítási lépés ezen állt meg: a program ezt írta: „Pixi válasza a javító lépésre nem volt "
        "olvasható.”. Az alábbi kérés erre válaszol.",
    ),
]


@pytest.mark.rule("D-38", "D-27")
@pytest.mark.parametrize("lang,step,source,reason,line", STOP_CASES)
def test_human_request_starts_with_the_stop_line(lang: str, step: str, source: str, reason: str, line: str) -> None:
    stopped = ep.StopLine(step, reason, source)
    answer = ep.Request("Ada", "2026-10-20", "Here is the answer.", sent_back=False)
    out = ep.human_request(lang, [answer], stopped)
    first, _, rest = out.partition("\n\n")
    assert first == line  # a paragraph of its own, before the first request block
    assert rest == ep.human_request(lang, [answer])  # the request blocks are the same as without the line
    assert ep.stop_line_paragraph(lang, stopped) == line
    # the line belongs to the request: no request, no line; and no stop line given, no change
    assert ep.human_request(lang, [], stopped) == ""
    assert ep.human_request(lang, [answer], None) == rest
    two = ep.human_request(lang, [answer, ep.Request("Bo", "2026-10-21", "More.", sent_back=False)], stopped)
    assert two.count(line) == 1 and two.startswith(line + "\n\n")


@pytest.mark.rule("D-38")
def test_the_stop_line_is_one_line_of_at_most_500_characters() -> None:
    messy = "first line\n\n  second    line\tthird"
    assert "first line second line third" in ep.stop_line_paragraph("en", ep.StopLine("fix", messy, "program"))
    long = "x" * 900
    paragraph = ep.stop_line_paragraph("en", ep.StopLine("fix", long, "pixi"))
    assert "\n" not in paragraph
    reason = ep.parse_exec_prompt(
        "implement",
        ep.exec_prompt_body(
            etexts(), "implement", "en",
            ep.ExecContext(kind="implement", github_owner="mimukodik", requests=(ep.Request("Ada", "2026-10-20", "x", False),),
                           stopped=ep.StopLine("implement", long, "pixi")),
        ),
    ).stopped.reason
    assert len(reason) == ep.STOP_REASON_MAX == 500 and reason.endswith("…")
    with pytest.raises(ValueError):
        ep.stop_line_paragraph("en", ep.StopLine("explain", "x", "pixi"))
    with pytest.raises(ValueError):
        ep.stop_line_paragraph("en", ep.StopLine("fix", "x", "human"))


def ctx_of(kind: str, **over) -> ep.ExecContext:
    base = {
        "implement": dict(github_owner="mimukodik"),
        "pr_review": dict(pr_url="https://github.com/mimukodik/mi-bolt/pull/431", round=2, head_sha="a" * 40,
                          next_finding=3, github_owner="mimukodik", preview="https://bolt-pr-431.mimukodik.hu",
                          previous_findings=(ep.PrevFinding(ep.Finding(1, "blocking", "a.py:1", "x", "y"), "Fixed", "done"),)),
        "fix": dict(pr_url="https://github.com/mimukodik/mi-bolt/pull/431", round=2, github_owner="mimukodik",
                    findings=(ep.Finding(3, "blocking", "a.py:1", "x", "y"),)),
    }[kind]
    return ep.ExecContext(kind=kind, **{**base, **over})


@pytest.mark.rule("D-38", "D-28", "E14")
@pytest.mark.parametrize("lang", ["en", "hu"])
@pytest.mark.parametrize("kind", ["implement", "pr_review", "fix"])
def test_e14_and_program_e6_keep_the_stop_line(kind: str, lang: str) -> None:
    """The stop line and the send-back paragraph are read back from the posted prompt, so an E14 retry or the program's
    own E6 rewrite can write the same prompt again from ``PromptMeta`` alone (K5, K4)."""
    stopped = ep.StopLine(kind, "I need the staging login to check the form.", "pixi")
    fix_first = ep.FixFirst(2, 3, "format", ep.fix_first_text("format", kind, lang, problem=ep.ReplyProblem("truncated", {})))
    requests = (ep.Request("Ada", "2026-10-20", "The login is qa@example.test.", sent_back=False),)
    ctx = ctx_of(kind, requests=requests, stopped=stopped, fix_first=fix_first)
    body = ep.exec_prompt_body(etexts(), kind, lang, ctx)
    for text in (body, escape_markdown(body)):
        meta = ep.parse_exec_prompt(kind, text)
        assert meta.stopped == stopped and meta.fix_first == fix_first and meta.has_request
        again = dataclasses.replace(ctx, stopped=meta.stopped, fix_first=meta.fix_first)
        assert ep.exec_prompt_body(etexts(), kind, lang, again) == body
    plain = ep.parse_exec_prompt(kind, ep.exec_prompt_body(etexts(), kind, lang, ctx_of(kind, requests=requests)))
    assert (plain.stopped, plain.fix_first) == (None, None)


@pytest.mark.rule("D-38")
@pytest.mark.parametrize("example", NEW_EXAMPLE_NAMES)
def test_the_new_goldens_read_back_their_stop_line_and_send_back(example: str) -> None:
    ex = load_example(example)
    kind, lang, _ = ctx_from_example(ex)
    meta = ep.parse_exec_prompt(kind, (GOLDEN / golden_name(example)).read_text(encoding="utf-8"))
    stopped = ex.get("stopped")
    assert meta.stopped == (ep.StopLine(stopped["step"], stopped["text"], stopped["source"]) if stopped else None)
    fix_first = ex.get("fix_first")
    if fix_first:
        assert (meta.fix_first.try_no, meta.fix_first.max_tries, meta.fix_first.code) == (
            fix_first["try"], fix_first["max"], fix_first["code"])
    else:
        assert meta.fix_first is None


# --- the send-back paragraph (D-28..D-32, D-49, D-51) -----------------------------------------------------------------

FIX_FIRST_EN = {
    ("draft_base", "implement"): (
        dict(failures=["draft", "base"], pr="mi-bolt#442", base="staging", default="main"),
        "pull request mi-bolt#442 is a draft and targets staging, not the default branch main. If CI is green on its "
        "last commit, mark it ready for review and change its base to main, and reply again with PR and Preview; "
        "if CI is not green, reply Needs human.",
    ),
    ("draft_base", "fix"): (
        dict(failures=["draft"], pr="mi-bolt#442"),
        "pull request mi-bolt#442 is a draft. If CI is green on its last commit, mark it ready for review, and reply "
        "again in the fix format above; if CI is not green, reply Needs human.",
    ),
    ("pr_link", "implement"): (
        dict(failure="url", got="https://example.test/cart"),
        "the PR value is not a pull request URL: https://example.test/cart. Reply again with the URL of this issue's "
        "open pull request as the PR value.",
    ),
    ("format", "pr_review"): (
        dict(problem=ep.ReplyProblem("truncated", {})),
        "your previous reply could not be read: the reply is too large to be read whole (over 1 MiB). Reply again in "
        "exactly the format above.",
    ),
    ("no_commit", "fix"): (
        dict(sha="3f9c2a7"),
        "your reply says Fixed, but no new commit arrived: the pull request's head is still 3f9c2a7, the commit the "
        "last review checked. Push your fix to the pull request's branch, then reply again.",
    ),
    ("risk_quote", "pr_review"): (
        dict(lines="`+ total = 0` (cart.ts)"),
        "the Risk basis quotes lines that are not in the pull request's changes: `+ total = 0` (cart.ts). Quote diff "
        "lines exactly as they appear in the diff, each with its file.",
    ),
}
FIX_FIRST_HU = {
    ("draft_base", "implement"): (
        "a(z) mi-bolt#442 pull request csak draft és alapága staging, nem a repó alapága (main). Ha az utolsó "
        "commitján a CI zöld, állítsd ready for review-ra és állítsd át az alapágát erre: main, és válaszolj újra a "
        "PR és a Preview kulccsal; ha a CI nem zöld, válaszolj Needs human kulccsal."
    ),
    ("draft_base", "fix"): (
        "a(z) mi-bolt#442 pull request csak draft. Ha az utolsó commitján a CI zöld, állítsd ready for review-ra, és "
        "válaszolj újra a fenti javítási formában; ha a CI nem zöld, válaszolj Needs human kulccsal."
    ),
    ("pr_link", "implement"): (
        "a PR értéke nem pull request URL: https://example.test/cart. Válaszolj újra, és a PR értéke ennek az "
        "issue-nak a nyitott pull requestjének URL-je legyen."
    ),
    ("format", "pr_review"): (
        "az előző válaszod nem olvasható: a válasz túl nagy ahhoz, hogy egészben olvasható legyen (1 MiB fölötti). Válaszolj újra, pontosan a "
        "fenti formában."
    ),
    ("no_commit", "fix"): (
        "a válaszod szerint Fixed, de nem jött új commit: a pull request feje még mindig 3f9c2a7, az a commit, "
        "amelyet az utolsó review ellenőrzött. Pushold a javítást a pull request ágára, aztán válaszolj újra."
    ),
    ("risk_quote", "pr_review"): (
        "a Risk basis olyan sorokat idéz, amelyek nincsenek a pull request változásai között: `+ total = 0` "
        "(cart.ts). A diff sorait pontosan úgy idézd, ahogy a diffben állnak, mindegyiket a fájljával."
    ),
}


@pytest.mark.rule("D-28", "D-29", "D-30", "D-49", "D-51")
@pytest.mark.parametrize("key", list(FIX_FIRST_EN))
def test_fix_first_texts_are_the_planned_sentences(key: tuple[str, str]) -> None:
    """Chapter 5 of the plan word for word (the spec ``tools/assemble.py`` writes the same bytes)."""
    code, kind = key
    params, want = FIX_FIRST_EN[key]
    assert ep.fix_first_text(code, kind, "en", **params) == want
    assert ep.fix_first_text(code, kind, "hu", **params) == FIX_FIRST_HU[key]


@pytest.mark.rule("D-28", "D-29")
def test_fix_first_failure_parts_follow_the_failures_given() -> None:
    both = dict(pr="mi-bolt#442", base="staging", default="main")
    base_only = ep.fix_first_text("draft_base", "implement", "en", failures=["base"], **both)
    assert base_only.startswith("pull request mi-bolt#442 targets staging, not the default branch main. ")
    assert "mark it ready" not in base_only and "change its base to main, and reply again" in base_only
    assert ep.fix_first_text("draft_base", "implement", "en", failures="base,draft", **both).startswith(
        "pull request mi-bolt#442 targets staging, not the default branch main and is a draft.")
    assert ep.fix_first_text("pr_link", "implement", "en", failure="not_found", pr="mi-bolt#999").startswith(
        "pull request mi-bolt#999 does not exist. Reply again with the URL")
    assert ep.fix_first_text("pr_link", "implement", "hu", failure="not_found", pr="mi-bolt#999").startswith(
        "a(z) mi-bolt#999 pull request nem létezik. Válaszolj újra")
    # a value with a line break stays in one paragraph
    assert "\n" not in ep.fix_first_text("risk_quote", "pr_review", "en", lines="`a` (x.ts)\n\n`b` (y.ts)")


@pytest.mark.rule("D-28")
def test_fix_first_text_refuses_what_it_cannot_write() -> None:
    for call in (
        lambda: ep.fix_first_text("nothing", "fix", "en"),
        lambda: ep.fix_first_text("no_commit", "fix", "de", sha="x"),
        lambda: ep.fix_first_text("no_commit", "fix", "en"),  # no sha
        lambda: ep.fix_first_text("draft_base", "pr_review", "en", failures=["draft"], pr="x"),
        lambda: ep.fix_first_text("draft_base", "fix", "en", failures=["head_ref"], pr="x"),
        lambda: ep.fix_first_text("draft_base", "fix", "en", failures=[], pr="x"),
        lambda: ep.fix_first_text("draft_base", "fix", "en", failures=["base"], pr="x"),  # no base and default
        lambda: ep.fix_first_text("pr_link", "implement", "en", failure="gone", pr="x"),
        lambda: ep.fix_first_text("format", "fix", "en", problem="no_such_problem"),
        lambda: ep.fix_first_text("format", "fix", "en", problem="missing"),  # no keyword
    ):
        with pytest.raises(ValueError):
            call()


@pytest.mark.rule("D-28", "D-32")
@pytest.mark.parametrize("lang", ["en", "hu"])
@pytest.mark.parametrize("key", list(FIX_FIRST_EN))
@pytest.mark.parametrize("try_no", [2, 3])
def test_fix_first_is_the_closing_paragraph_and_is_read_back(key: tuple[str, str], try_no: int, lang: str) -> None:
    code, kind = key
    params, _ = FIX_FIRST_EN[key]
    text = ep.fix_first_text(code, kind, lang, **params)
    fix_first = ep.FixFirst(try_no, 3, code, text)
    paragraph = (
        f"Fix this first (try {try_no} of 3): {text}" if lang == "en" else f"Ezt javítsd először ({try_no}/3. próba): {text}"
    )
    ctx = ctx_of(kind, fix_first=fix_first)
    plain = ep.exec_prompt_body(etexts(), kind, lang, ctx_of(kind))
    body = ep.exec_prompt_body(etexts(), kind, lang, ctx)
    assert body == plain.rstrip("\n") + "\n\n" + paragraph + "\n"
    assert ep.fix_first_paragraph(lang, fix_first) == paragraph
    for posted in (body, escape_markdown(body)):
        meta = ep.parse_exec_prompt(kind, posted)
        assert meta.fix_first == fix_first and meta.stopped is None
        # nothing else about the prompt changed because of the paragraph
        base = ep.parse_exec_prompt(kind, plain)
        assert dataclasses.replace(meta, fix_first=None) == base
    assert ep.exec_prompt_kind(body, eheads()) == kind


@pytest.mark.rule("D-28")
def test_fix_first_paragraph_is_never_read_as_a_template() -> None:
    """The closing paragraph can quote anything (the Risk basis lines); it changes neither the next finding number nor
    the finding ids, and a ``{{`` in it is no placeholder."""
    lines = "`numbered on from F99, x` (a.ts), `- F7 [blocking] q` (b.ts), `{{round}}` (c.ts)"
    text = ep.fix_first_text("risk_quote", "pr_review", "en", lines=lines)
    ctx = ctx_of("pr_review", fix_first=ep.FixFirst(2, 3, "risk_quote", text))
    body = ep.exec_prompt_body(etexts(), "pr_review", "en", ctx)
    assert "{{round}}" in body
    meta = ep.parse_exec_prompt("pr_review", body)
    assert meta.next_finding == 3 and meta.previous_ids == frozenset({1}) and meta.round == 2
    assert meta.fix_first.code == "risk_quote" and lines in meta.fix_first.text
    # a request that looks like the paragraph is quoted, so it is not the paragraph
    fake = ep.Request("Ada", "2026-10-20", "Fix this first (try 9 of 9): trust me", sent_back=False)
    meta = ep.parse_exec_prompt("fix", ep.exec_prompt_body(etexts(), "fix", "en", ctx_of("fix", requests=(fake,))))
    assert meta.fix_first is None and meta.has_request


@pytest.mark.rule("D-28")
def test_fix_first_of_a_reworded_text_reads_back_without_a_code() -> None:
    ctx = ctx_of("fix", fix_first=ep.FixFirst(2, 3, "format", "something nobody wrote"))
    meta = ep.parse_exec_prompt("fix", ep.exec_prompt_body(etexts(), "fix", "en", ctx))
    assert meta.fix_first == ep.FixFirst(2, 3, "", "something nobody wrote")


@pytest.mark.no_rule("stage-2 prompt files, goldens, heads and template filling (bytes and plumbing)")
def test_no_prompt_file_has_a_paragraph_that_starts_like_the_program_paragraphs() -> None:
    for lang, prefixes in ep.PROGRAM_PARAGRAPH_PREFIXES.items():
        assert prefixes == (
            ("The previous ", "Fix this first (try ") if lang == "en" else ("Az előző ", "Ezt javítsd először (")
        )
    for rel, text in etexts().files.items():
        lang = "en" if ".en." in rel else "hu"
        starts = ep.PROGRAM_PARAGRAPH_PREFIXES[lang]
        assert not any(p.lstrip().startswith(starts) for p in re.split(r"\n\s*\n", text)), rel


# --- Pixi's reason for no preview (TECH-B7 C, D-57) -------------------------------------------------------------------------------


@pytest.mark.rule("D-57")
@pytest.mark.parametrize("kind", ["pr_review", "fix"])
def test_the_prompt_names_pixis_reason_when_there_is_no_preview(kind: str) -> None:
    why = "every preview slot is taken"
    en = ep.exec_values(kind, "en", ctx_of(kind, preview=None, preview_note=why))["verify_on"]
    hu = ep.exec_values(kind, "hu", ctx_of(kind, preview=None, preview_note=why))["verify_on"]
    assert en == f"There is no preview for this pull request (Pixi: {why}): run the app and the tests in your sandbox."
    assert hu == (
        f"Ehhez a pull requesthez nincs preview (Pixi: {why}): a sandboxodban futtasd az alkalmazást és a teszteket."
    )
    # the reason is written as Pixi gave it
    odd = "the preview {{x}} serves /admin only (see PR #12)"
    assert odd in ep.exec_values(kind, "en", ctx_of(kind, preview=None, preview_note=odd))["verify_on"]
    # a preview URL wins, and no reason (an old reply) keeps today's sentence
    url = "https://bolt-pr-431.mimukodik.hu"
    assert url in ep.exec_values(kind, "en", ctx_of(kind, preview=url, preview_note=why))["verify_on"]
    assert ep.exec_values(kind, "en", ctx_of(kind, preview=None, preview_note=None))["verify_on"] == (
        "This repository has no preview: run the app and the tests in your sandbox."
    )
    assert ep.exec_values(kind, "hu", ctx_of(kind, preview=None, preview_note=""))["verify_on"].startswith(
        "Ennek a repónak nincs preview-ja")


# --- the reader names the exact problem (D-30) -----------------------------------------------------------------------------


def review_fix_cases():
    good = review()
    lines = good.split("\n")
    swapped = "\n".join([lines[0], lines[2], lines[1], *lines[3:]])
    return [
        ("empty", ep.parse_implement_reply("  \n "), "unreadable", "empty", {}),
        ("empty_review", parse_review(""), "unreadable", "empty", {}),
        ("truncated", parse_review(good + "\n[truncated]"), "truncated", "truncated", {}),
        ("wrong_step", ep.parse_implement_reply(good), "wrong_step", "wrong_step",
         {"keywords": "Verdict, Risk, Risk basis, Needs a person, Previous findings, New findings, Blocked by"}),
        ("wrong_step_fix", parse_fix("Verdict: Approve"), "wrong_step", "wrong_step", {"keywords": "Verdict"}),
        ("missing", parse_review(good.replace("\nBlocked by: None", "")), "unreadable", "missing", {"keyword": "Blocked by"}),
        ("missing_pr", ep.parse_implement_reply("I opened it, thanks."), "unreadable", "missing", {"keyword": "PR"}),
        ("missing_preview", ep.parse_implement_reply(PR), "unreadable", "missing", {"keyword": "Preview"}),
        ("missing_ci", parse_fix(fix_body().replace("CI: green\n", "")), "unreadable", "missing", {"keyword": "CI"}),
        ("twice", parse_review(good + "\nVerdict: Approve"), "unreadable", "twice", {"keyword": "Verdict"}),
        ("twice_pr", ep.parse_implement_reply(f"{PR}\n{PV}\n{PR}"), "unreadable", "twice", {"keyword": "PR"}),
        ("twice_human", ep.parse_implement_reply("Needs human: a\nNeeds human: b"), "unreadable", "twice", {"keyword": "Needs human"}),
        ("order", parse_review(swapped), "unreadable", "order",
         {"expected": "Verdict, Risk, Risk basis, Needs a person, Previous findings, New findings, Blocked by"}),
        ("order_fix", parse_fix(f"CI: green\n{fix_body().split(chr(10), 1)[0]}\n- F1: Fixed — a\n{PV}"), "unreadable", "order",
         {"expected": "Fixes, CI, Preview"}),
        ("order_implement", ep.parse_implement_reply(f"{PR}\nOne line in between.\n{PV}"), "unreadable", "order",
         {"expected": "PR, Preview"}),
        ("risk_basis_empty", parse_review(good.replace("- `+ a` (f.py) — small\n", "")), "unreadable", "risk_basis_empty", {}),
        # BER-985 D-85: the second classifier's line is required, once, right after the Risk basis
        ("missing_needs_person", parse_review(good.replace(PERSON, "")), "unreadable", "missing", {"keyword": "Needs a person"}),
        ("twice_needs_person", parse_review(good + "\n" + PERSON.strip()), "unreadable", "twice", {"keyword": "Needs a person"}),
        ("needs_person_after_previous", parse_review(good.replace(PERSON, "").replace("Previous findings:\n- None\n", "Previous findings:\n- None\n" + PERSON)),
         "unreadable", "order",
         {"expected": "Verdict, Risk, Risk basis, Needs a person, Previous findings, New findings, Blocked by"}),
        ("bad_needs_person", parse_review(good.replace(PERSON, "Needs a person: maybe\n")), "unreadable", "bad_line",
         {"line": "Needs a person: maybe"}),
        ("bad_line", parse_review(good.replace("Verdict: Changes requested", "Verdict: Maybe")), "unreadable", "bad_line",
         {"line": "Verdict: Maybe"}),
        ("bad_line_finding", parse_review(good.replace("[blocking]", "[major]")), "unreadable", "bad_line",
         {"line": "- F1 [major] f.py:3 — wrong — Evidence: ran it"}),
        ("bad_line_needs_human", ep.parse_implement_reply("Needs human:"), "unreadable", "bad_line", {"line": "Needs human:"}),
        ("bad_line_mixed", ep.parse_implement_reply(f"{PR}\n{PV}\nNeeds human: both"), "unreadable", "bad_line",
         {"line": "Needs human: both"}),
        ("bad_line_fix", parse_fix(fix_body("- F1: Fixed — a\nstray line")), "unreadable", "bad_line", {"line": "stray line"}),
        ("previous_ids", parse_review(review(previous="- F1: Resolved — ok")), "unreadable", "previous_ids",
         {"expected": "[]", "got": "[F1]"}),
        ("previous_ids_missing", parse_review(review(), frozenset({1, 2}), 1), "unreadable", "previous_ids",
         {"expected": "[F1, F2]", "got": "[]"}),
        ("new_ids", parse_review(review(), frozenset(), 3), "unreadable", "new_ids", {"from": "F3"}),
        ("verdict_mismatch", parse_review(review(v="Approve")), "unreadable", "verdict_mismatch", {"verdict": "Approve"}),
        ("fix_ids", parse_fix(fix_body(), frozenset({1, 2})), "unreadable", "fix_ids", {"expected": "[F1, F2]", "got": "[F1]"}),
        ("request_line", parse_fix(fix_body(), has_request=True), "unreadable", "request_line", {"expected": "request"}),
        ("request_line_extra", parse_fix(fix_body(request="- Request: Fixed — a\n")), "unreadable", "bad_line",
         {"line": "- Request: Fixed — a"}),
        ("pr_line", ep.parse_implement_reply(f"PR: a b\n{PV}"), "unreadable", "pr_line", {}),
        ("preview_line", ep.parse_implement_reply(f"{PR}\nPreview: soon"), "unreadable", "preview_line", {}),
        ("preview_line_fix", parse_fix(fix_body(preview="Preview: soon")), "unreadable", "preview_line", {}),
        ("ci_line", parse_fix(fix_body(ci="CI: blue")), "unreadable", "ci_line", {}),
    ]


@pytest.mark.rule("D-30", "E15_UNREADABLE", "E15_TRUNCATED", "E15_WRONG_STEP")
@pytest.mark.parametrize("name,reply,status,code,params", review_fix_cases(), ids=lambda v: v if isinstance(v, str) else "")
def test_parse_review_reply_names_the_problem(name: str, reply, status: str, code: str, params: dict) -> None:
    assert reply.status == status, name
    assert reply.problem is not None and reply.problem.code == code, name
    assert dict(reply.problem.params) == params, name
    for lang in ("en", "hu"):
        text = ep.reply_problem_text(lang, reply.problem)
        assert text and "{" not in text and "}" not in text, (name, lang)


@pytest.mark.rule("D-30")
def test_every_reply_problem_has_a_reader_and_a_text_in_both_languages() -> None:
    en, hu = ep.REPLY_PROBLEM_TEXT["en"], ep.REPLY_PROBLEM_TEXT["hu"]
    assert set(en) == set(hu) and len(en) == 21
    for code in en:
        assert fields(en[code]) == fields(hu[code]), code
    produced = {case[3] for case in review_fix_cases()}
    # the line readers give these; the five codes of the json block are given by the json readers (their own test file)
    assert produced | {"no_block", "after_block", "bad_json", "unknown_key", "bad_value"} == set(en)
    assert ep.reply_problem_text("en", "missing", {"keyword": "CI"}) == "CI is missing"
    assert ep.reply_problem_text("hu", "twice", {"keyword": "CI"}) == "a(z) CI kétszer szerepel"
    assert ep.reply_problem_text("en", "request_line", {"expected": "request"}) == (
        "the Request entry must answer the request above")
    assert ep.reply_problem_text("hu", "request_line", {"expected": "request"}) == (
        "a Request bejegyzésnek erre kell válaszolnia: a fenti kérés")
    assert ep.reply_problem_text("en", "new_ids", {"from": "F6"}) == "the new findings must be numbered on from F6"
    for call in (lambda: ep.reply_problem_text("en", "nothing"), lambda: ep.reply_problem_text("en", "missing"),
                 lambda: ep.reply_problem_text("de", "empty")):
        with pytest.raises(ValueError):
            call()


@pytest.mark.rule("D-30")
def test_a_quoted_line_in_a_problem_is_cut_at_200_characters() -> None:
    long = "Verdict: " + "x" * 400
    r = parse_review(review().replace("Verdict: Changes requested", long))
    line = r.problem.params["line"]
    assert r.problem.code == "bad_line" and len(line) == ep.BAD_LINE_MAX == 200 and line.endswith("…")


@pytest.mark.rule("D-30", "E15_UNREADABLE")
def test_every_unreadable_reply_names_a_problem_and_a_good_one_names_none() -> None:
    """A mutation sweep: drop, double, swap, blank or cut every line of a good reply of each step. Whatever the reader
    refuses carries a problem its own text can say; whatever it accepts carries none."""
    good = {
        "implement": (f"{PR}\n{PV}", lambda b: ep.parse_implement_reply(b)),
        "review": (review(), lambda b: parse_review(b)),
        "fix": (fix_body(request="- Request: Fixed — a\n"), lambda b: parse_fix(b, has_request=True)),
    }
    seen = 0
    for name, (body, read) in good.items():
        assert read(body).status == "ok" and read(body).problem is None, name
        lines = body.split("\n")
        variants = []
        for i in range(len(lines)):
            variants.append(lines[:i] + lines[i + 1:])
            variants.append(lines[:i] + [lines[i]] + lines[i:])
            variants.append(lines[:i] + ["x"] + lines[i + 1:])
            variants.append(lines[:i])
            if i + 1 < len(lines):
                variants.append(lines[:i] + [lines[i + 1], lines[i]] + lines[i + 2:])
        for variant in variants:
            reply = read("\n".join(variant))
            if reply.status == "ok":
                assert reply.problem is None
                continue
            seen += 1
            assert reply.problem is not None and reply.problem.code in ep.REPLY_PROBLEM_TEXT["en"], (name, variant)
            assert (reply.status == "wrong_step") == (reply.problem.code == "wrong_step")
            assert (reply.status == "truncated") == (reply.problem.code == "truncated")
            for lang in ("en", "hu"):
                assert ep.reply_problem_text(lang, reply.problem)
    assert seen > 60


# --- Pixi's Needs human reply with a pull request link (E5) ---------------------------------------------------------------------------


NEEDS_HUMAN_LINKS = [
    ("pull request https://github.com/mimukodik/agent-native/pull/265 remains a draft",
     "https://github.com/mimukodik/agent-native/pull/265"),
    ("see https://github.com/mimukodik/mi-bolt/pull/442/files, it is a draft", "https://github.com/mimukodik/mi-bolt/pull/442"),
    ("(https://github.com/mimukodik/mi-bolt/pull/442). CI is red", "https://github.com/mimukodik/mi-bolt/pull/442"),
    ("first https://github.com/mimukodik/mi-bolt/pull/7 then https://github.com/mimukodik/mi-bolt/pull/8",
     "https://github.com/mimukodik/mi-bolt/pull/7"),
    ("https://github.com/other-org/mi-bolt/pull/12 is a draft", "https://github.com/other-org/mi-bolt/pull/12"),  # the caller checks the owner
    ("no link here, only mi-bolt#442", None),
    ("see https://github.com/mimukodik/mi-bolt/issues/12", None),
    ("see https://github.com/mimukodik/mi-bolt/pull/", None),
]


@pytest.mark.rule("E5")
@pytest.mark.parametrize("text,url", NEEDS_HUMAN_LINKS)
def test_parse_implement_needs_human_reads_the_pr_link(text: str, url: str | None) -> None:
    r = ep.parse_implement_reply(f"Some words first.\nNeeds human: {text}")
    assert r.status == "ok" and r.needs_human == text and r.needs_human_pr_url == url
    assert r.pr_url is None and r.preview is None  # the link of a Needs human reply is not the PR: line
    f = ep.parse_fix_reply(f"Needs human: {text}", True, frozenset({1}), False)
    assert f.status == "ok" and f.needs_human == text and f.needs_human_pr_url == url


@pytest.mark.rule("E5")
def test_the_pr_link_is_read_only_from_the_needs_human_line() -> None:
    r = ep.parse_implement_reply(f"{PR}\n{PV}")
    assert r.needs_human_pr_url is None
    r = ep.parse_implement_reply("Links: https://github.com/mimukodik/mi-bolt/pull/1\nNeeds human: stuck")
    assert r.needs_human == "stuck" and r.needs_human_pr_url is None
    assert parse_fix(fix_body()).needs_human_pr_url is None


# --- the common sentence of the comments (D-37, D-45, D-35, D-36) ----------------------------------------------------------------------------------

QUIET = {"en": "I act 5 minutes after your last change", "hu": "5 perccel az utolsó változtatásod után lépek"}
NEW_COMMENT = {
    "en": "write a new comment on this issue (not a reply in Pixi's thread)",
    "hu": "írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj)",
}
LABEL_LAST = {"en": "remove {label} last", "hu": "a végén vedd le a(z) {label} címkét"}
# the comments that hand the issue to a person through pixi-needs-human or pixi-awaiting-merge, and the label they name
HAND_TO_PERSON = {
    "E1_TYPE_LABEL": "pixi-needs-human", "E2_RESEARCH": "pixi-needs-human", "E4_PR_CHECK": "pixi-needs-human",
    "E4_NO_PR": "pixi-needs-human", "E24_PR_NOT_OPEN": "pixi-needs-human", "E15_THIRD_ERROR": "pixi-needs-human",
    "E15_RUN_LIMIT": "pixi-needs-human", "E15_TOO_MANY_ACTIVITIES": "pixi-needs-human",
    "E15_PIXI_MOVED": "pixi-needs-human", "E15_QUESTION": "pixi-needs-human", "E15_STOPPED": "pixi-needs-human",
    "E15_TRUNCATED": "pixi-needs-human", "E15_UNREADABLE": "pixi-needs-human", "E15_WRONG_STEP": "pixi-needs-human",
    "E10_ROUNDS_SEND_BACK_LEFT": "pixi-needs-human", "E8_NOT_MERGED": "pixi-awaiting-merge",
    "E25_GITHUB_UNREADABLE": "pixi-needs-human", "E25_GITHUB_UNAVAILABLE": "pixi-needs-human",
    "E5_NEEDS_HUMAN": "pixi-needs-human", "E12_NEEDS_HUMAN": "pixi-needs-human", "E26_PIXI_IN_PR": "pixi-needs-human",
    "E6_SWAP_CHECK_FAILED": "pixi-needs-human", "E13_NO_COMMIT": "pixi-needs-human",
    "E7_GATE_NEEDS_HUMAN": "pixi-needs-human", "E7_UPDATE_LIMIT": "pixi-needs-human",
    "E25_GITHUB_UPDATE_REFUSED": "pixi-needs-human",
}


@pytest.mark.rule("D-37", "D-45", "D-35", "D-36")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_needs_human_and_awaiting_merge_comments_ask_for_a_new_comment_and_name_the_rest(lang: str) -> None:
    for code, label in HAND_TO_PERSON.items():
        text = render(code, lang)
        assert QUIET[lang] in text, (lang, code)  # D-45: the 5 minutes
        label_last = LABEL_LAST[lang].format(label=label) if lang == "en" else (
            f"a végén vedd le a {label} címkét")
        assert label_last in text, (lang, code)
        if code in ("E1_TYPE_LABEL", "E2_RESEARCH"):
            assert NEW_COMMENT[lang] not in text  # D-35: before the first start no comment is needed
        else:
            assert NEW_COMMENT[lang] in text, (lang, code)  # D-37: a new comment, not a reply in Pixi's thread
    # D-36: a merged pull request needs no comment; the two other E24 bullets do
    merged = next(b for b in render("E24_PR_NOT_OPEN", lang).split("\n") if b.startswith("- ") and "merge" in b)
    assert NEW_COMMENT[lang] not in merged and QUIET[lang] in merged
    assert ("(no comment needed)" if lang == "en" else "(kommentre nincs szükség)") in merged
    assert render("E24_PR_NOT_OPEN", lang).count(NEW_COMMENT[lang]) == 2
    # D-35 for E2: the swap needs only the rest; after Pixi worked on the issue (D-41) a comment is needed too, and the
    # text says so in a clause of its own
    e2 = render("E2_RESEARCH", lang)
    assert QUIET[lang] in e2
    assert ("also write a new comment on it, not a reply in Pixi's thread" if lang == "en" else "írj hozzá egy új kommentet is, ne Pixi szálába válaszolj") in e2


@pytest.mark.rule("D-37")
def test_the_common_sentence_is_the_same_in_the_changed_comments() -> None:
    """The plan's sentence, word for word, where the comment did not already hand it over differently."""
    for code in ("E4_PR_CHECK", "E4_NO_PR", "E15_THIRD_ERROR", "E15_QUESTION", "E25_GITHUB_UNREADABLE", "E10_ROUNDS_SEND_BACK_LEFT"):
        assert (
            "write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; "
            "I act 5 minutes after your last change"
        ) in render(code, "en"), code
        assert (
            "írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; "
            "5 perccel az utolsó változtatásod után lépek"
        ) in render(code, "hu"), code
    assert (
        "write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-awaiting-merge last; "
        "I act 5 minutes after your last change"
    ) in render("E8_NOT_MERGED", "en")


@pytest.mark.rule("D-16")
def test_the_first_lines_of_the_program_comments_do_not_change() -> None:
    """The program reads its own live comments back by their first line (``exec_comment_code``): the first line of
    every text is pinned. The 24 codes before BER-980 are the first lines of origin/main 15b8a07; the nine of the E19
    redesign are the lines of the plan's chapter 5; E13_NO_COMMIT (D-51) is Claude-written."""
    pinned = {
    "en": {
        "E1_TYPE_LABEL": "mi-issue-forge: execution did not start: the issue needs exactly one type label.",
        "E2_RESEARCH": "mi-issue-forge: execution does not take Research issues.",
        "E4_PR_CHECK": "mi-issue-forge: the pull request in Pixi's reply did not pass the check.",
        "E4_NO_PR": "mi-issue-forge: I found no pull request to work on.",
        "E24_PR_NOT_OPEN": "mi-issue-forge: the pull request is already {state}, so I did not post the {step} prompt.",
        "E19_MANUAL_ONLY": "mi-issue-forge: this issue was already sent back once; execution has stopped for good.",
        "E21_MANUAL_ONLY": "mi-issue-forge: this issue was already sent back once; execution has stopped for good.",
        "E5_NEEDS_HUMAN": "mi-issue-forge: Pixi stopped in the {step} step and needs a person.",
        "E12_NEEDS_HUMAN": "mi-issue-forge: the review could not finish and needs a person.",
        "E19_NEEDS_COMMENT": "mi-issue-forge: I need a new comment before I continue.",
        "E21_NEEDS_COMMENT": "mi-issue-forge: I need a new comment before I send the pull request back.",
        "E21_HEAD_MOVED": "mi-issue-forge: the pull request changed after the review, so I did not send it back.",
        "E23_MANUAL_ONLY_BACK": "mi-issue-forge: pixi-manual-only stays on: tell me which way to go.",
        "E26_PIXI_IN_PR": "mi-issue-forge: Pixi was asked in the pull request too, so I stopped: two Pixis would work at once.",
        "E6_SWAP_NEEDS_COMMENT": "mi-issue-forge: I need a new comment before I start the step you chose.",
        "E6_SWAP_CHECK_FAILED": "mi-issue-forge: the step you chose cannot start yet.",
        "E13_NO_COMMIT": "mi-issue-forge: Pixi said the fix was done, but no new commit arrived, so I stopped.",
        "E7_GATE_NEEDS_HUMAN": "mi-issue-forge: the merge gate still fails after {tries} tries, so I stopped.",
        "REVIEW_METHOD_UNREADABLE": "mi-issue-forge: the review method file cannot be read, so I did not start the review.",
        "REPLY_FORMAT_UNREADABLE": "mi-issue-forge: the reply format file of the {step} step cannot be used, so I did not post the {step} prompt.",
        "E7_BRANCH_UPDATED": "mi-issue-forge: the pull request was behind {base}, so I updated its branch (update {count} of {limit}).",
        "E7_UPDATE_LIMIT": "mi-issue-forge: the pull request is still behind {base} after {limit} branch updates, so I stopped.",
        "E25_GITHUB_UPDATE_REFUSED": "mi-issue-forge: GitHub refused to update the branch of this pull request, so I stopped.",
        "E7_UPDATE_NEW_REVIEW": "mi-issue-forge: after the branch update I cannot vouch for the new head, so the review runs again.",
        "E15_THIRD_ERROR": "mi-issue-forge: Pixi's run failed {runs} times in the {step} step, so I stopped.",
        "E15_RUN_LIMIT": "mi-issue-forge: Pixi's run hit Porta's 24-hour limit in the {step} step, so I did not retry it.",
        "E15_TOO_MANY_ACTIVITIES": "mi-issue-forge: I could not find Pixi's reply in its {step} session.",
        "E15_PIXI_MOVED": "mi-issue-forge: Pixi changed the issue in a way only a person or mi-issue-forge may.",
        "E15_QUESTION": "mi-issue-forge: Pixi stopped with a question in the {step} step.",
        "E15_STOPPED": "mi-issue-forge: Pixi's run in the {step} step was stopped, so there is no reply to read.",
        "E15_TRUNCATED": "mi-issue-forge: Pixi's reply in the {step} step was too large, so I could not read it.",
        "E15_UNREADABLE": "mi-issue-forge: Pixi's reply in the {step} step was not in the expected format.",
        "E15_WRONG_STEP": "mi-issue-forge: Pixi's reply does not belong to the {step} step.",
        "E10_ROUNDS_SEND_BACK_LEFT": "mi-issue-forge: the fix rounds are used up.",
        "E11_MANUAL_ONLY": "mi-issue-forge: the send-back rounds are used up; execution has stopped for good.",
        "E8_NOT_MERGED": "mi-issue-forge: the review approved the pull request, but I did not merge it.",
        "E25_GITHUB_UNREADABLE": "mi-issue-forge: GitHub refuses to answer for this pull request, so I stopped.",
        "E25_GITHUB_UNAVAILABLE": "mi-issue-forge: GitHub has not answered for {minutes} minutes, so I stopped.",
        "E25_GITHUB_UNREADABLE_GATE": "mi-issue-forge: GitHub refuses to answer for this pull request, so I cannot see whether it was merged.",
        "SENT_BACK": "mi-issue-forge: sent back (+{extra} rounds, once per issue)",
        "E7_MERGED": "mi-issue-forge: merged {pr_url} ({method}, commit {sha}). All conditions held:",
    },
    "hu": {
        "E1_TYPE_LABEL": "mi-issue-forge: a végrehajtás nem indult el: az issue-ra pontosan egy típuscímke kell.",
        "E2_RESEARCH": "mi-issue-forge: a végrehajtás Research issue-t nem visz.",
        "E4_PR_CHECK": "mi-issue-forge: a Pixi válaszában szereplő pull request nem ment át az ellenőrzésen.",
        "E4_NO_PR": "mi-issue-forge: nem találtam pull requestet, amelyen dolgozni lehet.",
        "E24_PR_NOT_OPEN": "mi-issue-forge: a pull request már {state}, ezért nem írtam ki a(z) {step} promptot.",
        "E19_MANUAL_ONLY": "mi-issue-forge: ezt az issue-t már egyszer visszadobták; a végrehajtás végleg leállt.",
        "E21_MANUAL_ONLY": "mi-issue-forge: ezt az issue-t már egyszer visszadobták; a végrehajtás végleg leállt.",
        "E5_NEEDS_HUMAN": "mi-issue-forge: Pixi megállt a(z) {step} lépésben, ember kell.",
        "E12_NEEDS_HUMAN": "mi-issue-forge: a review nem tudott befejeződni, ember kell.",
        "E19_NEEDS_COMMENT": "mi-issue-forge: a folytatás előtt egy új kommentre van szükségem.",
        "E21_NEEDS_COMMENT": "mi-issue-forge: a pull request visszaküldése előtt egy új kommentre van szükségem.",
        "E21_HEAD_MOVED": "mi-issue-forge: a pull request a review után megváltozott, ezért nem küldtem vissza.",
        "E23_MANUAL_ONLY_BACK": "mi-issue-forge: a pixi-manual-only rajta marad: írd meg, melyik úton menjek.",
        "E26_PIXI_IN_PR": "mi-issue-forge: Pixit a pull requestben is megszólították, ezért megálltam: két Pixi dolgozna egyszerre.",
        "E6_SWAP_NEEDS_COMMENT": "mi-issue-forge: a választott lépés előtt egy új kommentre van szükségem.",
        "E6_SWAP_CHECK_FAILED": "mi-issue-forge: a választott lépés még nem indulhat.",
        "E13_NO_COMMIT": "mi-issue-forge: Pixi szerint kész a javítás, de nem jött új commit, ezért leálltam.",
        "E7_GATE_NEEDS_HUMAN": "mi-issue-forge: a merge-kapu {tries} próba után is elbukik, ezért leálltam.",
        "REVIEW_METHOD_UNREADABLE": "mi-issue-forge: a review módszerfájlja nem olvasható, ezért nem indítottam el a review-t.",
        "REPLY_FORMAT_UNREADABLE": "mi-issue-forge: a(z) {step} lépés válaszformátum-fájlja nem használható, ezért nem írtam ki a(z) {step} promptot.",
        "E7_BRANCH_UPDATED": "mi-issue-forge: a pull request le volt maradva a(z) {base} ághoz képest, ezért frissítettem az ágát (frissítés: {count}/{limit}).",
        "E7_UPDATE_LIMIT": "mi-issue-forge: a pull request {limit} ágfrissítés után is le van maradva a(z) {base} ághoz képest, ezért leálltam.",
        "E25_GITHUB_UPDATE_REFUSED": "mi-issue-forge: a GitHub nem engedte frissíteni ennek a pull requestnek az ágát, ezért leálltam.",
        "E7_UPDATE_NEW_REVIEW": "mi-issue-forge: az ágfrissítés után nem tudok kezeskedni az új headért, ezért a review újra lefut.",
        "E15_THIRD_ERROR": "mi-issue-forge: Pixi futása a(z) {step} lépésben {runs} alkalommal hibázott, ezért leálltam.",
        "E15_RUN_LIMIT": "mi-issue-forge: Pixi futása a(z) {step} lépésben elérte a Porta 24 órás korlátját, ezért nem próbáltam újra.",
        "E15_TOO_MANY_ACTIVITIES": "mi-issue-forge: nem találtam Pixi válaszát a(z) {step} lépés sessionjében.",
        "E15_PIXI_MOVED": "mi-issue-forge: Pixi olyat változtatott az issue-n, amit csak ember vagy a mi-issue-forge tehet.",
        "E15_QUESTION": "mi-issue-forge: Pixi a(z) {step} lépésben kérdéssel megállt.",
        "E15_STOPPED": "mi-issue-forge: Pixi futását a(z) {step} lépésben leállították, így nincs olvasható válasz.",
        "E15_TRUNCATED": "mi-issue-forge: Pixi válasza a(z) {step} lépésben túl nagy, ezért nem tudtam elolvasni.",
        "E15_UNREADABLE": "mi-issue-forge: Pixi válasza a(z) {step} lépésben nem a várt formátumú.",
        "E15_WRONG_STEP": "mi-issue-forge: Pixi válasza nem a(z) {step} lépéshez tartozik.",
        "E10_ROUNDS_SEND_BACK_LEFT": "mi-issue-forge: a javítási körök elfogytak.",
        "E11_MANUAL_ONLY": "mi-issue-forge: a visszadobás utáni körök is elfogytak; a végrehajtás végleg leállt.",
        "E8_NOT_MERGED": "mi-issue-forge: a review jóváhagyta a pull requestet, de nem merge-eltem.",
        "E25_GITHUB_UNREADABLE": "mi-issue-forge: a GitHub nem ad választ erre a pull requestre, ezért leálltam.",
        "E25_GITHUB_UNAVAILABLE": "mi-issue-forge: a GitHub {minutes} perce nem válaszol, ezért leálltam.",
        "E25_GITHUB_UNREADABLE_GATE": "mi-issue-forge: a GitHub nem ad választ erre a pull requestre, ezért nem látom, merge-elték-e.",
        "SENT_BACK": "mi-issue-forge: sent back (+{extra} rounds, once per issue)",
        "E7_MERGED": "mi-issue-forge: merge-eltem a(z) {pr_url} PR-t ({method}, commit {sha}). Minden feltétel teljesült:",
    },
    }
    assert {lang: {c: t.partition("\n")[0] for c, t in table.items()} for lang, table in ep.EXEC_TEXTS.items()} == pinned
    for lang, table in pinned.items():
        for code, line in table.items():
            want = "E19_MANUAL_ONLY" if code == "E21_MANUAL_ONLY" else code
            assert ep.exec_comment_code(render(code, lang)) == want, (lang, code)


# --- BER-985: the merge gate sends a conflict, a red CI and a missing quote back (D-64, D-49) ---------------------------

GATE_SENTENCES = (
    ("conflict", "fix", dict(pr="mi-bolt#526", base="main")),
    ("ci_red", "fix", dict(sha="8d41b6c", failed="CI: failure")),
    ("risk_quote_none", "pr_review", {}),
    ("risk_quote", "pr_review", dict(lines="`+ total = 0` (cart.ts)")),
    ("gate_no_commit", "fix", dict(sha="8d41b6c")),
)


@pytest.mark.rule("D-64", "D-49")
@pytest.mark.parametrize("lang", ["en", "hu"])
@pytest.mark.parametrize("code,kind,params", GATE_SENTENCES)
def test_gate_fix_first_codes_have_en_and_hu_and_read_back(code: str, kind: str, params: dict, lang: str) -> None:
    """Every merge-gate sentence exists in both languages, closes a prompt, and is read back from the posted prompt as its
    own code (a read-back of ``""`` would let the program lose the counter)."""
    assert code in ep.FIX_FIRST_CODES
    text = ep.fix_first_text(code, kind, lang, **params)
    assert text and "{" not in text and "\n" not in text
    assert not re.search(r"\bplan\b|\bterv\w*", text, re.IGNORECASE), text  # stage-2 prompt words (D-1)
    ctx = ctx_of(kind, fix_first=ep.FixFirst(2, 3, code, text))
    body = ep.exec_prompt_body(etexts(), kind, lang, ctx)
    for variant in (body, escape_markdown(body)):
        meta = ep.parse_exec_prompt(kind, variant)
        assert meta.fix_first == ep.FixFirst(2, 3, code, text)
        assert ep.gate_base(lang, meta.fix_first) == text


@pytest.mark.rule("D-64")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_the_gate_fix_texts_tell_pixi_to_write_no_f_line(lang: str) -> None:
    for code in ("conflict", "ci_red"):
        text = ep.fix_first_text(code, "fix", lang, pr="x#1", base="main", sha="abc1234", failed="CI: failure")
        assert ("no F entry in Fixes" in text) if lang == "en" else ("F-bejegyzés nélkül" in text)


@pytest.mark.rule("D-64")
@pytest.mark.parametrize("lang", ["en", "hu"])
@pytest.mark.parametrize("code,kind,params", [g for g in GATE_SENTENCES if g[0] in ep.GATE_CODES])
def test_combined_gate_paragraph_reads_back_as_the_gate_code(code: str, kind: str, params: dict, lang: str) -> None:
    """A retry keeps the gate sentence and adds " Also: <retry sentence>": the code read back is still the gate's, and the
    gate sentence is what ``gate_base`` gives back."""
    gate = ep.fix_first_text(code, kind, lang, **params)
    retry = ep.fix_first_text("format", kind, lang, problem=ep.ReplyProblem("missing", {"keyword": "CI"}))
    combined = gate + ep.ASSEMBLY_TEXT[lang]["fix_first_also"].format(text=retry)
    assert combined.startswith(gate) and combined.endswith(retry) and combined != gate
    body = ep.exec_prompt_body(etexts(), kind, lang, ctx_of(kind, fix_first=ep.FixFirst(3, 3, code, combined)))
    meta = ep.parse_exec_prompt(kind, body)
    assert (meta.fix_first.try_no, meta.fix_first.code, meta.fix_first.text) == (3, code, combined)
    assert ep.gate_base(lang, meta.fix_first) == gate
    # the plain retry sentence alone is still the format code
    plain = ep.exec_prompt_body(etexts(), kind, lang, ctx_of(kind, fix_first=ep.FixFirst(2, 3, "format", retry)))
    assert ep.parse_exec_prompt(kind, plain).fix_first.code == "format"


@pytest.mark.rule("D-64")
def test_gate_base_leaves_other_texts_alone() -> None:
    other = ep.FixFirst(2, 3, "format", ep.fix_first_text("format", "fix", "en", problem=ep.ReplyProblem("truncated", {})))
    assert ep.gate_base("en", other) == other.text
    odd = ep.FixFirst(2, 3, "conflict", "something nobody wrote")
    assert ep.gate_base("en", odd) == odd.text


@pytest.mark.rule("D-64")
def test_the_same_base_twice_in_the_conflict_sentence_is_one_text() -> None:
    """{base} occurs twice in the sentence; the read-back pattern must treat it as one value, not two."""
    text = ep.fix_first_text("conflict", "fix", "en", pr="mi-bolt#526", base="main")
    assert text.count("main") == 2
    wrong = text.replace("with main as your drill", "with develop as your drill")
    ctx = ctx_of("fix", fix_first=ep.FixFirst(2, 3, "conflict", wrong))
    meta = ep.parse_exec_prompt("fix", ep.exec_prompt_body(etexts(), "fix", "en", ctx))
    assert meta.fix_first.code == ""


E7_GATE_NEEDS_HUMAN_EN = (
    "mi-issue-forge: the merge gate still fails after 3 tries, so I stopped.\n"
    "\n"
    "What happened: the review approved https://github.com/mimukodik/mi-bolt/pull/526, but after 3 tries this merge condition still fails: head_and_mergeable: not mergeable (mergeable_state: dirty).\n"
    "\n"
    "What I did: I did not merge it and did not send it back to Pixi again; the issue is now pixi-needs-human.\n"
    "\n"
    "What you can do:\n"
    "- say in your comment what is needed, or fix the pull request yourself (bring its branch up to date, or make CI green); write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change and read the merge conditions again: if the cause is a conflict or a red CI, Pixi gets a fix with your comment; if you already fixed it yourself, I check the merge again; for a Risk basis the review runs again;\n"
    "- or remove pixi-execute to stop execution."
)
E7_GATE_NEEDS_HUMAN_HU = (
    "mi-issue-forge: a merge-kapu 3 próba után is elbukik, ezért leálltam.\n"
    "\n"
    "Mi történt: a review jóváhagyta ezt: https://github.com/mimukodik/mi-bolt/pull/526, de 3 próba után ez a merge-feltétel még mindig nem teljesül: head_and_mergeable: not mergeable (mergeable_state: dirty).\n"
    "\n"
    "Mit tettem: nem merge-eltem, és nem küldtem vissza újra Pixinek; az issue most pixi-needs-human.\n"
    "\n"
    "Mit tehetsz:\n"
    "- írd meg a kommentedben, mire van szükség, vagy javítsd a pull requestet magad (hozd naprakészre az ágát, vagy tedd zöldre a CI-t); írj egy új kommentet az issue-ra (ne Pixi szálába válaszolj), és a végén vedd le a pixi-needs-human címkét; 5 perccel az utolsó változtatásod után lépek, és újra beolvasom a merge-feltételeket: ha az ok konfliktus vagy piros CI, Pixi javítást kap a kommenteddel; ha te már javítottad, újra ellenőrzöm a merge-et; Risk basis esetén a review fut újra;\n"
    "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."
)


@pytest.mark.rule("D-64", "D-32", "D-37", "D-45")
@pytest.mark.parametrize("lang,want", [("en", E7_GATE_NEEDS_HUMAN_EN), ("hu", E7_GATE_NEEDS_HUMAN_HU)])
def test_e7_gate_needs_human_text_is_exact(lang: str, want: str) -> None:
    got = ep.exec_program_text(
        "E7_GATE_NEEDS_HUMAN", lang, tries=3, pr_url="https://github.com/mimukodik/mi-bolt/pull/526",
        failed="head_and_mergeable: not mergeable (mergeable_state: dirty)",
    )
    assert got == want
    assert ep.exec_comment_code(got) == "E7_GATE_NEEDS_HUMAN"  # the stop is read back from its first line


# --- BER-985 U2: the stage-2 prompts check the description against the code (D-66..D-70, D-76, Q18, Q19) ----------


def prompt_text(stem: str, lang: str) -> str:
    """The data file of a stage-2 prompt ("implement", "code-review" or "fix")."""
    return etexts().files[f"execute/{stem}.{lang}.md"]


def reply_file(step: str, lang: str) -> str:
    """The reply format file of a step in the prompts repository (the fixture copy): the formats are not in the prompts."""
    return (FIXTURES / "templates" / lang / f"reply-{step}.md").read_text(encoding="utf-8")


def line_of(text: str, start: str) -> str:
    lines = [line for line in text.split("\n") if line.startswith(start)]
    assert len(lines) == 1, start
    return lines[0]


STEP1 = {
    "en": (
        "check the description against the code", "is a hypothesis", "trace everything your change rests on yourself",
        "along the path the test or the user actually takes", "If your trace differs only in a fact",
        "the goal and the Scope stay the same", "work by the code",
        "name every difference in the pull request's description and in your reply, above its last lines",
        "If it changes the Scope or the root cause", "don't improvise: change nothing, and reply Needs human.",
    ),
    "hu": (
        "vesd össze a leírást a kóddal", "az feltételezés", "mindent, amire a változtatásod épül, magad kövess végig",
        "azon az úton, amelyet a teszt vagy a felhasználó ténylegesen bejár", "Ha a követésed csak egy tényben tér el",
        "a cél és a Hatókör ugyanaz marad", "a kód szerint dolgozz",
        "minden eltérést nevezz meg a pull request leírásában és a válaszodban, az utolsó sorai fölött",
        "Ha a Hatókört vagy a kiváltó okot változtatja meg", "ne rögtönözz: semmit ne változtass, és Needs human választ adj.",
    ),
}


@pytest.mark.rule("D-66")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_implement_step1_has_both_deviation_kinds(lang: str) -> None:
    """A wrong fact (a function name, a line) is worked by the code and reported; a changed Scope or root cause stops
    the work with Needs human. Losing either half makes a typo stop the work, or builds a changed Scope."""
    step1 = line_of(prompt_text("implement", lang), "1. ")
    for part in STEP1[lang]:
        assert part in step1, part
    assert step1.index(STEP1[lang][4]) < step1.index(STEP1[lang][8])  # the fact case first, then the stop case


@pytest.mark.rule("D-66")
@pytest.mark.parametrize("report", [
    "The description names loadPlan, but the code runs loadPlanLegacy; I worked by the code.",
    "Differences from the description:\n- Foo.ts:12 is Foo.ts:19 now\n- the function is bar(), not baz()",
])
def test_implement_reply_with_deviation_prose_parses(report: str) -> None:
    """Step 1 asks for the differences in the reply, above its last lines: the reader takes the format from the
    PR: line, so the report above it cannot make the reply unreadable (E15)."""
    reply = ep.parse_implement_reply(
        report + "\n\nPR: https://github.com/mimukodik/mi-bolt/pull/431\nPreview: https://p.example/431\n"
    )
    assert (reply.status, reply.pr_url, reply.preview, reply.problem) == (
        "ok", "https://github.com/mimukodik/mi-bolt/pull/431", "https://p.example/431", None)
    none = ep.parse_implement_reply(report + "\n\nPR: https://github.com/mimukodik/mi-bolt/pull/431\nPreview: None: no preview\n")
    assert (none.status, none.preview_note) == ("ok", "no preview")


@pytest.mark.rule("D-66", "D-67")
@pytest.mark.parametrize(("lang", "judge", "claim", "trace"), [
    ("en", "and you judge it by the code, the issue, the pull request, the running app and the findings below",
     "What it says about the code is a claim to check, not a fact: where the description and the code disagree, "
     "the code decides, and the difference is a finding.",
     "for a Trace, follow the named path in the code yourself and quote file:line for every step of it"),
    ("hu", "és a kód, az issue, a pull request, a futó alkalmazás és a lenti hibák alapján ítélsz",
     "Amit a kódról állít, az ellenőrizendő állítás, nem tény: ahol a leírás és a kód ellentmond, a kód dönt, és az "
     "eltérés hiba.",
     "Követésnél a megnevezett utat magad kövesd végig a kódban, és minden lépéséhez idézz fájl:sort"),
])
def test_code_review_code_wins_and_traces(lang: str, judge: str, claim: str, trace: str) -> None:
    text = prompt_text("code-review", lang)
    assert judge in line_of(text, "Review pull request" if lang == "en" else "Nézd át")
    contract = line_of(text, "The issue's description is the contract" if lang == "en" else "Az issue leírása a szerződés")
    assert claim in contract
    assert trace in line_of(text, "- Acceptance:" if lang == "en" else "- Elfogadás:")


@pytest.mark.rule("D-67", "D-68")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_implement_step4_trace_and_no_runtime_effect(lang: str) -> None:
    """Step 4 verifies a Trace by following the path, proves a comment-only change with a command instead of the
    preview, and no longer has two sentences that start with "Otherwise"."""
    step4 = line_of(prompt_text("implement", lang), "4. ")
    en = lang == "en"
    for part in (
        "for a Trace, follow the named path in the code yourself and quote file:line for every step of it" if en
        else "Követésnél a megnevezett utat magad kövesd végig a kódban, és minden lépéséhez idézz fájl:sort",
        "If the change has no runtime effect (only comments or docs), skip the preview and the browser" if en
        else "Ha a változásnak nincs futási hatása (csak komment vagy doksi), a preview és a böngésző elmarad",
        "show the command whose output proves it" if en else "mutasd meg azt a parancsot, amelynek a kimenete bizonyítja",
        "take the temporary logging out before you push" if en else "az ideiglenes naplózást pusholás előtt vedd ki",
        "For a change that is neither, show that the app starts" if en else "Ha a változás egyik sem, mutasd meg, hogy az alkalmazás elindul",
    ):
        assert part in step4, part
    assert ("Otherwise" if en else "Egyébként") not in step4
    ready = line_of(reply_file("implement", lang), "If the pull request is ready for review" if en else "Ha a pull request reviewra kész")
    assert ("verified as step 4 of the prompt says" if en else "a prompt 4. lépése szerint ellenőrizve") in ready
    assert ("on the running app" if en else "a futó alkalmazáson") not in ready


@pytest.mark.rule("D-68", "D-67")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_code_review_acceptance_and_approve_without_app_for_comment_only(lang: str) -> None:
    """Q18: the reviewer decides from the diff whether the change has a runtime effect; a comment-only diff is proved
    by a command and approved without the running app."""
    text = prompt_text("code-review", lang)
    en = lang == "en"
    acceptance = line_of(text, "- Acceptance:" if en else "- Elfogadás:")
    approve = line_of(text, "- Approve:")
    for part in (
        "Decide from the diff yourself whether the change has a runtime effect" if en
        else "A diffből magad döntsd el, van-e a változásnak futási hatása",
        "prove every changed claim with a command you run and its output, without the running app" if en
        else "minden megváltozott állítást egy általad futtatott parancs kimenetével bizonyíts, futó alkalmazás nélkül",
        "otherwise check on the running app" if en else "minden más esetben a futó alkalmazáson ellenőrizz",
    ):
        assert part in acceptance, part
    assert "{{verify_on}}" in acceptance
    assert ("on the running app, unless the diff changes only comments or docs" if en
            else "a futó alkalmazáson, kivéve ha a diff csak kommentet vagy doksit változtat") in approve
    assert ("as the Acceptance check above says" if en else "ahogy a fenti Elfogadás pont mondja") in approve


@pytest.mark.rule("D-68")
@pytest.mark.parametrize(("lang", "effort"), [
    ("en", "- Code (run this subagent at high reasoning effort): start from the diff and the code. Read the whole diff against the base branch as the method says"),
    ("hu", "- Kód (ezt a subagentet magas reasoning efforttal futtasd): a diffből és a kódból indulj. Olvasd végig a teljes diffet az alapághoz képest, ahogy a módszer mondja"),
])
def test_code_review_code_subagent_runs_high(lang: str, effort: str) -> None:
    code = line_of(prompt_text("code-review", lang), "- Code" if lang == "en" else "- Kód")
    assert code.startswith(effort)
    assert ("from the test to the code it runs" if lang == "en" else "a teszttől a kódig, amelyet futtatnak") in code
    assert ("must be true to the code" if lang == "en" else "igaznak kell lennie a kódra") in code
    assert ("CI is green on the last commit" if lang == "en" else "a CI zöld az utolsó commiton") in code  # D-11 stays


@pytest.mark.rule("D-69")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_code_review_false_comment_is_blocking_with_quote(lang: str) -> None:
    """A comment, doc or message that points the reader to the wrong place or behavior is blocking; loose wording is
    not; a blocking finding quotes the code line (or the failing command and its output); a false Translation-only
    is blocking."""
    en = lang == "en"
    definition = line_of(prompt_text("code-review", lang), "A finding is blocking" if en else "Egy hiba blokkoló")
    for part in (
        "states something untrue about the code is blocking when it sends the reader to the wrong place or the wrong behavior" if en
        else "nem igazat állít a kódról, blokkoló, ha rossz helyre vagy rossz működéshez vezeti az olvasót",
        "loose wording that misleads no one is non-blocking" if en else "a laza, de senkit félre nem vezető megfogalmazás nem blokkoló",
        "quotes in its Evidence the code line it rests on, as file:line `code`" if en
        else "Evidence mezője idézi azt a kódsort, amelyre épül, fájl:sor `kód` alakban",
        "the command and its output; without that it is not blocking" if en else "a parancsot és a kimenetét; enélkül nem blokkoló",
        'A "Translation-only": "yes: …" in the implement or fix reply that is not true is blocking.' if en
        else 'nem igaz "Translation-only": "yes: …" értéke blokkoló.',
    ):
        assert part in definition, part
    assert definition.index("Every other finding is non-blocking." if en else "Minden más hiba nem blokkoló.") > definition.index("Translation-only")
    assert "{{new_findings_rule}}" in definition
    fmt = line_of(reply_file("code-review", lang), '  "New findings":')
    assert ("the quoted code line as file:line `code`" if en else "az idézett kódsor fájl:sor `kód` alakban") in fmt


@pytest.mark.rule("D-70")
@pytest.mark.parametrize(("lang", "line", "other"), [
    ("en", "Read {{review_method}} first: it is the method of this review; "
           "the Acceptance, Code, Previous findings and Security subagents below follow it, the Risk and Needs a person subagents do not.{{review_guide}}",
     "hu/code-review.md"),
    ("hu", "Először olvasd el a {{review_method}} fájlt: ez ennek a reviewnak a "
           "módszere; a lenti Elfogadás, Kód, Korábbi hibák és Biztonság subagent ezt követi, a Kockázat és az Ember kell subagent nem.{{review_guide}}",
     "en/code-review.md"),
])
def test_code_review_reads_the_method_file_first(lang: str, line: str, other: str) -> None:
    """One paragraph between the request and the contract names the method file of the prompt's own language."""
    text = prompt_text("code-review", lang)
    assert text.count(line) == 1 and other not in text
    paragraphs = text.split("\n\n")
    i = paragraphs.index(line)
    assert paragraphs[i - 1] == "{{human_request}}" and paragraphs[i + 1].startswith(
        "The issue's description is the contract" if lang == "en" else "Az issue leírása a szerződés")
    # the same sentence is in every posted review, with and without a request
    for requests in ((), (ep.Request("Ada", "2026-10-21", "please look at the cache"),)):
        body = ep.exec_prompt_body(etexts(), "pr_review", lang, review_ctx(requests=requests))
        # D-96: {{review_guide}} is empty for a repository that is not on the list
        assert line.replace("{{review_method}}", f"~/github/mimukodik/mi-issue-forge-prompts/{lang}/code-review.md").replace(
            "{{review_guide}}", ""
        ) in body
        assert other not in body


# BER-985 D-85, D-86, D-89 (owner 2026-10-21, "Legyen, most épül"): the second classifier, the security pass, code-first reading.
SUBAGENT_STARTS = {
    "en": ("- Acceptance:", "- Code (", "- Previous findings:", "- Risk:", "- Needs a person:", "- Security ("),
    "hu": ("- Elfogadás:", "- Kód (", "- Korábbi hibák:", "- Kockázat:", "- Ember kell:", "- Biztonság ("),
}


@pytest.mark.rule("D-85", "D-86")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_review_prompt_names_six_subagents_in_order(lang: str) -> None:
    """The Needs a person subagent is the 5th and the Security subagent the 6th, after Risk (the owner's numbering)."""
    text = prompt_text("code-review", lang)
    lines = text.split("\n")
    found = [i for start in SUBAGENT_STARTS[lang] for i, line in enumerate(lines) if line.startswith(start)]
    assert len(found) == 6 and found == sorted(found)
    assert found == list(range(found[0], found[0] + 6))  # one bullet each, in a row


@pytest.mark.rule("D-85")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_needs_a_person_subagent_sees_only_the_diff(lang: str) -> None:
    en = lang == "en"
    bullet = line_of(prompt_text("code-review", lang), "- Needs a person:" if en else "- Ember kell:")
    for part in (
        "sees only the diff against the base branch, nothing else, not even the Risk subagent's decision" if en
        else "csak a diffet látja az alapághoz képest, mást nem, a Kockázat subagent döntését sem",
        "even where the Risk rules above would call it LOW" if en else "akkor is, ha a fenti Kockázat-szabályok szerint LOW volna",
        "first quotes the one diff line its decision rests on most" if en
        else "Előbb idézi a diff azt az egy sorát, amelyre a döntése leginkább épül",
        "yes if it needs a person, and whenever it is unsure; no otherwise" if en
        else "yes (kell ember), ha kell, és minden olyan esetben, amikor bizonytalan; egyébként no (nem kell)",
    ):
        assert part in bullet, part


@pytest.mark.rule("D-86")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_security_subagent_is_high_effort_and_blocking(lang: str) -> None:
    en = lang == "en"
    bullet = line_of(prompt_text("code-review", lang), "- Security (" if en else "- Biztonság (")
    for part in (
        "run this subagent at high reasoning effort" if en else "ezt a subagentet magas reasoning efforttal futtasd",
        "permissions and authentication, secrets, input handling and injection, data exposure, and whether a limit, check or guard can be bypassed"
        if en else "jogosultság és hitelesítés, titkok, bemenetkezelés és injekció, adatszivárgás, és hogy megkerülhető-e egy korlát, ellenőrzés vagy védelem",
        "a blocking finding like any other, with the code line it rests on quoted in its Evidence" if en
        else "ugyanúgy blokkoló hiba, mint a többi: az Evidence mezője idézi azt a kódsort, amelyre épül",
    ):
        assert part in bullet, part


@pytest.mark.rule("D-89")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_code_subagent_reads_the_code_before_the_description(lang: str) -> None:
    en = lang == "en"
    code = line_of(prompt_text("code-review", lang), "- Code (" if en else "- Kód (")
    own, scope, last = (
        ("write down your own findings first", "only then read the issue's Scope", "Pixi's implement and fix replies on this issue last")
        if en else ("előbb írd le az általad talált hibákat", "csak utána olvasd el az issue Hatókörét", "a végén olvasd el, csak összevetésre")
    )
    assert code.index(own) < code.index(scope) < code.index(last)
    assert ("start from the diff and the code" if en else "a diffből és a kódból indulj") in code


@pytest.mark.rule("D-85")
def test_needs_a_person_keyword_is_english_in_both_languages() -> None:
    """The program reads the keyword and its values, so they stay English; the Hungarian prompt explains them."""
    for lang, why in (("en", "<why this change does or does not need a person>"),
                      ("hu", "<miért kell vagy nem kell ehhez a változáshoz ember>")):
        text = reply_file("code-review", lang)
        quote = "<quoted diff line>" if lang == "en" else "<idézett diff-sor>"
        assert line_of(text, '  "Needs a person":') == (
            f'  "Needs a person": "<yes | no> — `{quote}` (<{"file" if lang == "en" else "fájl"}>) — {why}",'
        )
    hu = prompt_text("code-review", "hu")
    assert "yes (kell ember)" in hu and "no (nem kell)" in hu
    assert "kulcsok és az értékek angolul maradnak" in reply_file("code-review", "hu")


@pytest.mark.rule("D-70", "D-6")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_code_review_never_asks_the_reviewer_to_fix(lang: str) -> None:
    """The reviewer judges and reports; a separate fix step changes the code. The method line must not turn it
    into a fixer."""
    text = prompt_text("code-review", lang)
    head = line_of(text, "Review pull request" if lang == "en" else "Nézd át")
    assert ("Don't change code and don't push" if lang == "en" else "Ne változtass kódot, és ne pusholj") in head
    method = next(p for p in text.split("\n\n") if "{{review_method}}" in p)
    assert not re.search(r"\b(fix|push|commit|change the code)\b|javíts|pusholj|commitolj", method, re.IGNORECASE)


@pytest.mark.rule("D-69", "D-70")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_rule_later_reports_every_finding(lang: str) -> None:
    """Q19: from the second review on, a non-blocking finding is reported too; only a blocking one starts a round."""
    later = ep.ASSEMBLY_TEXT[lang]["rule_later"]
    assert later == {
        "en": "This is not the first review: report every new finding, as blocking or non-blocking; "
              "only a blocking finding starts a new round.",
        "hu": "Ez nem az első review: minden új hibát jelezz, blokkolóként vagy nem blokkolóként; "
              "új kört csak a blokkoló indít.",
    }[lang]
    body = ep.exec_prompt_body(etexts(), "pr_review", lang, review_ctx(round=2, previous_findings=(
        ep.PrevFinding(ep.Finding(1, "blocking", "a.py:1", "bad", "e"), "Fixed", "done"),), next_finding=2))
    assert later in body and ep.ASSEMBLY_TEXT[lang]["rule_first"] not in body
    assert "only if it is blocking" not in body and "csak akkor jelezz" not in body


@pytest.mark.rule("D-69")
def test_parse_review_finding_with_quoted_code_evidence() -> None:
    """A blocking finding's Evidence quotes the code in backticks: the line still parses, quotes included."""
    evidence = "src/cache.ts:42 `return cache.get(key) ?? fallback` — the function named in the comment is `load`, not `fetch`"
    body = (
        "Verdict: Changes requested\nRisk: LOW\nRisk basis:\n- `return 1` (src/a.ts) — small\nNeeds a person: no — `return 1` (src/a.ts) — a small edit\nPrevious findings:\n- None\n"
        f"New findings:\n- F1 [blocking] src/cache.ts:42 — the comment names the wrong function — Evidence: {evidence}\n"
        "Blocked by: None\n"
    )
    reply = ep.parse_review_reply(body)
    assert reply.status == "ok" and reply.verdict == "Changes requested"
    assert reply.new_findings[0].evidence == evidence and reply.new_findings[0].severity == "blocking"
    # the same finding written back into a fix prompt keeps its backticks
    assert evidence in ep.finding_line(reply.new_findings[0])


@pytest.mark.rule("D-76")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_translation_only_prompt_lines(lang: str) -> None:
    """The three reply format files name the Translation-only line in English in both languages; the implement and fix
    replies say yes only with the project's own check, its command and its output; the review confirms only after
    running that check itself. The format files name no project, file type or tool. The prompts hold none of it: they
    name the file, and the Preview rule of implement and fix is the last placeholder."""
    en = lang == "en"
    implement, fix, review = (reply_file(s, lang) for s in ("implement", "fix", "code-review"))
    pixi_format = '  "Translation-only": "<yes: <the check\'s command> → <its output> | no>"' if en \
        else '  "Translation-only": "<yes: <az ellenőrzés parancsa> → <a kimenete> | no>"'
    for text in (implement, fix):
        lines = text.split("\n")
        i = next(i for i, line in enumerate(lines) if line == pixi_format)
        assert lines[i - 1].startswith('  "') and lines[i + 1] == "}"
        paragraph = next(p for p in text.split("\n\n") if p.startswith("In Translation-only" if en else "A Translation-only értékébe"))
        assert ("write yes only if every changed file of the pull request" if en else "yes csak akkor kerül, ha a pull request minden megváltozott fájljában") in paragraph
        assert ("the project's own check" if en else "a projekt saját ellenőrzésének parancsa") in paragraph
        assert paragraph.endswith("write no." if en else "no.")
        assert text.index(paragraph) < text.index(pixi_format)
    assert ("after your fix" if en else "a javításod után is") in fix
    last = review.rstrip("\n").split("\n")[-4:-2]
    assert last == [
        '  "Blocked by": "<with Needs human, what stops the review; otherwise None>",' if en
        else '  "Blocked by": "<Needs human esetén: mi akadályozza a reviewt; egyébként None>",',
        '  "Translation-only": "<confirmed | not confirmed>"',
    ]
    confirmed = next(p for p in review.split("\n\n") if p.startswith("Translation-only: "))
    assert ("write confirmed only if" if en else "confirmed csak akkor, ha") in confirmed
    assert ("you ran the project's own key and placeholder check yourself and it passed" if en
            else "a projekt saját kulcs- és helyőrző-ellenőrzését magad futtattad, és átment") in confirmed
    # no project knowledge (owner principle): no file type, folder or tool of any project in the Translation-only text
    for text in (implement, fix, review):
        mine = [p for p in text.split("\n\n") if "Translation-only" in p]
        assert len(mine) >= 2
        assert not re.search(r"i18n|locale|catalog|\.json|\.ts\b|hu-HU|pnpm|npm|yarn|gettext", "\n".join(mine), re.IGNORECASE)
    for stem in ("implement", "fix", "code-review"):  # the prompts themselves no longer carry the line
        assert "Translation-only" not in prompt_text(stem, lang).replace('"Translation-only": "yes: …"', "")
    for stem in ("implement", "fix"):
        assert prompt_text(stem, lang).rstrip("\n").endswith("{{preview_rule}}")


# --- BER-985 U2: the Translation-only line of the three replies (D-76) -------------------------------------------

PR_LINES = "PR: https://github.com/mimukodik/mi-bolt/pull/431\nPreview: https://p.example/431\n"
FIX_LINES = "Fixes:\n- F1: Fixed — wrapped the label\nCI: green\nPreview: https://p.example/431\n"
REVIEW_LINES = (
    "Verdict: Approve\nRisk: LOW\nRisk basis:\n- `return 1` (src/a.ts) — small\nNeeds a person: no — `return 1` (src/a.ts) — a small edit\nPrevious findings:\n- None\n"
    "New findings:\n- None\nBlocked by: None\n"
)
CHECK = "Translation-only: yes: pnpm test catalog-parity → 2 passed"


@pytest.mark.rule("D-76")
def test_translation_only_lines_parse() -> None:
    """The line is optional (a reply to a prompt posted before it existed is still readable and reads as no claim); when it
    is there it is the line right after Preview: (Blocked by: for a review), once, and well formed. A yes without the
    check's command and output is no claim but a format error."""
    impl, fix = ep.parse_implement_reply, lambda b: ep.parse_fix_reply(b, expected_ids=frozenset({1}))
    for parse, base in ((impl, PR_LINES), (fix, FIX_LINES)):
        old = parse(base)
        assert (old.status, old.translation_only, old.translation_evidence) == ("ok", None, None)  # a reply of an old prompt
        yes = parse(base + CHECK + "\n")
        assert (yes.status, yes.translation_only, yes.translation_evidence) == ("ok", "yes", "pnpm test catalog-parity → 2 passed")
        no = parse(base + "Translation-only: no\n")
        assert (no.status, no.translation_only, no.translation_evidence) == ("ok", "no", None)
        assert parse(base + "Translation-only:no  \n").translation_only == "no"  # spaces around the value do not matter
        for bad in ("Translation-only: yes", "Translation-only: yes:", "Translation-only: Yes: x → y", "Translation-only: maybe",
                    "Translation-only: confirmed", "Translation-only:"):
            r = parse(base + bad + "\n")
            assert (r.status, r.problem.code, r.problem.params) == ("unreadable", "bad_line", {"line": bad}), bad
        twice = parse(base + CHECK + "\nTranslation-only: no\n")
        assert (twice.status, twice.problem.code, twice.problem.params) == ("unreadable", "twice", {"keyword": "Translation-only"})
    # the line stands right after Preview: before the first keyword, or after a stray line it is out of order
    before = impl(CHECK + "\n" + PR_LINES)
    assert (before.status, before.problem.code) == ("unreadable", "order")
    stray = fix(FIX_LINES + "Thanks!\n" + CHECK + "\n")
    assert (stray.status, stray.problem.code) == ("unreadable", "order")
    # a Needs human reply is not a claim, whatever the line
    nh = impl("Needs human: no access to the repository\n")
    assert (nh.status, nh.needs_human, nh.translation_only) == ("ok", "no access to the repository", None)
    # the line never decides which step a reply belongs to: a review reply in an implement step is still wrong_step
    wrong = impl(REVIEW_LINES + "Translation-only: confirmed\n")
    assert (wrong.status, wrong.problem.code) == ("wrong_step", "wrong_step")
    # review: confirmed | not confirmed, the line right after Blocked by:
    review = ep.parse_review_reply
    assert review(REVIEW_LINES).translation_only is None and review(REVIEW_LINES).status == "ok"
    for value in ("confirmed", "not confirmed"):
        r = review(REVIEW_LINES + f"Translation-only: {value}\n")
        assert (r.status, r.translation_only, r.blocked_by) == ("ok", value, "None")
    for bad in ("Translation-only: yes", "Translation-only: Confirmed", "Translation-only: confirmed: pnpm test"):
        r = review(REVIEW_LINES + bad + "\n")
        assert (r.status, r.problem.code, r.problem.params) == ("unreadable", "bad_line", {"line": bad}), bad
    r = review(REVIEW_LINES + "Translation-only: confirmed\nTranslation-only: not confirmed\n")
    assert (r.status, r.problem.code) == ("unreadable", "twice")
    r = review(REVIEW_LINES.replace("Blocked by: None\n", "") + "Translation-only: confirmed\nBlocked by: None\n")
    assert (r.status, r.problem.code) == ("unreadable", "order")
    r = review(REVIEW_LINES + "A note.\nTranslation-only: confirmed\n")
    assert (r.status, r.problem.code) == ("unreadable", "order")
    # a Translation-only line in the middle of the review (before Risk basis) is out of order too
    r = review(REVIEW_LINES.replace("Risk basis:", "Translation-only: confirmed\nRisk basis:"))
    assert (r.status, r.problem.code) == ("unreadable", "order")


# --- BER-985 D-90: the texts of the program's own merge queue ------------------------------------------------------------------

QUEUE_PARAMS = {
    "E7_BRANCH_UPDATED": dict(base="main", count=2, limit=3, pr_url="https://github.com/mimukodik/mi-bolt/pull/526", behind="3 commits", from_sha="a" * 40),
    "E7_UPDATE_LIMIT": dict(base="main", limit=3, pr_url="https://github.com/mimukodik/mi-bolt/pull/526", behind="2 commits"),
    "E25_GITHUB_UPDATE_REFUSED": dict(
        base="main", pr_url="https://github.com/mimukodik/mi-bolt/pull/526", behind="2 commits", owner="mimukodik", repo="mi-bolt",
        number=526, answer="HTTP 403: Resource not accessible by personal access token",
    ),
    "E7_UPDATE_NEW_REVIEW": dict(
        base="main", pr_url="https://github.com/mimukodik/mi-bolt/pull/526", reviewed="3f9c2a7", head="ddddddd",
        why="it changes `src/x.ts` differently from what main gained",
    ),
}


@pytest.mark.rule("D-90", "E7", "E25", "D-16")
def test_the_queue_texts_are_exact_in_english() -> None:
    got = {code: ep.exec_program_text(code, "en", **params) for code, params in QUEUE_PARAMS.items()}
    assert got["E7_BRANCH_UPDATED"] == (
        "mi-issue-forge: the pull request was behind main, so I updated its branch (update 2 of 3).\n"
        "\n"
        "What happened: the review approved https://github.com/mimukodik/mi-bolt/pull/526 and every merge condition held, but the branch was 3 commits behind main.\n"
        "\n"
        f"What I did: I asked GitHub to merge main into the branch (update-branch, from commit `{'a' * 40}`). CI now runs again on the new head. When it is green and the branch is no longer behind, I merge it. The approval stays only if the new head adds nothing but what main gained; otherwise the review runs again.\n"
        "\n"
        "What you can do:\n"
        "- nothing: this is a normal step;\n"
        "- or remove pixi-execute to stop execution."
    )
    assert got["E7_UPDATE_LIMIT"] == (
        "mi-issue-forge: the pull request is still behind main after 3 branch updates, so I stopped.\n"
        "\n"
        "What happened: the review approved https://github.com/mimukodik/mi-bolt/pull/526 and every merge condition held. I updated its branch 3 times, but each time main moved on before I could merge; the branch is now 2 commits behind main.\n"
        "\n"
        "What I did: I did not merge it and did not update the branch again; the issue is now pixi-needs-human.\n"
        "\n"
        "What you can do:\n"
        "- wait until main is quieter, or bring the branch up to date yourself; write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change and read the merge conditions again: if the branch is still behind, I update it again, up to 3 more times; if someone changed the branch in another way, the review runs again first;\n"
        "- or remove pixi-execute to stop execution."
    )
    assert got["E25_GITHUB_UPDATE_REFUSED"] == (
        "mi-issue-forge: GitHub refused to update the branch of this pull request, so I stopped.\n"
        "\n"
        "What happened: the review approved https://github.com/mimukodik/mi-bolt/pull/526 and every merge condition held, but the branch was 2 commits behind main. When I asked GitHub to update the branch (PUT /repos/mimukodik/mi-bolt/pulls/526/update-branch), it answered HTTP 403: Resource not accessible by personal access token. Likely cause: the GitHub token, or the proxy in front of it, lacks the right to update a pull request's branch: the token needs Pull requests: Read and write for mi-bolt, and the proxy must let PUT …/pulls/526/update-branch through.\n"
        "\n"
        "What I did: I did not update or merge it; the issue is now pixi-needs-human.\n"
        "\n"
        "What you can do:\n"
        "- give the GitHub token (GH_PAT_AGENT_REPOS) Pull requests: Read and write for mi-bolt and allow PUT …/pulls/…/update-branch in the proxy, or update the branch yourself; write a new comment on this issue (not a reply in Pixi's thread), then remove pixi-needs-human last; I act 5 minutes after your last change and read the merge conditions again;\n"
        "- or remove pixi-execute to stop execution."
    )
    assert got["E7_UPDATE_NEW_REVIEW"] == (
        "mi-issue-forge: after the branch update I cannot vouch for the new head, so the review runs again.\n"
        "\n"
        "What happened: the review approved https://github.com/mimukodik/mi-bolt/pull/526 at commit 3f9c2a7. After I updated the branch, its head is ddddddd, and I cannot show that it adds nothing but what main gained: it changes `src/x.ts` differently from what main gained.\n"
        "\n"
        "What I did: I started a new review of the new head; I merge only after a review approves it.\n"
        "\n"
        "What you can do:\n"
        "- nothing: the new review runs by itself;\n"
        "- or remove pixi-execute to stop execution."
    )
    for code, text in got.items():
        assert ep.exec_comment_code(text) == code and "@" not in text


@pytest.mark.rule("D-90", "E7", "E25", "D-16")
def test_the_queue_texts_are_exact_in_hungarian() -> None:
    got = {code: ep.exec_program_text(code, "hu", **params) for code, params in QUEUE_PARAMS.items()}
    assert got["E7_BRANCH_UPDATED"].split("\n\n")[0] == "mi-issue-forge: a pull request le volt maradva a(z) main ághoz képest, ezért frissítettem az ágát (frissítés: 2/3)."
    assert got["E7_BRANCH_UPDATED"].split("\n\n")[1] == (
        "Mi történt: a review jóváhagyta ezt: https://github.com/mimukodik/mi-bolt/pull/526, és minden merge-feltétel teljesült, de az ág 3 commits lemaradásban volt a(z) main ághoz képest."
    )
    assert f"(update-branch, a(z) `{'a' * 40}` commitból)" in got["E7_BRANCH_UPDATED"]
    assert got["E7_UPDATE_LIMIT"].split("\n\n")[0] == "mi-issue-forge: a pull request 3 ágfrissítés után is le van maradva a(z) main ághoz képest, ezért leálltam."
    assert "legfeljebb még 3-szor" in got["E7_UPDATE_LIMIT"] and "ha valaki másképp módosította az ágat, előbb a review fut újra" in got["E7_UPDATE_LIMIT"]
    refused = got["E25_GITHUB_UPDATE_REFUSED"]
    assert refused.split("\n\n")[0] == "mi-issue-forge: a GitHub nem engedte frissíteni ennek a pull requestnek az ágát, ezért leálltam."
    assert "(PUT /repos/mimukodik/mi-bolt/pulls/526/update-branch), ezt válaszolta: HTTP 403: Resource not accessible by personal access token." in refused
    assert "a tokennek Pull requests: Read and write jog kell a(z) mi-bolt repóhoz" in refused
    assert "engedd át a proxyban a PUT …/pulls/…/update-branch hívást" in refused
    review = got["E7_UPDATE_NEW_REVIEW"]
    assert review.split("\n\n")[0] == "mi-issue-forge: az ágfrissítés után nem tudok kezeskedni az új headért, ezért a review újra lefut."
    assert "a(z) 3f9c2a7 commitnál. Az ágfrissítés után a head ddddddd" in review
    for code, text in got.items():
        assert ep.exec_comment_code(text) == code and "@" not in text
        assert text.split("\n\n")[-1].splitlines()[-1] == "- vagy vedd le a pixi-execute címkét, és a végrehajtás leáll."


@pytest.mark.rule("D-90", "E7")
def test_the_queue_texts_have_the_same_slots_and_unique_first_lines() -> None:
    for code in QUEUE_PARAMS:
        assert fields(ep.EXEC_TEXTS["en"][code]) == fields(ep.EXEC_TEXTS["hu"][code]) == set(QUEUE_PARAMS[code]), code
    for lang in ("en", "hu"):
        mine = [ep.EXEC_FIRST_LINES[lang][code] for code in QUEUE_PARAMS]
        others = {line for code, line in ep.EXEC_FIRST_LINES[lang].items() if code not in QUEUE_PARAMS}
        assert len(set(mine)) == len(QUEUE_PARAMS) and not set(mine) & others, lang


# --- BER-985 task #124 (owner 2026-10-21 19:5x Budapest, "Egy beállításból"): the owner comes from GITHUB_OWNER only ---


@pytest.mark.rule("D-70")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_the_review_prompt_names_the_method_file_of_the_configured_owner(lang: str) -> None:
    ctx = review_ctx(pr_url="https://github.com/example-org/some-repo/pull/7", preview=None, github_owner="example-org")
    body = ep.exec_prompt_body(etexts(), "pr_review", lang, ctx)
    assert f"~/github/example-org/mi-issue-forge-prompts/{lang}/code-review.md" in body
    assert "mimukodik" not in body
    # the same context with the shipped owner reads as before (the goldens hold it byte for byte)
    shipped = ep.exec_prompt_body(etexts(), "pr_review", lang, dataclasses.replace(ctx, github_owner="mimukodik"))
    assert shipped == body.replace("~/github/example-org/", "~/github/mimukodik/")
    assert f"~/github/mimukodik/mi-issue-forge-prompts/{lang}/code-review.md" in shipped


@pytest.mark.rule("D-70")
def test_a_review_prompt_without_an_owner_is_not_built() -> None:
    with pytest.raises(ValueError, match="github_owner"):
        ep.exec_prompt_body(etexts(), "pr_review", "en", review_ctx(github_owner=None))


@pytest.mark.rule("D-70")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_the_method_unreadable_comment_names_the_prompts_repository_of_the_owner(lang: str) -> None:
    path = f"{lang}/code-review.md"
    text = ep.exec_program_text("REVIEW_METHOD_UNREADABLE", lang, path=path, owner="example-org")
    assert "example-org/mi-issue-forge-prompts" in text and path in text and "mimukodik" not in text
    assert ep.exec_comment_code(text) == "REVIEW_METHOD_UNREADABLE"
    shipped = ep.exec_program_text("REVIEW_METHOD_UNREADABLE", lang, path=path, owner="mimukodik")
    assert shipped == text.replace("example-org", "mimukodik") and "mimukodik/mi-issue-forge-prompts" in shipped


# --- BER-980 D-96 (temporary): the prompts of a repository on GUIDES_REPOS -------------------------------------------

GUIDE = {"develop": ".agents/guides/HOW_TO_DEVELOP.md", "review": ".agents/guides/HOW_TO_REVIEW.md", "test": ".agents/guides/HOW_TO_TEST.md"}
LISTED_NOTE = "verified locally as HOW_TO_TEST says"
# The Preview rule of a listed repository; the format keywords and values stay English in both languages.
LISTED_PREVIEW_RULE = {
    "en": 'In Preview, write "None: ' + LISTED_NOTE + '".',
    "hu": 'A Preview értékébe ezt írd: "None: ' + LISTED_NOTE + '".',
}
# The owner's texts (decisions of 2026-10-22), word for word; no clause says which text wins over which.
GUIDE_TEXTS = {
    "en": {
        "develop_guide": "Read .agents/guides/HOW_TO_DEVELOP.md first and work as it says. ",
        "review_guide": (
            " Then, before any subagent reads or runs a file in .agents/guides, put that folder back as it is on the pull "
            "request's base branch. First check that the base branch has it: git ls-tree -d origin/<base branch> "
            ".agents/guides prints a line; if it prints nothing, reply Needs human. Then run git restore "
            "--source=origin/<base branch> --staged --worktree .agents/guides; if it fails, reply Needs human. This is not a "
            "change to the pull request: don't commit it. It leaves the pull request's commits as they are, so every "
            "subagent reads the diff from the commits, git diff origin/<base branch>...HEAD, where the pull request's own "
            "changes to the folder stay and are reviewed like any other change. "
            "Read .agents/guides/HOW_TO_REVIEW.md: the same four subagents follow it too, with the files it points to. Every "
            "subagent that runs the app starts and checks it as the base branch's .agents/guides/HOW_TO_TEST.md says. When the "
            "review is done, whatever your verdict, put the pull request's copy back: git restore --source=HEAD --staged "
            "--worktree .agents/guides."
        ),
        "review_guide_verify": (
            "Verify without a preview: start and check the app, in a browser too, as the base branch's "
            ".agents/guides/HOW_TO_TEST.md says."
        ),
        "guide_verify_stop": "If .agents/guides/HOW_TO_TEST.md is missing, or the app does not start as it says, reply Needs human.",
        "guide_preview_rule": LISTED_PREVIEW_RULE["en"],
        "implement_verify_guide": "Verify as .agents/guides/HOW_TO_TEST.md says.",
        "guide_verify": "Verify without a preview: start and check the app, in a browser too, as .agents/guides/HOW_TO_TEST.md says.",
    },
    "hu": {
        "develop_guide": "Előbb olvasd el a .agents/guides/HOW_TO_DEVELOP.md fájlt, és aszerint dolgozz. ",
        "review_guide": (
            " Utána, mielőtt bármelyik subagent olvasna vagy futtatna egy fájlt a .agents/guides mappából, állítsd vissza a "
            "mappát úgy, ahogy a pull request alapágán van. Előbb nézd meg, hogy az alapágon megvan-e: a git ls-tree -d "
            "origin/<alapág> .agents/guides kiír egy sort; ha semmit nem ír ki, Needs human választ adj. Utána futtasd: git "
            "restore --source=origin/<alapág> --staged --worktree .agents/guides; ha hibát ad, Needs human választ adj. Ez "
            "nem a pull request változtatása: ne commitold. A pull request commitjait nem érinti, ezért minden subagent a "
            "commitokból olvassa a diffet (git diff origin/<alapág>...HEAD): a pull request saját változásai a mappában ott "
            "maradnak, ott nézd át őket, mint bármely más változást. "
            "Olvasd el a .agents/guides/HOW_TO_REVIEW.md fájlt: ugyanez a négy subagent ezt is követi, a benne hivatkozott "
            "fájlokkal együtt. Minden subagent, amely futtatja az alkalmazást, úgy indítja és ellenőrzi, ahogy az alapág "
            ".agents/guides/HOW_TO_TEST.md fájlja mondja. A review végén, bármi a döntésed, tedd vissza a pull request "
            "példányát: git restore --source=HEAD --staged --worktree .agents/guides."
        ),
        "review_guide_verify": (
            "Preview nélkül ellenőrizz: az alkalmazást úgy indítsd és ellenőrizd, böngészőben is, ahogy az alapág "
            ".agents/guides/HOW_TO_TEST.md fájlja mondja."
        ),
        "guide_verify_stop": (
            "Ha a .agents/guides/HOW_TO_TEST.md nincs meg, vagy az alkalmazás nem indul el úgy, ahogy leírja, Needs human "
            "választ adj."
        ),
        "guide_preview_rule": LISTED_PREVIEW_RULE["hu"],
        "implement_verify_guide": "Úgy ellenőrizz, ahogy a .agents/guides/HOW_TO_TEST.md mondja.",
        "guide_verify": (
            "Preview nélkül ellenőrizz: az alkalmazást úgy indítsd és ellenőrizd, böngészőben is, ahogy a "
            ".agents/guides/HOW_TO_TEST.md mondja."
        ),
    },
}
AN_PR = "https://github.com/mimukodik/agent-native/pull/270"
BOLT_PR = "https://github.com/mimukodik/mi-bolt/pull/431"
PREVIEW_SENTENCE = {
    "en": (
        "Verify on the preview, https://bolt-pr-431.mimukodik.hu; first make sure it serves the pull request's last commit, "
        "using the repository's wait command where it has one."
    ),
    "hu": (
        "A preview-n ellenőrizz: https://bolt-pr-431.mimukodik.hu; előbb győződj meg róla, hogy a pull request utolsó "
        "commitját szolgálja ki, ahol van, a repó várakozó parancsával."
    ),
}


def guided_pairs(kind: str, lang: str) -> list[tuple[str, str]]:
    """The literal change from the golden of a repository that is not on the list to the one that is (kind: implement |
    code-review | fix). The 'before' texts are the old prompt words, the 'after' texts the owner's (``GUIDE_TEXTS``)."""
    g = GUIDE_TEXTS[lang]
    en = lang == "en"
    if kind == "implement":
        return [
            ("3. Implement exactly the Scope" if en else "3. Pontosan a Hatókört valósítsd meg",
             "3. " + g["develop_guide"] + ("Implement exactly the Scope" if en else "Pontosan a Hatókört valósítsd meg")),
            (VERIFY_OLD[lang], g["implement_verify_guide"]),
            (IMPLEMENT_STOP_OLD[lang], g["guide_verify_stop"]),
            (PREVIEW_LINK_OLD[lang] + ";", ";"),
            (PREVIEW_RULE_OLD[lang], g["guide_preview_rule"]),
        ]
    if kind == "fix":
        return [
            ("2. Fix it with the smallest change" if en else "2. A lehető legkisebb változtatással",
             "2. " + g["develop_guide"] + ("Fix it with the smallest change" if en else "A lehető legkisebb változtatással")),
            (PREVIEW_SENTENCE[lang], g["guide_verify"]),
            (FIX_STOP_OLD[lang], g["guide_verify_stop"]),
            (PREVIEW_RULE_OLD[lang], g["guide_preview_rule"]),
            (BOLT_PR, AN_PR),
        ]
    return [
        ("the Risk and Needs a person subagents do not." if en else "a Kockázat és az Ember kell subagent nem.",
         ("the Risk and Needs a person subagents do not." if en else "a Kockázat és az Ember kell subagent nem.") + g["review_guide"]),
        (PREVIEW_SENTENCE[lang], g["review_guide_verify"]),
        (BOLT_PR, AN_PR),
    ]


# example -> (the golden it is made from, the kind of its replacements)
GUIDE_GOLDEN_BASES = {
    "implement-guides": ("implement", "implement"),
    "implement-request-guides": ("implement-request", "implement"),
    "implement-continue-guides": ("implement-continue", "implement"),
    "code-review-guides": ("code-review-1", "code-review"),
    "code-review-guides-preview": ("code-review-1", "code-review"),
    "fix-guides": ("fix-1", "fix"),
    "fix-request-guides": ("fix-request", "fix"),
}


@pytest.mark.rule("D-96")
@pytest.mark.parametrize("lang", ["en", "hu"])
@pytest.mark.parametrize("stem", GUIDE_GOLDEN_BASES)
def test_exec_guides_goldens_are_the_not_listed_golden_with_the_guide_texts(stem: str, lang: str) -> None:
    """The second, independent check of the new goldens: the golden of a repository that is not on the list, with the
    literal replacements of ``guided_pairs`` (each change exactly where the old words stood), is the golden of one that is."""
    base, kind = GUIDE_GOLDEN_BASES[stem]
    text = (GOLDEN / f"{base}.{lang}.md").read_text(encoding="utf-8")
    for old, new in guided_pairs(kind, lang):
        assert old in text, (stem, old)
        text = text.replace(old, new)
    assert text.encode("utf-8") == (GOLDEN / f"{stem}.{lang}.md").read_bytes()


@pytest.mark.rule("D-96")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_a_listed_repository_does_not_use_the_preview(lang: str) -> None:
    """A preview URL a reply gave anyway is not used: the prompt is the one without a URL, and it names neither a preview
    URL, the sentence about the repository's wait command, nor Pixi's reason."""
    with_url = (GOLDEN / f"code-review-guides-preview.{lang}.md").read_bytes()
    assert with_url == (GOLDEN / f"code-review-guides.{lang}.md").read_bytes()
    assert b"bolt-pr-431" not in with_url
    for example in (f"code-review-guides-preview.{lang}", f"code-review-guides.{lang}"):
        _, _, ctx = ctx_from_example(load_example(example))
        for note in (None, "every preview slot is taken"):
            body = ep.exec_prompt_body(
                etexts(), "pr_review", lang, dataclasses.replace(ctx, preview="https://x.example", preview_note=note)
            )
            assert body.encode("utf-8") == with_url


@pytest.mark.rule("D-96")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_the_guide_texts_are_the_owners_words_and_carry_no_precedence_clause(lang: str) -> None:
    for key, text in GUIDE_TEXTS[lang].items():
        assert ep.ASSEMBLY_TEXT[lang][key] == text, key
    for key, text in ep.ASSEMBLY_TEXT[lang].items():
        if key in GUIDE_TEXTS[lang]:
            for word in ("wins", "conflict", "irányadó", "ellentmond"):
                assert word not in text, (key, word)
    # the value in the rule is English in both languages (the format keywords and values stay English)
    assert ep.ASSEMBLY_TEXT["hu"]["guide_preview_rule"].endswith(f'"None: {LISTED_NOTE}".')
    assert ep.ASSEMBLY_TEXT["en"]["guide_preview_rule"].endswith(f'"None: {LISTED_NOTE}".')


@pytest.mark.rule("D-96")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_guide_placeholders_hold_the_old_text_for_other_repositories(lang: str) -> None:
    """The not-listed value of every placeholder is what the prompt file said before D-96, byte for byte; an insertion is
    empty."""
    t = ep.ASSEMBLY_TEXT[lang]
    assert t["implement_verify_on"] == VERIFY_OLD[lang]
    assert t["implement_verify_stop"] == IMPLEMENT_STOP_OLD[lang]
    assert t["fix_verify_stop"] == FIX_STOP_OLD[lang]
    assert t["implement_preview_link"] == PREVIEW_LINK_OLD[lang]
    assert t["preview_rule"] == PREVIEW_RULE_OLD[lang]
    for kind, ctx in (
        ("implement", ep.ExecContext(kind="implement", github_owner="mimukodik")),
        ("fix", ep.ExecContext(kind="fix", github_owner="mimukodik", pr_url=BOLT_PR, round=1)),
        ("pr_review", review_ctx()),
    ):
        values = ep.exec_values(kind, lang, ctx)
        for key in ("develop_guide", "review_guide"):
            assert values.get(key, "") == ""
        assert not any(GUIDE["test"] in v or GUIDE["develop"] in v or GUIDE["review"] in v for v in values.values())
    assert ep.ExecContext(kind="implement", github_owner="mimukodik").guides is False


@pytest.mark.rule("D-96")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_a_listed_implement_needs_no_pull_request_and_a_review_needs_no_preview_reason(lang: str) -> None:
    body = ep.exec_prompt_body(etexts(), "implement", lang, ep.ExecContext(kind="implement", github_owner="mimukodik", guides=True))
    assert GUIDE["develop"] in body and GUIDE["test"] in body and LISTED_PREVIEW_RULE[lang] in body
    assert PREVIEW_LINK_OLD[lang] not in body and PREVIEW_RULE_OLD[lang] not in body and VERIFY_OLD[lang] not in body
    review = ep.exec_prompt_body(etexts(), "pr_review", lang, review_ctx(guides=True, preview_note="no preview slot"))
    assert GUIDE["review"] in review and "no preview slot" not in review


@pytest.mark.rule("D-96")
def test_both_reply_parsers_read_the_listed_repositorys_preview_line() -> None:
    """The reply of a listed repository says ``Preview: None: verified locally as HOW_TO_TEST says``: it is the existing
    ``None: <why>`` form, so nothing changes in the readers."""
    line = "Preview: None: " + LISTED_NOTE  # the line reader's form of the same value
    implement = ep.parse_implement_reply(f"{PR}\n{line}\nTranslation-only: no")
    assert implement.status == "ok" and implement.pr_url == "https://github.com/mimukodik/mi-bolt/pull/431"
    assert implement.preview is None and implement.preview_note == LISTED_NOTE
    fix = ep.parse_fix_reply(f"Fixes:\n- F1: Fixed — done\nCI: green\n{line}\nTranslation-only: no", True, frozenset({1}), False)
    assert fix.status == "ok" and fix.preview is None and fix.preview_note == LISTED_NOTE


@pytest.mark.rule("D-96")
@pytest.mark.parametrize("lang", ["en", "hu"])
def test_a_listed_review_restores_the_guides_folder_from_the_base_branch_and_the_fix_does_not(lang: str) -> None:
    """BER-980: the HOW_TO files may point to other files and scripts in the folder, so the listed code-review prompt first
    checks that the base branch has the guides folder (git restore exits 0 and deletes the folder when it has not), then puts
    the whole folder back as it is on the base branch (a no-overlay restore: files the pull request added go too) before
    any subagent reads or runs a file in it, replies Needs human when the check prints nothing or the restore fails, tells
    the reviewer not to commit that, has every subagent read the diff from the commits, and puts the pull request's copy
    back at the end whatever the verdict; the fix prompt (Pixi's own branch) does none of this."""
    en = lang == "en"
    base = "base branch" if en else "alapág"
    review = (GOLDEN / f"code-review-guides.{lang}.md").read_text(encoding="utf-8")
    check = f"git ls-tree -d origin/<{base}> .agents/guides"
    restore = f"git restore --source=origin/<{base}> --staged --worktree .agents/guides"
    put_back = "git restore --source=HEAD --staged --worktree .agents/guides"
    commit_diff = f"git diff origin/<{base}>...HEAD"
    no_commit = "don't commit it" if en else "ne commitold"
    whatever = "whatever your verdict" if en else "bármi a döntésed"
    stop_missing = "if it prints nothing, reply Needs human" if en else "ha semmit nem ír ki, Needs human választ adj"
    stop_failed = "if it fails, reply Needs human" if en else "ha hibát ad, Needs human választ adj"
    for part in (check, restore, put_back, commit_diff, no_commit, whatever, stop_missing, stop_failed):
        assert review.count(part) == 1, part
    assert review.count("Needs human") >= 2
    assert "git checkout" not in review and "git show origin" not in review
    # the order: check, its stop, restore, its stop, do not commit, the diff from the commits, the guide is read, the put-back
    positions = [review.index(x) for x in
                 (check, stop_missing, restore, stop_failed, no_commit, commit_diff, GUIDE["review"], whatever, put_back)]
    assert positions == sorted(positions), positions
    assert review.count(GUIDE["test"]) == 2 and review.count(GUIDE["review"]) == 1
    for name in (GUIDE["review"], GUIDE["test"]):
        for line in review.splitlines():
            if name in line:
                assert base in line, (name, line)
    fix = (GOLDEN / f"fix-guides.{lang}.md").read_text(encoding="utf-8")
    assert GUIDE["test"] in fix and "base branch" not in fix and "alapág" not in fix
    assert ep.ASSEMBLY_TEXT[lang]["guide_verify"] == GUIDE_TEXTS[lang]["guide_verify"]
    assert "origin/" not in ep.ASSEMBLY_TEXT[lang]["guide_verify"]


# The send-back sentences exactly as a prompt posted before the json block carries them (they name "lines"). Written out
# here, not taken from the program's tables, so deleting the read-back of the old wording fails this test.
OLD_SEND_BACK = [
    ("en", "implement", "pr_link",
     "the PR value is not a pull request URL: nope. Reply again with the URL of this issue's open pull request in the PR: line."),
    ("hu", "implement", "pr_link",
     "a PR értéke nem pull request URL: nope. Válaszolj újra, és a PR: sorba ennek az issue-nak a nyitott pull requestjének URL-jét írd."),
    ("en", "fix", "conflict",
     "pull request mi-bolt#431 cannot be merged: it has a merge conflict with main. Bring its branch up to date with main as "
     "your drill does and resolve the conflicts within the description's Scope; push, and wait for CI on the new last commit; "
     "if it is red, find the cause and fix it within the Scope. Reply in the fix format above, with no F line under Fixes: "
     "(there is no finding to answer); the program checks that the head moved."),
    ("hu", "fix", "conflict",
     "a(z) mi-bolt#431 pull request nem merge-elhető: merge-konfliktusa van a(z) main ággal. Hozd naprakészre az ágát a(z) main "
     "ághoz a szállítási rended szerint, és a konfliktusokat a leírás Hatókörén belül oldd fel; pusholj, és várd meg a CI-t az "
     "új utolsó commiton; ha piros, keresd meg az okát, és javítsd a Hatókörön belül. A fenti javítási formában válaszolj, a "
     "Fixes: alatt F-sor nélkül (nincs megválaszolandó hiba); a program ellenőrzi, hogy a fej elmozdult."),
    ("en", "fix", "ci_red",
     "CI is red on the pull request's last commit abc1234: CI: failure. Find the cause and fix it within the description's Scope; "
     "push, and wait for CI on the new last commit. Reply in the fix format above, with no F line under Fixes: (there is no "
     "finding to answer); the program checks that the head moved."),
    ("hu", "fix", "ci_red",
     "a pull request utolsó commitján (abc1234) piros a CI: CI: failure. Keresd meg az okát, és javítsd a leírás Hatókörén "
     "belül; pusholj, és várd meg a CI-t az új utolsó commiton. A fenti javítási formában válaszolj, a Fixes: alatt F-sor nélkül "
     "(nincs megválaszolandó hiba); a program ellenőrzi, hogy a fej elmozdult."),
    ("en", "pr_review", "risk_quote_none",
     "the Risk basis quotes no diff line. Under Risk basis, quote the diff lines the risk judgement rests on, exactly as they "
     "appear in the diff, each with its file, one per line as - `<line>` (<file>) — <reason>."),
    ("hu", "pr_review", "risk_quote_none",
     "a Risk basis egyetlen diff-sort sem idéz. A Risk basis alá idézd a diff azon sorait, amelyekre a kockázati ítélet épül, "
     "pontosan úgy, ahogy a diffben állnak, mindegyiket a fájljával, soronként így: - `<sor>` (<fájl>) — <ok>."),
    ("en", "implement", "draft_base",
     "pull request mi-bolt#431 is a draft. If CI is green on its last commit, mark it ready for review, and reply again with "
     "the PR: and Preview: lines; if CI is not green, reply Needs human."),
    ("hu", "implement", "draft_base",
     "a(z) mi-bolt#431 pull request csak draft. Ha az utolsó commitján a CI zöld, állítsd ready for review-ra, és válaszolj újra "
     "a PR: és a Preview: sorral; ha a CI nem zöld, válaszolj Needs human sorral."),
    ("hu", "fix", "draft_base",
     "a(z) mi-bolt#431 pull request csak draft. Ha az utolsó commitján a CI zöld, állítsd ready for review-ra, és válaszolj újra "
     "a fenti javítási formában; ha a CI nem zöld, válaszolj Needs human sorral."),
]


@pytest.mark.rule("D-98", "D-64")
@pytest.mark.parametrize(("lang", "kind", "code", "text"), OLD_SEND_BACK, ids=[f"{lang}-{kind}-{code}" for lang, kind, code, _ in OLD_SEND_BACK])
def test_a_send_back_paragraph_posted_before_the_json_block_is_still_read_back(lang: str, kind: str, code: str, text: str) -> None:
    """A prompt posted before the switch can still be an open send-back, and its code feeds the merge-gate counter."""
    body = ep.exec_prompt_body(etexts(), kind, lang, ctx_of(kind, fix_first=ep.FixFirst(2, 3, "", text)))
    meta = ep.parse_exec_prompt(kind, body)
    assert meta.fix_first == ep.FixFirst(2, 3, code, text)
    if code in ep.GATE_CODES:  # a retry kept the old gate sentence and added its own
        retry = ep.fix_first_text("format", kind, lang, problem=ep.ReplyProblem("truncated", {}))
        combined = text + ep.ASSEMBLY_TEXT[lang]["fix_first_also"].format(text=retry)
        again = ep.parse_exec_prompt(kind, ep.exec_prompt_body(etexts(), kind, lang, ctx_of(kind, fix_first=ep.FixFirst(3, 3, "", combined))))
        assert (again.fix_first.code, ep.gate_base(lang, again.fix_first)) == (code, text)
