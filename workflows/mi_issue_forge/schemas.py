"""Strict schemas for every agent answer of mi-issue-forge (pydantic 2).

Each prompt describes its JSON in words (see prompts.py); the workflow checks
the answer here. Unknown fields are rejected (except `earlier_skipped` in a
review round that does not ask for it). A failed check is sent back to
the same sandbox once, with the errors (see engine.ForgeEngine.agent).
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

Text = Annotated[str, Field(min_length=1)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


# --------------------------------------------------------------------- plan


class PlanRepository(Strict):
    repo: Annotated[str, Field(pattern=r"^[\w.-]+/[\w.-]+$")]
    reason: Text
    changes: list[Text]
    files: list[Text]


class Reuse(Strict):
    what: Text
    path: Text


class PlanUi(Strict):
    """Whether the change touches the user interface, and how to record it."""

    touches_ui: bool
    #: `interaction` needs a video, `static` (only looks different) screenshots.
    kind: Literal["interaction", "static", "none"]
    #: True when an existing element changes; false for a new element.
    before_recording: bool
    reason: Text

    @model_validator(mode="after")
    def _consistent(self) -> PlanUi:
        if not self.touches_ui and (self.kind != "none" or self.before_recording):
            raise ValueError(
                "a plan that does not touch the UI has kind none and no before recording"
            )
        if self.touches_ui and self.kind == "none":
            raise ValueError(
                "a plan that touches the UI needs kind interaction or static"
            )
        return self


class Plan(Strict):
    status: Literal["plan", "question", "not_actionable"]
    questions: list[Text]
    summary: str
    context: str
    repositories: list[PlanRepository]
    approach: list[Text]
    acceptance_criteria: list[Text]
    test_plan: list[Text]
    risks: list[Text]
    reuse: list[Reuse]
    out_of_scope: list[Text]
    #: Required with status plan.
    ui: PlanUi | None = None

    @model_validator(mode="after")
    def _status_fields(self) -> Plan:
        if self.status == "plan":
            if self.ui is None:
                raise ValueError("status plan needs ui")
            missing = [
                name
                for name in (
                    "summary",
                    "context",
                    "repositories",
                    "approach",
                    "acceptance_criteria",
                    "test_plan",
                )
                if not getattr(self, name)
            ]
            if missing:
                raise ValueError(f"status plan needs non-empty {', '.join(missing)}")
            repos = [r.repo for r in self.repositories]
            if len(set(repos)) != len(repos):
                raise ValueError("each repository may appear only once")
        elif not self.questions:
            raise ValueError(f"status {self.status} needs at least one question")
        return self


class PlanResponse(Strict):
    request: Annotated[str, Field(pattern=r"^[OH]\d+$")]
    outcome: Literal["changed", "no_change_needed"]
    response: Text


class RePlan(Plan):
    responses: list[PlanResponse]


class Objection(Strict):
    severity: Literal["blocker", "major", "minor"]
    text: Text
    evidence: Text


class PlanCheck(Strict):
    verdict: Literal["pass", "fail"]
    summary: Text
    objections: list[Objection]

    @model_validator(mode="after")
    def _derive_verdict(self) -> PlanCheck:
        """The verdict is derived from the objections' severities: `fail`
        exactly when there is a blocker or major objection. A different
        verdict from the agent is overwritten, so its objections stay as given."""
        self.verdict = (
            "fail"
            if any(o.severity in ("blocker", "major") for o in self.objections)
            else "pass"
        )
        return self


# ------------------------------------------------------------- code changes


class Check(Strict):
    command: Text
    result: Literal["pass", "fail", "skipped"]


class ChangeRepository(Strict):
    repo: Annotated[str, Field(pattern=r"^[\w.-]+/[\w.-]+$")]
    status: Literal["pushed", "no_changes"]
    branch: Text
    head_sha: str
    commits: list[Text]
    checks: list[Check]
    summary: Text

    @model_validator(mode="after")
    def _pushed_fields(self) -> ChangeRepository:
        if self.status == "pushed" and not (self.head_sha and self.commits):
            raise ValueError("a pushed repository needs head_sha and commits")
        return self


class Diagnosis(Strict):
    failure_type: Literal[
        "compile", "test", "lint", "dependency", "flaky_or_infra", "other"
    ]
    root_cause: Text
    attempted: list[Text]
    log_excerpt: str


class CiFixRepository(ChangeRepository):
    diagnosis: Diagnosis


class Resolution(Strict):
    file: Text
    rationale: Text


class ConflictRepository(ChangeRepository):
    resolutions: list[Resolution]


class FreeResponse(Strict):
    request: Text
    response: Text


class RequestResponse(Strict):
    request: Annotated[str, Field(pattern=r"^R\d+$")]
    outcome: Literal["changed", "question"]
    response: Text


class FindingResponse(Strict):
    finding: Annotated[str, Field(pattern=r"^S\d+$")]
    outcome: Literal["fixed", "no_change_needed"]
    response: Text
    test: str


class _ChangeBase(Strict):
    status: Literal["done", "question", "blocked"]
    deviations: list[Text]
    questions: list[Text]

    @model_validator(mode="after")
    def _questions(self) -> _ChangeBase:
        if self.status != "done" and not self.questions:
            raise ValueError(f"status {self.status} needs at least one question")
        repos = [r.repo for r in self.repositories]  # type: ignore[attr-defined]
        if len(set(repos)) != len(repos):
            raise ValueError("each repository may appear only once")
        return self


class Recording(Strict):
    moment: Literal["before", "after"]
    kind: Literal["video", "screenshot"]
    #: The `asset_url` value that `linear upload <path> --json` printed: the
    #: file in Linear's storage.
    url: Annotated[str, Field(pattern=r"^https://uploads\.linear\.app/\S+$")]
    shows: Text


class MissingVerification(Strict):
    what: Literal["browser_test", "before", "after"]
    reason: Text


class UiVerification(Strict):
    browser_test: Literal["done", "not_done"]
    #: What the browser test checked and found, or why it was not done.
    summary: Text
    recordings: list[Recording]
    missing: list[MissingVerification]


class Implementation(_ChangeBase):
    repositories: list[ChangeRepository]
    responses: list[FreeResponse]
    #: Asked for (and checked) only when the plan touches the UI.
    ui_verification: UiVerification | None = None


class CiFix(_ChangeBase):
    repositories: list[CiFixRepository]
    responses: list[FreeResponse]


class ConflictFix(_ChangeBase):
    repositories: list[ConflictRepository]
    responses: list[FreeResponse]


class SecurityFix(_ChangeBase):
    repositories: list[ChangeRepository]
    responses: list[FindingResponse]


class ChangeRequestFix(_ChangeBase):
    repositories: list[ChangeRepository]
    responses: list[RequestResponse]


# ------------------------------------------------------------------- review


class CodeReviewFinding(Strict):
    file: Text
    line: int | None
    summary: Text
    failure_scenario: Text
    category: Text
    outcome: Literal["fixed", "no_change_needed", "skipped"]
    skip_reason: str

    @model_validator(mode="after")
    def _skip_reason(self) -> CodeReviewFinding:
        if self.outcome == "skipped" and not self.skip_reason.strip():
            raise ValueError("a skipped finding needs skip_reason")
        return self


class Finder(Strict):
    finder: Text
    result: Literal["findings", "no_findings", "not_reported"]
    summary: Text


class CodeReview(Strict):
    level: Literal["high"]
    #: Every finder subagent the reviewer started, with its result.
    finders: list[Finder]
    findings: list[CodeReviewFinding]

    @model_validator(mode="after")
    def _finders(self) -> CodeReview:
        if not self.finders:
            raise ValueError("list every finder subagent you started, with its result")
        names = [f.finder for f in self.finders]
        if len(set(names)) != len(names):
            raise ValueError("each finder may appear only once")
        for f in self.finders:
            if f.result == "not_reported":
                # A finder that may still run in the background: the review
                # is not finished, so the answer goes to the repair turn.
                raise ValueError(
                    f"finder {f.finder} did not report: the code review is not "
                    "finished; collect its result (wait for it, or run it again) "
                    "and answer again with the result of every finder"
                )
        return self


class SecurityFinding(Strict):
    file: Text
    line: int | None
    severity: Literal["high", "medium"]
    category: Text
    description: Text
    exploit_scenario: Text
    recommendation: Text
    confidence: Annotated[int, Field(ge=1, le=10)]


class SecurityReview(Strict):
    findings: list[SecurityFinding]


class ReviewRepository(ChangeRepository):
    code_review: CodeReview
    security_review: SecurityReview


class EarlierSkipped(Strict):
    finding: Annotated[str, Field(pattern=r"^K\d+$")]
    status: Literal["fixed", "still_present"]
    evidence: Text


class Review(Strict):
    status: Literal["done", "blocked"]
    repositories: list[ReviewRepository]
    blockers: list[Text]
    #: Only when the prompt lists earlier skipped findings (K1, K2, ...).
    earlier_skipped: list[EarlierSkipped] = []

    @model_validator(mode="after")
    def _blockers(self) -> Review:
        if self.status == "blocked" and not self.blockers:
            raise ValueError("status blocked needs at least one blocker")
        repos = [r.repo for r in self.repositories]
        if len(set(repos)) != len(repos):
            raise ValueError("each repository may appear only once")
        return self


class ReviewWithoutEarlier(Review):
    """A review round without earlier skipped findings: earlier_skipped is not
    asked for, so it is dropped before checking and cannot cost a repair."""

    @model_validator(mode="before")
    @classmethod
    def _drop_earlier(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        return {k: v for k, v in data.items() if k != "earlier_skipped"}


# --------------------------------------------------------------------- risk

SAFE_CATEGORIES = (
    "test_addition",
    "logging",
    "dead_code_removal",
    "docs",
    "comment_or_typo",
    "local_fix",
)


class RiskChange(Strict):
    repo: Annotated[str, Field(pattern=r"^[\w.-]+/[\w.-]+$")]
    file: Text
    category: Literal[
        "test_addition",
        "logging",
        "dead_code_removal",
        "docs",
        "comment_or_typo",
        "local_fix",
        "other",
    ]
    reason: Text


class Risk(Strict):
    level: Literal["low", "medium", "high"]
    confidence: Annotated[int, Field(ge=1, le=10)]
    changes: list[RiskChange]
    risk_signals: list[Text]
    reasons: list[Text]


def format_errors(error: ValidationError) -> list[str]:
    """Short, path-qualified messages for the repair prompt."""
    lines = []
    for item in error.errors(include_url=False):
        path = ".".join(str(p) for p in item.get("loc") or ()) or "(root)"
        lines.append(f"{path}: {item.get('msg')}")
    return lines
