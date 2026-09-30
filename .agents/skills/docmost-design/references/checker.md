# The page checker

`scripts/check_page.py` checks a draft against the rules of this skill that a script can decide from the page, its kind and its language; a rule that needs judgement, such as whether a block is filler, is left to the read-down in step 5 of `SKILL.md`, the step at which the checker runs.

- **Save the draft as an import file** in a temporary directory outside any repository, so it never lands in a commit, in the form "The import file" in `round-trip.md` gives: `# ` and the title as it goes in `title`, glyph included, on the first line, then the body string unchanged. Each run overwrites the same file with the current draft: the `-2`, `-3` naming there is for the file handed to the user, not for this one.
- **Run it with `python3`, Python 3.9 or later**; it needs nothing outside Python's standard library. `<skill directory>` is the absolute path of the directory `SKILL.md` is in, so the command works from wherever it is run:

  ```sh
  python3 <skill directory>/scripts/check_page.py <draft file> --kind <kind> --lang <language>
  ```

- **`--kind` is the page's kind**, and never `other`, which is for files that are not Docmost pages and leaves out rules a page's kind runs, the `0. In short` rules among them:

  | The page | `--kind` |
  | --- | --- |
  | A plan, a fact register or a runbook (`SKILL.md`, step 2), in either language, whether new, an update of an existing page, or a rework of an existing page or of text the request gives | `plan`, `register` or `runbook` |
  | An update or rework of any other page, existing or given as text in the request | `rework` |
  | Every other page: recipes, a how-to, an overview, meeting notes | `how-to` |

- **`--lang` is `en` for an English page and `hu` for a Hungarian one**, the page's language as "The frame" in `SKILL.md` decides it. A page in any other language is not run through the checker, because the checker knows only the English and the Hungarian labels and would report the page's translated labels as wrong.
- **Exit 0 means no findings and 1 means findings.** Each finding is one line, `<draft file>:<line>: <rule id> <what to change> [<skill file and line it rests on>]`, its line counted in the saved file, the title being line 1.
- **Exit 2 means the command is wrong**, and the checker prints a `usage:` line or `error: cannot read …`: correct the command and run it again. **Exit 3 means the checker itself failed** (`error: checker failed: …`), and the run counts as none.
- **The checker is not run where no command can be run, where `python3` is missing or older than 3.9, or after an exit 3**, nor on a page in another language (above).
