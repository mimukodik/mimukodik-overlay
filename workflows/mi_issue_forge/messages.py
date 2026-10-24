"""Tracker comment templates (Markdown). Hungarian by default, English with
MI_ISSUE_FORGE_LANGUAGE=en. Gate comments end with the marker line from events.py."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from workflows.mi_issue_forge import labels
from workflows.mi_issue_forge.events import marker_line, run_marker_line


class Messages:
    def __init__(self, language: str = "hu") -> None:
        self.language = language if language in {"hu", "en"} else "hu"

    def _t(self, hu: str, en: str) -> str:
        return hu if self.language == "hu" else en

    @staticmethod
    def _bullets(items: Sequence[str]) -> str:
        return "\n".join(f"- {item}" for item in items if str(item).strip())

    @staticmethod
    def _code(label: str) -> str:
        return f"`{label}`"

    # -- lifecycle ------------------------------------------------------------

    def started(self, run_id: str) -> str:
        return "\n\n".join(
            [
                self._t(
                    "🤖 **Pixi elkezdte az issue feldolgozását.** Először tervet készítek, "
                    "azt jóváhagyásra itt teszem közzé.",
                    "🤖 **Pixi started working on this issue.** I will post a plan here for "
                    "approval first.",
                ),
                run_marker_line(run_id),
            ]
        )

    def superseded_prs(self, prs: Sequence[str]) -> str:
        return "\n\n".join(
            [
                self._t(
                    "♻️ Egy korábbi Pixi-futás nyitott PR-jeit lezártam (az új futás új ágon "
                    "dolgozik):",
                    "♻️ Closed the open pull requests of an earlier Pixi run (this run works "
                    "on a new branch):",
                ),
                self._bullets(prs),
            ]
        )

    def stopped_by_skip(self) -> str:
        return self._t(
            f"⏹️ A {self._code(labels.SKIP)} címke miatt leálltam. A munkát nem folytatom; "
            "újraindításhoz vedd le a címkét, és tedd vissza az issue-t Triage-be.",
            f"⏹️ Stopped because of the {self._code(labels.SKIP)} label. To restart, remove "
            "the label and move the issue back to Triage.",
        )

    # -- questions & failures ------------------------------------------------

    def question(self, questions: Sequence[str], token: str) -> str:
        body = self._bullets(questions) or self._t(
            "(nincs részletezve)", "(no details)"
        )
        return "\n\n".join(
            [
                self._t(
                    "❓ **Kérdésem van, mielőtt továbbmegyek:**",
                    "❓ **I need input before I continue:**",
                ),
                body,
                self._t(
                    f"Válaszolj kommentben, majd vedd le a {self._code(labels.NEEDS_INPUT)} címkét.",
                    f"Answer in a comment, then remove the {self._code(labels.NEEDS_INPUT)} label.",
                ),
                marker_line(token),
            ]
        )

    def needs_human(self, title: str, details: Sequence[str], token: str) -> str:
        return "\n\n".join(
            [
                f"🛑 **{title}**",
                self._bullets(details),
                self._t(
                    "Segíts (javítás vagy útmutatás kommentben), majd vedd le a "
                    f"{self._code(labels.NEEDS_HUMAN)} címkét; utána folytatom.",
                    f"Please help (a fix or guidance in a comment), then remove the "
                    f"{self._code(labels.NEEDS_HUMAN)} label and I will continue.",
                ),
                marker_line(token),
            ]
        )

    def technical_failure_title(self, step: str) -> str:
        return self._t(
            f"Technikai hiba a(z) „{step}” lépésben, újrapróbálás után is.",
            f"Technical failure in step “{step}”, also after retrying.",
        )

    def ci_stuck_title(self, repo: str, number: int, attempts: int) -> str:
        return self._t(
            f"A CI {attempts} javítási kör után is piros: {repo}#{number}",
            f"CI is still red after {attempts} fix attempts: {repo}#{number}",
        )

    def blockers_stuck_title(self, rounds: int) -> str:
        return self._t(
            f"Az automatikus review {rounds} javítási kör után is blokkoló hibát talál.",
            f"The automatic review still finds blockers after {rounds} fix rounds.",
        )

    def agent_blocked_title(self, repo: str) -> str:
        return self._t(
            f"Elakadtam a(z) {repo} repóban.",
            f"I am stuck in repository {repo}.",
        )

    def merge_stuck_title(self, repo: str, number: int, state: str) -> str:
        return self._t(
            f"Nem tudom merge-ölni: {repo}#{number} (állapot: {state})",
            f"Cannot merge {repo}#{number} (state: {state})",
        )

    def unreachable_repos(self, repos: Sequence[str]) -> list[str]:
        return [
            self._t(
                f"A tervben szereplő {repo} repót nem érem el. Melyik repóban dolgozzak?",
                f"I cannot reach repository {repo} from the plan. Which repository should I use?",
            )
            for repo in repos
        ]

    def unverified_label(self, label: str, token: str) -> str:
        return "\n\n".join(
            [
                self._t(
                    f"⚠️ A {self._code(label)} címkét nem ember tette fel (vagy nem tudom "
                    "ellenőrizni), ezért nem fogadom el. Tedd fel újra kézzel.",
                    f"⚠️ The {self._code(label)} label was not added by a person (or I cannot "
                    "verify it), so I do not accept it. Please add it again yourself.",
                ),
                marker_line(token),
            ]
        )

    def unverified_removal(self, label: str, token: str) -> str:
        return "\n\n".join(
            [
                self._t(
                    f"⚠️ A {self._code(label)} címkét nem ember vette le (vagy nem tudom "
                    "ellenőrizni), ezért visszatettem. Ha végeztél, vedd le kézzel.",
                    f"⚠️ The {self._code(label)} label was not removed by a person (or I "
                    "cannot verify it), so I put it back. Remove it yourself when you are done.",
                ),
                marker_line(token),
            ]
        )

    def comment_request(self, label: str, token: str) -> str:
        return "\n\n".join(
            [
                self._t(
                    f"✍️ Láttam a {self._code(label)} címkét, de nem találok hozzá kommentet. "
                    "Írd meg kommentben, mit változtassak; az első új kommentednél folytatom.",
                    f"✍️ I saw the {self._code(label)} label but no comment with it. Write "
                    "what to change in a comment; I continue at your next new comment.",
                ),
                marker_line(token),
            ]
        )

    def conflict_stuck_title(self, repo: str, number: int, attempts: int) -> str:
        return self._t(
            f"A merge-konfliktust {attempts} próbálkozás után sem sikerült feloldani: "
            f"{repo}#{number}",
            f"Could not resolve the merge conflict after {attempts} attempts: {repo}#{number}",
        )

    def still_waiting(self, token: str) -> str:
        return "\n\n".join(
            [
                self._t(
                    "⏳ Még a döntésedre várok (a címke változását láttam, de a feltétel nem "
                    "teljesült).",
                    "⏳ Still waiting for your decision (I saw a label change, but the condition "
                    "is not met).",
                ),
                marker_line(token),
            ]
        )

    def no_changes_anywhere(self) -> list[str]:
        return [
            self._t(
                "Az implementálás szerint egyik repóban sem kell változtatás. Pontosítsd a "
                "feladatot vagy a tervet kommentben.",
                "Implementation found nothing to change in any repository. Please clarify the "
                "task or the plan in a comment.",
            )
        ]

    # -- plan -----------------------------------------------------------------

    def plan(
        self,
        plan: Mapping[str, Any],
        check: Mapping[str, Any],
        *,
        check_failed: bool,
        token: str,
        rounds: int = 2,
    ) -> str:
        sections = [
            self._t("📝 **Terv**", "📝 **Plan**"),
            str(plan.get("summary") or ""),
        ]
        repos = plan.get("repositories") or []
        if repos:
            lines = []
            for repo in repos:
                lines.append(
                    f"**{repo.get('repo')}** — {repo.get('reason') or ''}".rstrip(" —")
                )
                for change in repo.get("changes") or []:
                    lines.append(f"  - {change}")
                files = repo.get("files") or []
                if files:
                    lines.append("  - " + ", ".join(f"`{f}`" for f in files))
            sections += [
                self._t("**Érintett repók**", "**Repositories**"),
                "\n".join(lines),
            ]
        for title_hu, title_en, key in (
            ("**Lépések**", "**Approach**", "approach"),
            (
                "**Elfogadási feltételek**",
                "**Acceptance criteria**",
                "acceptance_criteria",
            ),
            ("**Tesztterv**", "**Test plan**", "test_plan"),
            ("**Kockázatok**", "**Risks**", "risks"),
        ):
            items = [str(i) for i in plan.get(key) or []]
            if items:
                sections += [self._t(title_hu, title_en), self._bullets(items)]

        verdict = str(check.get("verdict") or "")
        objections = [
            f"[{o.get('severity', '?')}] {o.get('text', '')}"
            for o in check.get("objections") or []
        ]
        if check_failed:
            sections.append(
                self._t(
                    f"⚠️ **Az automatikus tervellenőrzés {rounds} körben sem fogadta el a "
                    f"tervet** ({self._code(labels.PLAN_CHECK_FAILED)}). Kifogások:",
                    f"⚠️ **The automatic plan check rejected the plan in all {rounds} "
                    f"rounds** ({self._code(labels.PLAN_CHECK_FAILED)}). Objections:",
                )
            )
            sections.append(self._bullets(objections))
        else:
            sections.append(
                self._t(
                    "✅ **Automatikus tervellenőrzés:** ",
                    "✅ **Automatic plan check:** ",
                )
                + (str(check.get("summary") or verdict))
            )
            if objections:
                sections.append(self._bullets(objections))
        sections.append(
            self._t(
                f"Jóváhagyás: {self._code(labels.PLAN_APPROVED)}. Módosítás: "
                f"{self._code(labels.PLAN_CHANGES)} + komment a kifogással.",
                f"Approve with {self._code(labels.PLAN_APPROVED)}. Request changes with "
                f"{self._code(labels.PLAN_CHANGES)} plus a comment.",
            )
        )
        sections.append(marker_line(token))
        return "\n\n".join(s for s in sections if s)

    # -- implementation / PR / CI ------------------------------------------------

    def prs_opened(self, prs: Sequence[Mapping[str, Any]]) -> str:
        lines = [
            f"- [{pr['repo']}#{pr['number']}]({pr['url']}) — `{pr['branch']}`"
            for pr in prs
        ]
        return "\n\n".join(
            [
                self._t(
                    "🔀 **Pull requestek megnyitva**", "🔀 **Pull requests opened**"
                ),
                "\n".join(lines),
                self._t("Most a CI eredményére várok.", "Waiting for CI now."),
            ]
        )

    def agent_summary(self, title: str, repo: str, result: Mapping[str, Any]) -> str:
        parts = [f"🛠️ **{title}** — {repo}", str(result.get("summary") or "")]
        responses = [
            f"{r.get('request', '')} → {r.get('response', '')}"
            for r in result.get("responses") or []
            if isinstance(r, Mapping)
        ]
        if responses:
            parts += [
                self._t("**Válaszok**", "**Responses**"),
                self._bullets(responses),
            ]
        deviations = [str(d) for d in result.get("deviations") or []]
        if deviations:
            parts += [
                self._t("**Eltérés a tervtől**", "**Deviations from the plan**"),
                self._bullets(deviations),
            ]
        return "\n\n".join(p for p in parts if p)

    def ci_fix_title(
        self, number: int, attempt: int, max_attempts: int, failing: Sequence[str]
    ) -> str:
        names = ", ".join(failing) or "?"
        return self._t(
            f"CI-javítás #{number}, {attempt}/{max_attempts}. kör (bukott: {names})",
            f"CI fix for #{number}, attempt {attempt}/{max_attempts} (failing: {names})",
        )

    def blocker_fix_title(self, round_no: int, max_rounds: int) -> str:
        return self._t(
            f"Blokkoló review-hibák javítása, {round_no}/{max_rounds}. kör",
            f"Fixing review blockers, round {round_no}/{max_rounds}",
        )

    def implement_title(self) -> str:
        return self._t("Implementálás", "Implementation")

    def change_fix_title(self) -> str:
        return self._t("Kért változtatások javítása", "Applying requested changes")

    def conflict_fix_title(self) -> str:
        return self._t(
            "Branch frissítése (main bemerge-elése)",
            "Updating the branch (merging base)",
        )

    def no_ci(self, repo: str, number: int) -> str:
        return self._t(
            f"ℹ️ {repo}#{number}: a pushra nem indult CI. Zöldnek veszem, de ilyenkor nincs "
            "emberi review nélküli merge.",
            f"ℹ️ {repo}#{number}: no CI ran for this push. I treat it as green, but it cannot "
            "be merged without human review.",
        )

    # -- review ----------------------------------------------------------------

    def review_summary(
        self, findings: Sequence[Mapping[str, Any]], failed_lenses: Sequence[str]
    ) -> str:
        parts = [
            self._t("🔍 **Automatikus code review**", "🔍 **Automatic code review**")
        ]
        if not findings:
            parts.append(self._t("Nem talált problémát.", "No problems found."))
        for severity in ("blocker", "should-fix", "nit"):
            rows = [f for f in findings if f.get("severity") == severity]
            if not rows:
                continue
            parts.append(f"**{severity}** ({len(rows)})")
            parts.append(
                self._bullets(
                    [
                        f"[{f.get('repo')}:{f.get('file')}:{f.get('line')}]({f.get('link')}) "
                        f"{f.get('title', '')} — {f.get('detail', '')}"
                        if f.get("link")
                        else f"{f.get('repo')}:{f.get('file')} {f.get('title', '')} — {f.get('detail', '')}"
                        for f in rows
                    ]
                )
            )
        if failed_lenses:
            parts.append(
                self._t(
                    "Nem futott le: " + ", ".join(failed_lenses),
                    "Did not finish: " + ", ".join(failed_lenses),
                )
            )
        return "\n\n".join(parts)

    def risk(self, level: str, route: str, shadow: bool, reasons: Sequence[str]) -> str:
        if route == "auto":
            route_text = self._t(
                "Alacsony kockázat: emberi review nélkül merge-ölöm.",
                "Low risk: merging without human review.",
            )
        elif shadow:
            route_text = self._t(
                "Alacsony kockázat, de az automatikus merge árnyék módban van: emberi review kell.",
                "Low risk, but auto-merge is in shadow mode: human review required.",
            )
        else:
            route_text = self._t("Emberi review kell.", "Human review required.")
        return "\n\n".join(
            [
                self._t(f"⚖️ **Kockázat: {level}**", f"⚖️ **Risk: {level}**"),
                self._bullets(list(reasons)),
                route_text,
            ]
        )

    def review_gate(self, prs: Sequence[Mapping[str, Any]], token: str) -> str:
        lines = [f"- [{pr['repo']}#{pr['number']}]({pr['url']})" for pr in prs]
        return "\n\n".join(
            [
                self._t(
                    "👀 **Emberi code review kell**", "👀 **Human code review needed**"
                ),
                "\n".join(lines),
                self._t(
                    f"Jóváhagyás: {self._code(labels.REVIEW_APPROVED)}. Változtatás: "
                    f"{self._code(labels.REVIEW_CHANGES)} + komment a kérésekkel.",
                    f"Approve with {self._code(labels.REVIEW_APPROVED)}. Request changes with "
                    f"{self._code(labels.REVIEW_CHANGES)} plus a comment.",
                ),
                marker_line(token),
            ]
        )

    # -- done -------------------------------------------------------------------

    def done(
        self,
        prs: Sequence[Mapping[str, Any]],
        *,
        summary: str,
        level: str,
        approved_by: str,
        auto_merged: bool,
        sampled: bool,
    ) -> str:
        lines = [f"- [{pr['repo']}#{pr['number']}]({pr['url']})" for pr in prs]
        approval = (
            self._t(
                "automatikusan, emberi review nélkül (low)",
                "automatically, without human review (low)",
            )
            if auto_merged
            else (approved_by or self._t("ember", "a person"))
        )
        parts = [
            self._t("✅ **Kész, merge-ölve.**", "✅ **Done, merged.**"),
            summary,
            "\n".join(lines),
            self._t(
                f"Kockázat: {level}. Jóváhagyta: {approval}.",
                f"Risk: {level}. Approved: {approval}.",
            ),
        ]
        if sampled:
            parts.append(
                self._t(
                    f"🔎 Kiválasztva utólagos emberi átnézésre ({self._code(labels.SAMPLED)}). "
                    "Ha hibás: revert PR és új issue.",
                    f"🔎 Selected for after-the-fact human review ({self._code(labels.SAMPLED)}). "
                    "If it is wrong: revert PR and a new issue.",
                )
            )
        return "\n\n".join(p for p in parts if p)
