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
Path-shaped tokens also need a checkout assertion. Filename conventions,
configuration keys, dependency/action/image identifiers, quoted diagnostics and
runtime URLs describe other domains. A relative Markdown destination remains an
assertion even when its label or surrounding text describes one of those domains.

The three additional nonassertion class rules are:

- **Examples:** wildcard citations containing `*`, explicit filename categories, configuration keys/selectors, and documented empty or invalid query examples describe syntax, not checkout presence.
- **Diagnostics:** fenced `text` output and explicitly historical quotations record observations, not current path assertions.
- **Generated outputs:** only the output occurrence directly declared as written/created/generated/produced by a named inline command is exempt, because that command creates it after checkout; other missing paths, including inputs under output-looking directories, remain unresolved.

For concrete paths without `*`, explicit Read/Open/Check instructions, root-relative assertions and relative Markdown destinations still require a resolving path. These rules contain no per-path exclusions; three class fixtures retain missing-path controls. Contextual source citations use full repository-relative paths instead of adding more binding heuristics.

Paths default to the repository root. An explicit containing directory, a full
target in the same paragraph, a command's cwd option, or an explicit glob-root
declaration can bind an abbreviation. Ordinary citations in another section do
not create document-wide aliases. Conflicting bindings stay unresolved; a matching
basename elsewhere in the tree never establishes a binding. List items delimit
paragraph context independently.
Explicit skill scopes and structured source/config catalogues also declare file
identities. A directory enumeration or copy-source declaration carries only its
listed names within that heading; a named directory default applies only where
the prose ties the reference to that exact key. A literal bare catalogue entry
keeps its declared root identity when other entries share its basename. Exact
filename definitions in headings or bold labels establish the named file; an
ordinary citation does not. A fully cited target can also qualify its containing
directory abbreviation, and a declared glob binds only its explicitly listed
matching filenames. Explicit possessives bind to the named local container,
including its enumerated copied files.

For a cited source, the checker can read static COPY, relative import, config
pattern/asset and forwarding-wrapper cwd declarations. Wrapper context applies
only to actual command arguments; explicit same-repository checkout roots in
workflows distinguish a checkout location from a tracked subdirectory. It does not execute that
source. These bindings validate the specified target and fail when it is absent,
even if an unrelated file shares its name. Config-table output cells bind to their own source column. Common filenames
under explicitly shared generator outputs must exist in every declared output;
a local client qualifier selects its named output.
Generic persona command examples need
an explicit repository attribution; their host repository is not that attribution.

The remaining scope is pnpm package scripts; and Node/pnpm version claims. Repository trees
and blobs come from GitHub, pinned to the printed tree revision; this overlay uses the
current checkout. Commands are never executed. GitHub 403/404 prints
`target unreadable: <repo>` and excludes that target's references from unresolved
and stale counts. Other API failures stop the check.

Hosted CI checks every configured target it can read, including public MiBolt.
Repository visibility and the active credential determine which targets are
readable. Private targets that the credential cannot read report as
`target-unreadable` without failing the job. No access expansion is part of this
parser change; BER-1844's original delivery accepted overlay-only enforcement.
Follow-up trackers are [BER-2012](https://linear.app/3px/issue/BER-2012)
(cross-repository CI credentials), [BER-2013](https://linear.app/3px/issue/BER-2013)
(MiBolt skill drift), and [BER-2014](https://linear.app/3px/issue/BER-2014)
(references skipped inside “to avoid…” and “cannot…” sentences). The BER-2014
parser should-fix is deferred to that issue and is not changed in this slice.

Generated outputs require the generating command in the skill text, immediately
followed by its output verb and the cited path. A generic "generator" or "run",
a build directory name, and a declaration elsewhere in the document do not exempt
a path. Inputs and later uses remain checked, as do explicit Read/root/Markdown
assertions. Machine paths are outside this check. Extracting references from headings,
frontmatter and general code-block command correctness are deferred. Two narrow
command regressions are checked: recommending raw `pnpm test:fast` for agent-native,
and recommending `gh pr merge --admin`. Existing negative prohibitions are not
recommendations. Node 22/pnpm 10 claims fail when the target pins newer versions;
lookalike words and legitimate path segments retain their ordinary meaning.

Output reports skill/persona/Markdown source counts and the three evidence outcomes:
`resolved`, `unresolved`, `target-unreadable`. Missing references name the source
file, line and reference. Separate baseline counts are `new`, `known`, `stale`. Either new or stale entries fails. Keys are only
`(file, reference)`, so moving a line does not churn the baseline. More than 200
unique unresolved entries stops the run and prints per-skill counts for a scope
decision. Do not edit pinned skill distributions to satisfy this checker.
The initial baseline is empty. Unreadable targets are never baseline entries.
The checker scans the whole configured set; only readable targets can fail the
PR. Enforcement for an unreadable private repository needs a credential that can
read it, a separate access decision for Greg.
The checker does not guess a working directory or run a generator or install
dependencies to make a generated output appear in a fresh checkout.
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

The nine vendored `mibolt-*` skills have `null` targets: they are verbatim pins of `mimukodik/mi-bolt`, which owns their drift. Overlay checks stay disabled until [BER-715](https://linear.app/3px/issue/BER-715/pixi-does-not-load-the-agent-config-of-the-repository-it-works-in) deletes the copies. The mapping records this reason; the pins and their distribution hashes remain unchanged.

In generic delivery/persona guidance, a list item beginning with `<repo>:` or `<repo> and <repo>:` scopes its paths to the labelled repositories, including continuation lines. A label resolves through a configured repository or an explicit qualified repository name in the same document; disabled vendored targets do not erase those explicit names. Unknown or ambiguous owners are not guessed. The label takes precedence over incidental repository mentions inside that item.
