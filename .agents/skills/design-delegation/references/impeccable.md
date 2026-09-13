# Impeccable in the Pixi design flow

The sibling `impeccable` directory contains the complete pinned Codex
distribution used in the local site iterations. Read its `SKILL.md`, the
matching `reference/brand.md` or `reference/product.md`, and the selected
command reference. `UPSTREAM.json` records the version and distribution
hashes; licenses travel with the skill. Nothing is downloaded at task time.

## Parent-owned setup

Resolve the bundled skill to an absolute path. Resolve and validate the app
directory once, then use that same target for the working directory and
`--target`. The explicit target handles repositories whose workspace markers
Impeccable does not recognize; do not run from the overlay checkout:

```sh
DESIGN_TARGET="$(cd /resolved/app && pwd -P)" || exit 1
cd "$DESIGN_TARGET" || exit 1
IMPECCABLE_NO_UPDATE_CHECK=1 node /resolved/impeccable/scripts/context.mjs --target "$DESIGN_TARGET"
```

`--target` takes precedence over the working directory. Keeping one resolved
value prevents a stale second path from silently selecting another app.

Use this environment flag on Impeccable scripts in this managed workflow.
Updates belong in an overlay PR; do not run `npx impeccable update` inside
the sandbox or modify a repo-cache mount. This uses the upstream opt-out,
without changing its files. Do not rerun setup already completed for the task.
Read existing design code as the skill requires. Handle missing PRODUCT.md
through its `init` guidance in the parent, using existing confirmed context
and asking only for information that is actually missing. Preserve explicit
user authorization; the skill does not require another approval for work the
user already authorized.

The parent owns questions, file changes, snapshots, builds, preview servers,
and cleanup. Pass setup output and absolute reference paths to the child.
The child must read those references and inspect the supplied visual/source
evidence before advising. For a bounded clarity task, use `clarify`; for a
design brief use `shape`. A focused assessment is not a claim that the full
`critique` procedure ran. Report which guidance and checks were actually used.

## Explicit full critique

The upstream `critique` command requires independent assessments A and B.
With Pixi's one-active-child limit, the parent runs them in separate native
child contexts **sequentially**: finish A, then spawn B without A's findings.
Use `fork_turns: "none"`, distinct task names, and self-contained briefs.
Only after both finish does the parent synthesize and persist the report.
Neither child delegates. The parent supplies the preview/server setup needed
by B, which runs the bundled detector and browser checks allowed by its brief.

This is an explicit scheduling adaptation of upstream's parallel procedure:
the report's first line remains
`Method: dual-agent (A: <agent-id> · B: <agent-id>)`.
Place `two independent agents, sequential due to the configured child limit`
directly below it. Preserve both assessments and their evidence requirements.
If an assessment cannot run, use the first-line banner
`⚠️ DEGRADED: single-context (<reason>)` and upstream's failure accounting;
do not present a one-helper review as a completed full critique.

Apply the Codex consent gate using the existing task authorization. Explicit
authorization for Pixi's Sol-to-Astra design delegation covers these bounded
assessments; do not ask again on each run. A generic design request alone is
not that authorization. If delegation has not already been authorized, ask
once using upstream's consent question and wait for the answer. The parent
checks this gate before spawning; children do not ask or delegate further.

Use the runtime's V2 `fork_turns` schema instead of upstream's older
`fork_context` examples. Do not register additional upstream agent profiles
or enable recursive delegation as a side effect of copying the skill.
