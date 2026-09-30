# The page checker

`scripts/check_page.py` checks a draft against the rules of this skill that a script can decide from the document, its kind and its language, and, for an update, the document as it was, and, for a recap, the change it covers; a rule that needs judgement, such as whether a block is filler, is left to the reading in step 5 of `SKILL.md`, the step at which the checker runs.

- **The draft it reads is the MDX folder this skill writes**, in the form "The MDX folder" in `round-trip.md` gives. A recap written through the Plan MCP is saved first as `plan.mdx` in a new folder, named as that section says, in a temporary directory outside any repository, so it never lands in a commit. A plan written through the Plan MCP as blocks, a JSON block draft, is not run through the checker: it keeps the reading in step 5 of `SKILL.md` alone, which is then its whole check. An update of a document already in Plan that is made with `update-visual-plan` patches has no `plan.mdx` draft and is not run through the checker either. Each run reads the file as it is on disk, so a fix made to the draft is saved to that `plan.mdx` before the next run.
- **Run it with `python3`, Python 3.9 or later**; it needs nothing outside Python's standard library. `<skill directory>` is the absolute path of the directory `SKILL.md` is in, so the command works from wherever it is run:

  ```sh
  python3 <skill directory>/scripts/check_page.py <folder> --kind <kind> --lang <language>
  ```

- **`--kind` is the document's kind** (`SKILL.md`, step 2):

  | The document | `--kind` |
  | --- | --- |
  | A work plan, new or an update | `plan` |
  | A fact register | `register` |
  | A runbook | `runbook` |
  | A recap | `recap` |
  | Every other document: recipes, a how-to, an overview, meeting notes | `other` |

- **`--lang` is `en` for an English document and `hu` for a Hungarian one**, the document's language as "The frame" in `SKILL.md` decides it. A document in any other language is not run through the checker, because the checker knows only the English and the Hungarian labels and would report the document's translated labels as wrong.
- **An update passes the document as it was**: before the first edit, copy the document's `plan.mdx` to a file named anything but `plan.mdx` in a new temporary directory outside any repository, and add `--base <file>` to the command. A finding the document already had is left out, and `note: <n> findings also in --base were left out` on stderr says how many.
- **A recap passes the change it covers**: save `git show <sha>`, or the pull request's diff, to a file in a new temporary directory outside any repository, and add `--change <file>` to the command; the checker accepts `--change` with `--kind recap` only. `note: --change holds no diff` on stderr means the file holds no `diff --git` line, so the checks that read the change find nothing: save the change again.
- **Exit 0 means no findings and 1 means findings.** Each finding is one line, `<file>:<line>: <rule id> <what to change> [<skill file and line it rests on>]`, `<file>` being the `plan.mdx` the checker read and `<line>` counted in it, its first `---` being line 1.
- **Exit 2 means the command is wrong**, and the checker prints a `usage:` line or `error: cannot read …`: correct the command and run it again. **Exit 3 means the checker itself failed** (`error: checker failed: …`), and the run counts as none.
- **The checker is not run where no command can be run, where `python3` is missing or older than 3.9, or after an exit 3**, nor on a document in another language (above), nor on a plan written through the Plan MCP as blocks (above).
