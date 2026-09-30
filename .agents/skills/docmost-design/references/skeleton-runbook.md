# Runbook skeleton

Contents: Title · Skeleton · What is particular to a runbook

A runbook answers one practical question, often for an issue: how something is done now, which ways exist, and the exact steps. **The sections are content**: keep the ones the request fills, in this order, and renumber them. **The shaping inside each section is design**: whatever content a section keeps takes the shape the skeleton shows for it. A line, row or block inside a section holds content, so it is kept only when the request fills it, as the section is (`SKILL.md`, "Content and look are separate questions"). A Hungarian page is built from this skeleton's twin, `skeleton-runbook.hu.md`, and a page in any other language from the skeleton below (`design.md`, "Labels").

## Title

`<topic glyph> <subject>: <the question the page answers>`, or `<topic glyph> <ISSUE-KEY> · <subject>: <the question the page answers>` when the page is for an issue

## Skeleton

````markdown
:::info
📌 **What is this page for?** <The question it answers, in one sentence.>

🔗 **Issue:** [<ISSUE-KEY> · <issue title>](<issue URL>)
:::

## ⚡ 0. In short

:::success
- <topic glyph> **<A claim that stands alone, ending in a full stop, not a label ending in a colon.>** <One or two sentences.>
:::

---

## <the title's topic glyph> 1. <How the system works, as a question or a claim about its parts rather than its symptoms>

```mermaid
flowchart LR
  A["<glyph> <component>"] -->|"<what passes>"| B["<glyph> <component>"]
```

- 🔧 **<A part the request names, such as an endpoint>:** <what it does in the system, and the file that implements it where the request names one>
- 🔧 **<The next part, such as a service or a secret>:** <what it does in the system>
- ⚠️ **<A cause of failure or a limit the request names>:** <what goes wrong there>

---

## <topic glyph> 2. <The ways compared>

| Way | <What it covers> | Who does it | State |
| --- | --- | --- | --- |
| **<glyph> A) <way>** | <…> | <who> | ❌ <why it does not work now> |
| **<glyph> B) <way>** | <…> | <who> | ✅ <works; what only this way can do> |

:::info
🧭 **Recommendation:** <Which way for which case, and why.>
:::

---

## <topic glyph> 3. <What to collect first>

| Input | Format | Where it comes from | <This case's value> |
| --- | --- | --- | --- |
| **<name>** | <the shape a parser accepts> | <a command or a click path> | `<value>` |

:::warning
❗ **<The trap>:** <What the requested step loses, or which later requested step it breaks.>
:::

---

## 🛠️ 4. Step by step: <what is done>

1. <glyph> **<Step>:** <one sentence, with the example value>.
2. <glyph> **<Step>:** <one sentence>:

```yaml
<the exact snippet>
```

3. 🧪 **<A check the request names>:** <one sentence, with its precondition where the request gives one>

```bash
<the exact command>
```

✅ **Check:** <The expected output of the check, as the request names it.>

4. ✅ **<Final check>:** <one sentence>

```bash
<the exact command>
```

✅ **Check:** <The expected output, as the request names it.>

---

## 🆘 5. Escalation: <who takes over, and when>

- ⏱️ **When:** <The point the request names: a time limit, a check that still fails>
- 👤 **To whom:** <The person or role the request names, and how to reach them, where the request says>

---

## <topic glyph> 6. <A constraint only some readers hit>

<One or two sentences on who hits it and why.>

| <Item> | <Attribute> | <Attribute> |
| --- | --- | --- |
| `<value>` | <…> | <…> |

:::warning
⚠️ **<Limit>:** <What it blocks, and who can lift it where the request says.>
:::

---

## ⚠️ 7. Known gaps

| # | Gap | What to do |
| --- | --- | --- |
| H1 | ❌ <What is broken, and where it is configured> | <Who does what>, <ISSUE-KEY> |
| H2 | 🧷 <A gap another issue owns> | <ISSUE-KEY>; <the workaround until then> |
````

## What is particular to a runbook

- **How it works comes before what to do: one diagram of how the parts connect, a 🔧 bullet for each part, then a ⚠️ bullet for each edge.** A symptom, as a bullet led by ❌ for what the reader sees failing (`design.md`, "Glyphs and lead-ins"), or a first check may follow these bullets in the same section but never comes before them or in their place, because the bullets are what tells the reader why the steps that follow work.
- **A part is a piece of the system the request names**, such as an endpoint, a service or deployment, a secret or credential, a queue, a connection pool or a scheduled job; in notes written as symptoms and causes, whatever returns the errors, is inspected by a check, expires or runs out is one. The dashboard or alert channel a symptom shows up in, the view a check reads, and the tool or store a check or a fix goes through (a command-line client, a password manager item) are not parts, because they show or reach the failure rather than doing the work. One part, one bullet: the pods and the deployment that runs them are one part. A caller outside the system that the request names only through a path or an item (the provider sending the webhooks) may be a diagram node and gets no 🔧 bullet. A 🔧 bullet needs no file, and a part or a file the request does not name is never invented. Its 🔧 bullet says what the part does, in the request's words where it says, and otherwise only the role its name and place in the diagram give (`/webhooks/stripe` receives the webhooks), never a mechanism the request does not name; how it fails goes in a ⚠️ bullet and how to fix it in a step.
- **An edge is a cause of failure or a limit the request names, one ⚠️ bullet each, with what the request says goes wrong there, or else the symptom it causes.** A symptom, the place it shows up and a first check are not edges. The time after which the reader escalates is not an edge: it goes in the escalation section. Where the request names no edge there is no ⚠️ bullet, because an edge is never invented either.
- **Every part bullet opens with 🔧, whatever the part and whatever icon it carries in the diagram or the steps, and the section's heading takes the title's topic glyph, never 🔧**: 🔧 marks one part of the system (`design.md`, "Glyphs and lead-ins"), and the heading covers all of them, so 🔧 there reads as one more part.
- **The ways are compared in one table and the choice is an info callout.** A way is another method the request names for the same job; a cause of failure is an edge (section 1) and its fix is a step, never a row here, and where the request names one way the section is cut.
- **The inputs are collected before the steps**, in the skeleton's table from three inputs up and otherwise as `design.md` ("Steps") says: each value a step types or picks (a name, a namespace, an item to open), with its format, where it comes from and this case's value, so the steps never stop to look something up. A symptom, an alert or a check is not an input, and neither is what a check reads, such as a view, a dashboard or a log: a symptom or an alert goes in section 1, and a check and what it reads go in the step that runs the check.
- **The ❗ callout after the inputs names the requested content's own trap** (`SKILL.md`, "Content and look are separate questions") and is cut when there is none; the order the steps already give is not a trap.
- **Each step's snippet follows it at the left margin, and a ✅ final check closes the steps only when the request names a check to build it from** (`design.md`, "Diagrams and code" and "Steps"), as the skeleton's last step shows; a cause's own check keeps 🧪 even when it is the last step.
- **Steps for different causes stay in one numbered list, and each cause's first step names the cause in its bold lead-in** (**If the signing secret expired:**), so a reader never runs a fix for a cause they do not have.
- **The escalation section is filled only when the request names the path** for when the steps do not work: when to escalate, and to whom. Otherwise it is cut, like every section the request does not fill. It holds only what the request names; what to bring along or whom else to tell is filler unless the request says it.
- **A constraint that only some readers hit gets its own section before the gaps.**
- **Known gaps close the body when the request's question runs into them**: ❌ for what is broken now, 🧷 for what another issue owns, each with the issue that carries it where the request names one; an owner, a configuration place or a workaround the request does not name is left out, never made up.
