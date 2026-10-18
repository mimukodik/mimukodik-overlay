## Steps to reproduce
- Start: <full URL or screen name>
- Signed in as: <role or test account> | Not signed in
- Preconditions: <setting = value; setting = value> | None
1. <one action, with the exact label of what to click or the exact text to type>
2. <one action>

## Actual result
<one sentence; quote any visible text exactly>

## Expected result
<one sentence; quote any visible text exactly>

## Environment
- Seen in: <local | staging | production>, on <YYYY-MM-DD>
- Reproduced on: <local | staging> | Not reproduced: <reason>
- Version: <tag or deploy name> (<SHA>)
- Browser / device: <name and version> | Not relevant

## Frequency
<n> of <m> reproduction attempts

## Impact
- Severity: <Blocker | Major | Minor | Cosmetic; pick the first that matches: Blocker = the main flow cannot be completed; Major = the main flow ends with a wrong result, or can be completed only with a workaround; Minor = only a flow outside the main flow is affected; Cosmetic = only the appearance is wrong>
- Who: <which users or roles>
- Workaround: <how users get around it> | None

## Reproduction evidence
<link to the video of the bug, made before any fix> | Not recorded: <reason>

## Root cause
- Location: <repo-relative path>:<line> @ <SHA> `<quoted code>`; one line per location
- Why it fails: <one or two sentences>
- Confidence: Confirmed — <command and output | failing test> | Hypothesis

## Fix approach
1. <repo-relative path> — <the change>

## Regression test
- Test: <repo-relative path> › <test name>
- Asserts: <what it checks>
- Must fail on: <SHA>