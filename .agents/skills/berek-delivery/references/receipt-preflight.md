# Evidence ready for review

Apply this to substantial verification receipts, not as paperwork for every
small change. The implementer owns preflight; independent review still judges
behavior, dependency closure and whether the evidence supports acceptance.

For each material claim, identify its artifact, producing command, candidate
and reference inputs, observed result and limitation. Before handoff:

- Pin the product revision and tree in the receipt. Record relevant source,
  lockfile and artifact hashes; resolve them against the actual committed
  inputs. A matching hash alone does not prove behavior. The receipt is the
  PR body's Verification section and the issue handoff comment, not a
  commit: add no receipt-only commits, and write to the repository's
  learnings register only for a durable finding.
- Make commands executable from the stated cwd. Use the repository's checked
  runtime entry point, including package lifecycle and native-addon commands.
  Record the effective runtime; a prepared shell elsewhere is not inherited
  setup. If no entry point exists and setup has failed repeatedly, replace the
  repeated setup with a small checked command when tooling edits are within
  the authorized scope; a read-only review should recommend that change.
- Check that the artifact proves the claim. Ordinary build trees,
  post-prepack output and package listings have different boundaries. Browser
  receipts identify the candidate, exercised state and viewport; visually
  inspect screenshots and limit claims to what was actually exercised.
- Confirm nonzero test selection and required prerequisites. Name skipped,
  mocked or untested boundaries. Keep outputs outside compared inputs when
  the proof requires immutable inputs.
- Run the repository's applicable formatter and artifact-integrity checks
  before review. Preserve immutable artifact bytes outside the tree: raw
  logs and outputs go to the CI run's artifacts, a PR attachment or the
  repository's ignored scratch directory. The short receipt with revisions,
  commands, results, limits and hashes goes in the PR body; commit neither
  the receipt nor the log bytes. Use an explicit narrow formatter exclusion
  when necessary, not a broad exemption for source files.

Prefer existing commands for mechanical checks. Do not build a generic receipt
framework to validate prose or rerun expensive proof merely to fill a template.
An early proof-mechanics check establishes that the method can run, not that
the unfinished product has passed final acceptance.

A command handed to a human that touches a credential or cannot be undone is
dry-run first against a throwaway or a no-secret probe; state what the dry
run showed. An unverified payload shape can fail loudly (a wrong envelope) or
consume a single-use credential before anyone notices (BER-150).
