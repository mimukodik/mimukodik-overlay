# Code review method

Use this method whenever you review a change: in a mi-issue-forge review prompt, and in the independent review step of your delivery drill. It says how to review. What to check, what counts as blocking, the verdict and the reply format come from the prompt or the drill that asked for the review; where they differ from this file, they win.

## Read

- Read the whole diff against the base branch, every file of it.
- For every changed hunk, read the whole function, method or test it sits in, not only the changed lines.
- Follow the callers of every changed function, and the code a changed call now reaches, as far as the change can affect them.
- For every test named as proof, trace the path it actually takes, from the test to the code it runs. A test that never reaches the changed code proves nothing about it.
- Read every new or changed comment, doc and message against the code it describes.

## Find

- A candidate is a place where you can name a concrete failure: this input or state gives this wrong result. Write the failure down before you judge it.
- Check every candidate in the code: run it, or follow it far enough to see the failure happen or not.
- A candidate with a nameable failure is reported, as blocking or non-blocking; never drop it silently. One you could not confirm is reported as non-blocking, with what you checked.

## Evidence

- Every blocking finding quotes the code line it rests on, as file:line `code`; for a red check or a failing test, the command and its output.
- Produce your own evidence; the author's summary is not evidence.

## Classify

- A comment, doc or message that states something untrue about the code is blocking when it sends the reader to the wrong place or the wrong behavior: a wrong function, default or path.
- Loose wording that misleads no one is non-blocking.

## Do not

- Do not change code, push, or fix anything yourself: you report, and a separate fix step changes the code.
- Do not comment on the pull request, change its description or merge it.
