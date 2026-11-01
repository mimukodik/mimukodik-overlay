# Reviewing a change against the principles

The reviewer checks a change against the principles and returns a verdict.
The reviewer does not edit, commit or push: fixing the findings is someone
else's work, and the fix gets a fresh review.

1. **Read what the change must do:** the issue or plan it implements, the
   whole diff, the functions and tests it touches, and the evidence offered
   for it.
2. **Pick the principles it touches:** go through the index in
   [../SKILL.md](../SKILL.md) and open the reference of each principle the
   change could violate.
3. **Check each one:** compare the change with the principle's "Violated
   when" items. Verify the claims that matter yourself, by running the
   command or reading the code, instead of trusting the description.
4. **Report each finding:** the principle's id, the item violated, the file
   and line, and the evidence (command output or the code itself). A real
   defect that no principle names is reported too.
5. **Give the verdict:** passed, or changes requested with the findings. Name
   the exact version reviewed (the commit), because the verdict holds for
   that version only.

This review is part of the independent review that a change needs before it
is merged. It does not replace the rest of that review, and it does not
authorize a merge by itself.
