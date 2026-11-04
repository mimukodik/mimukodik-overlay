# mi-issue-forge: rules for changing this workflow

These rules apply to every change under `workflows/mi_issue_forge/` and to its
tests and golden files. `README.md` describes the workflow itself.

## Prompt changes

A prompt is any text of the forge that an agent receives:

- `prompts.py` (every role's prompt and the shared blocks);
- `anthropic_texts.py` (the Anthropic texts the prompts quote);
- the repair prompt (`prompts.repair_prompt`);
- every other message the workflow sends to an agent, for example a person's
  answer, a comment or a schema description put into a prompt.

A change to any of them is a prompt change, also a one-word fix. The golden
files under `workflows/tests/golden/mi_issue_forge/prompts/` and the
`*-prompt-*` files under `story/` show the effect; a diff there means a prompt
changed.

1. Every prompt change is reviewed by at least two models from two different
   vendors. Neither of them may be the model that wrote the change.
2. The pull request description lists the reviewers (model and vendor) and
   every finding with how it was handled: changed (and how), or not changed
   (and why).

## Releasing a change

Releasing a change of this workflow to the berek cluster uses the
`forge-rollout` skill of the `mi-issue-forge` plugin. This is mandatory: the
porta, berek values and overlay pull requests of a release are merged
through its steps. The plugin is installed from the marketplace in
`mimukodik/mi-skill-mi-issue-forge`.

The steps run in this order:

1. `off`: set the forge mode off on berek main.
2. `porta <pr>`: merge a porta pull request into `deploy`, then wait for its
   images.
3. `berek-values <pr>`: merge a berek values pull request.
4. `overlay <pr>`: merge one mimukodik-overlay pull request, then wait until
   the api-rs repo cache holds it.
5. `restore <mode>`: set the forge mode back.

`status` only reads. Without `--execute` every step is a dry run.
