---
name: planning-checks
description: >-
  Four checks every plan passes before anyone sees it, and when its review
  stops. Load it as the first step, before gathering context, of any request
  to write or rewrite what tells later work what to do: implementation plan,
  breakdown into phases or units, tracker issue or its description, brief
  for another agent, fix round after review findings, test plan, design
  proposal. A brief or an issue needs it besides any other skill that covers
  that kind of document.
license: MIT
---

# Planning checks

A plan is any document that tells later work what to do: an implementation
plan, a phase breakdown, a tracker issue or its description, a brief for
another agent, a fix round, a test plan, a design proposal. **Run the four
checks below on the whole document before it is shown to anyone**, the user
or an agent, and run the first three again on the whole document after every
revision. Re-reading the lines a revision changed is check 3 on those lines,
not that rerun, and the text a fix round added, a reviewer's own wording
included, gets the same three checks as the rest. A check that covers only
the latest change, or only one aspect of the plan, leaves the next gap for
the next review to find. The aim is a full plan that is right the first time
it is shown, not one made right over many review rounds that each reveal
sloppy work.

Where the project sets its own rules for what numbers a plan may hold, what
it may gate on and how it cites its scope, or for what a brief carries,
those rules apply too. This skill adds the four checks and the stopping
point below, and replaces none of them.

## The four checks

1. **Trace both ways.** Map every acceptance criterion to the change that
   makes it true and to the test or check that proves it, then map every
   change back to the criterion it serves. A criterion with no test, or a
   change with no criterion, is a gap to fix before the plan is shown. A plan
   that names what to build without naming how each part is proven gets
   reviewed into shape one missing test at a time.
2. **Walk every actor through every action.** For each kind of user or caller,
   machine and agent callers included, and each action or path the plan
   touches, old data and edge states included, write down what the plan makes
   happen. A cell the plan is silent on is a gap. Checking who may do what
   answers one column of that grid, and the cell nobody walked is where the
   next review looks. Walk every planned test the same way: for the actor and
   state it names, the planned mechanism has to produce what it asserts and
   the test has to be able to observe it. What the document says about a
   mechanism in one place agrees with what it says about it everywhere else,
   or one of the two is wrong.
3. **Re-read every cited fact.** Right before the plan is shown, open, grep or
   run the source of each file:line, quote, identifier and claimed behaviour,
   at the version the plan cites, and correct what no longer matches. Nothing
   goes in from memory: a recalled fact is the one that has moved since, and
   every step built on it inherits the error.
4. **Get one independent review of the whole document.** Before the plan is
   shown, one or more reviewers who did not write it review the whole
   document in one round, never only the diff since the last version. Each
   defect class that review finds is swept across the whole document in one
   fix round, not fixed only where it was found, so the next review does not
   find the neighbour of the last fix. A finding about how one mechanism
   treats one actor has as its class every sentence and every test in the
   document about that mechanism, for every actor. How many reviewers that
   round takes and which model each runs on are decided as for any other
   delegated work; a session that cannot get a reviewer who did not write the
   plan says in its report that this review is still owed, so the plan is not
   shown as reviewed.

## When review stops

**Confirm every finding against its source before acting on it.** Open, grep
or run what the finding cites; a finding the source does not bear out is
dropped, and the report says so. A review can be wrong too, and a fix built on
a wrong finding writes the reviewer's error into the plan.

**After the one fix round, testing decides.** The findings of the rerun that
closes that round are fixed, the plan goes out, and a later finding, from a
reviewer or from a further rerun of the checks, is fixed only when a run of
the planned work or its tests measured it (in at least two of three runs),
when it is a regression, or when it would mislead on a real result.
Every other finding goes on the plan's list of known issues, which the report
to the user carries, so it is recorded rather than fixed. Without this stop
every round finds new faults, some of them the review's own, and the rounds
never end: a check can contain errors too, so more checking does not by
itself converge on a correct plan.
