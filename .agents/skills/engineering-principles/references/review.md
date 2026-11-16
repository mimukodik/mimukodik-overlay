# Reviewing a change against the principles

The reviewer checks a change against the principles and returns a verdict.
A probe the review needs, such as temporary logging or a negative control,
runs in a scratch copy or is removed afterwards, and is never committed.

1. **Read what the change must do:** the issue or plan it implements, the
   whole diff, the functions and tests it touches, and the evidence offered
   for it.
2. **Pick the principles it touches:** go through the index in
   [../SKILL.md](../SKILL.md) and open the reference of each principle the
   change could violate.
3. **Check each one:** compare the change with the principle's "Violated
   when" items. Verify the claims that matter yourself instead of trusting
   the description: read the code, or run a probe. Where the delivery
   procedure reserves heavy commands such as tests and builds for the
   coordinator, name the command and read its output instead of starting
   it.
4. **Report each finding:** the principle's id, the item violated, the file
   and line, and the evidence (command output or the code itself). A real
   defect that no principle names is reported too.
5. **Give the verdict:** passed, or changes requested with the findings. Name
   the exact version reviewed (the commit). The verdict holds for that
   commit's patch only; a later head needs the review that
   `evidence-bound-to-the-exact-version` sets for what changed.

This review is part of the independent review that a change needs before it
is merged. It does not replace the rest of that review, and it does not
authorize a merge by itself.

When a workflow coordinates the run, its own procedure decides who reviews
and who fixes; the principles still set what the change must meet.

For delivery, write the [berek verdict file](../../berek-delivery/references/review-and-verdict.md).
