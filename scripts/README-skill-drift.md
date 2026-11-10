# Skill drift

Run `python3 scripts/skill-drift` from a complete Git checkout with `gh`
authenticated for the repositories you can read. The checker scans every Markdown
file under every shared `.agents/skills` directory, plus both
`services/sandbox/SYSTEM_PROMPT*.md` personas. New skills require a target entry in
`lib/skill-drift-targets.json`; `null` explicitly means `target: none`. A `target: none` skill is skipped with that reason, including its example resources.
For targeted skills, references to skill-owned scripts, references, assets and agents
resolve in this overlay.
The checks-per-repository headings select their explicitly mapped repositories.
Berek delivery validates its local resources; other concrete code references in its
generic guidance need a named repository in their paragraph. Conditional app
manifest examples and parameterized repository templates have no concrete target.
An explicit full repository name takes precedence over a bare repository name on
the same line, and paragraph context carries to the following command.
Portal uses `dhammaorg/identity-server`, as named in its skill; no organization search
or credential expansion happens.

The path syntax boundary is explicit: code spans and fenced examples recognize
slash-separated paths, root directories with a trailing slash, common source,
style, asset, data and build/config filename extensions, and conventional
extensionless configuration names (such as Dockerfile, Makefile and README).
Bare hidden configuration names use common rc/ignore/attributes/config/env/version
forms; a bare property such as `.length` or `foo.bar` is not a filename assertion.
Any relative Markdown link destination is a path regardless of extension, so
`[config](my-config)` and `[hidden](.arbitrary-hidden)` are checked too. URI
schemes, anchors, absolute/home paths and template destinations are excluded.
Dictionary keys and incomplete template prefixes do not assert repository paths.
This is a syntax contract, not arbitrary prose or code-symbol interpretation.

The remaining scope is pnpm package scripts; and Node/pnpm version claims. Repository trees
and blobs come from GitHub, pinned to the printed tree revision; this overlay uses the
current checkout. Commands are never executed. GitHub 403/404 prints
`target unreadable: <repo>` and excludes that target's references from unresolved
and stale counts. Other API failures stop the check.

Hosted CI resolves overlay references only: its token cannot read external target
repositories. External targets report as `target-unreadable` without failing the
job. This overlay-only deliverable is explicitly accepted in BER-1844's
2026-11-10 scope decision; the checker still scans the whole configured set.
Follow-up trackers are [BER-2012](https://linear.app/3px/issue/BER-2012)
(cross-repository CI credentials), [BER-2013](https://linear.app/3px/issue/BER-2013)
(MiBolt skill drift). [BER-2014](https://linear.app/3px/issue/BER-2014) makes
prohibition handling conservative: a doubtful reference stays in the scan.

Generated/installed directories and machine paths are outside this check. Headings,
frontmatter and general code-block command correctness are deferred. Two narrow
command regressions are checked: recommending raw `pnpm test:fast` for agent-native,
and recommending `gh pr merge --admin`. Only complete, simple bans suppress
references: for example, `Never run` followed only by recognized references,
or a reference followed directly by `is forbidden`. Reasons, other subjects,
unknown code spans and additional clauses or predicates keep the references.
This can report extra checks for prohibited commands; silent omissions are worse.
Node 22/pnpm 10 claims fail when the target pins newer versions;
lookalike words and legitimate path segments retain their ordinary meaning.

Output reports skill/persona/Markdown source counts and the three evidence outcomes:
`resolved`, `unresolved`, `target-unreadable`. Missing references name the source
file, line and reference. Separate baseline counts are `new`, `known`, `stale`. Either new or stale entries fails. Keys are only
`(file, reference)`, so moving a line does not churn the baseline. More than 200
unique unresolved entries stops the run and prints per-skill counts for a scope
decision. Do not edit pinned skill distributions to satisfy this checker.
The initial baseline is empty: the enforcing CI credential can currently read only
this overlay, whose references have no pre-existing hits. Unreadable targets are
never baseline entries. The checker still scans the whole configured set; only
readable targets can fail the PR. Cross-repository enforcement needs a credential
that can read those repositories, a separate access decision for Greg.
The checker does not guess a working directory or run a generator.
A root pnpm script resolves only in the root manifest; `--dir`/`-C` explicitly
selects another manifest.

Generate the initial inventory with `python3 scripts/skill-drift --write-baseline`.
The committed baseline must be byte-equal to its canonical generator format and
may only shrink against the trusted merge base with `origin/main`. For the first
adoption, the current extractor runs on an archived merge-base snapshot using the
same cached target trees; this rejects hand-added suppressions for newly introduced
references. Later runs trust the baseline committed at that merge base. Removed
failures require removing their stale entries. A missing baseline after adoption
fails. `--merge-base SHA` allows an explicit trusted comparison revision for proofs.
This ports the trust/bootstrap/shrink contract from
[agent-native #676 module-entry-baseline.mjs](https://github.com/mimukodik/agent-native/blob/939abd42fdeb0ce523e3190b96251e4b72134562/scripts/module-entry-baseline.mjs).

For a reversible CI negative control, add a Markdown fixture under `tests/` with a
nonexistent overlay path, then invoke the same checker with
`--extra-file tests/<fixture>.md`. Extra files target the local overlay and never
enter the production source set by default. Remove the extra invocation to restore
the normal gate; the retained fixture stays isolated for regression tests.

The whole-set checker contract follows the **Scripts** guidance in
[codebase-skill-builder writing.md](https://github.com/mimukodik/mi-skill-codebase-skill-builder/blob/main/skills/codebase-skill-builder/references/writing.md):
checking one skill must check the whole configured set. No upstream repository is
modified by this checker.
