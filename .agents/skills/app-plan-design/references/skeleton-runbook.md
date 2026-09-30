# Runbook skeleton

Contents: Title · Skeleton · What is particular to a runbook

A runbook answers one practical question, often for an issue: how something is done now, which ways exist, and the exact steps. **The sections are content**: keep the ones the request fills, in this order, and renumber them. **The shaping inside each section is design** and stays, whatever is cut. Its Hungarian twin is `skeleton-runbook.hu.md` (`SKILL.md`, step 2). The skeleton is written as `plan.mdx`, and `round-trip.md` ("The MDX folder") says how a plan written through the Plan MCP carries it into `content.blocks`. Its opening callout keeps only the lines `SKILL.md` ("The frame") allows, and is cut when none applies.

## Title

`<topic glyph> <subject>: <the question the document answers>`, or with `<prefix> · ` before the subject where `SKILL.md` ("The frame") allows a prefix.

## Skeleton

````mdx
---
title: "<topic glyph> <ISSUE-KEY> · <subject>: <the question the document answers>"
brief: "<The question it answers, in one sentence.>"
---

<Callout id="opening" tone="info">

🔗 **Issue:** [<ISSUE-KEY> · <issue title>](<issue link>)

</Callout>

## ⚡ 0. In short

<Callout id="in-short" tone="success">

- <topic glyph> **<A claim that stands alone.>** <One or two sentences> (<the ID of the row it rests on, if any>).

</Callout>

---

## <topic glyph> 1. <How it works, as a question or a claim>

<Diagram id="s1-how">

```html
<div class="diagram-panel" data-rough><div class="diagram-node"><glyph> <component><br><span class="diagram-muted"><the file behind it></span></div><span class="diagram-pill"><what passes> →</span><div class="diagram-node"><glyph> <component><br><span class="diagram-muted"><the file behind it></span></div></div>
```

```css
.diagram-panel { display: flex; gap: 12px; align-items: center; }
```

</Diagram>

- 🔧 **<Mechanism>:** <what it does, with the file that implements it>
- ⚠️ **<Edge>:** <what goes wrong there, and what it does not break>

---

## <topic glyph> 2. <The ways compared>

<Table id="s2-ways" columns={["Way", "<What it covers>", "Who does it", "State"]} rows={[
  ["<glyph> A) <way>", "<…>", "<who>", "❌ <why it does not work now>"],
  ["<glyph> B) <way>", "<…>", "<who>", "✅ <works; what only this way can do>"],
]} />

<Callout id="s2-choice" tone="decision">

🧭 **Recommendation:** <Which way for which case, and why.>

</Callout>

---

## <topic glyph> 3. <What to collect first>

<Table id="s3-inputs" columns={["Input", "Format", "Where it comes from", "<This case's value>"]} rows={[
  ["<name>", "<the shape a parser accepts>", "<a command or a click path>", "`<value>`"],
]} />

<Callout id="s3-trap" tone="warning">

❗ **<The trap>:** <What breaks a later step if it is missed.>

</Callout>

---

## 🛠️ 4. Step by step: <what is done>

1. <glyph> **<Step>:** <one sentence, with the example value>.
2. <glyph> **<Step>:** <one sentence>:

```yaml
<the exact snippet>
```

3. 🧪 **<Local check>:** (<its precondition>)

```bash
<the exact command>
```

4. ✅ **<Final check>:**

```bash
<the exact command>
```

<The expected output, and what the reader sees once it holds.>

---

## 🆘 5. Escalation: <who takes over, and when>

- ⏱️ **When:** <The point the request names: a time limit, a check that still fails>
- 👤 **To whom:** <The person or role the request names, and how to reach them, where the request says>

---

## <topic glyph> 6. <A constraint only some readers hit>

<One or two sentences on who hits it and why.>

<Table id="s6-constraint" columns={["<Item>", "<Attribute>", "<Attribute>"]} rows={[
  ["`<value>`", "<…>", "<…>"],
]} />

<Callout id="s6-limit" tone="warning">

⚠️ **<Limit>:** <What it blocks, and who can lift it.>

</Callout>

---

## ⚠️ 7. Known gaps

<Table id="s7-gaps" columns={["#", "Gap", "What to do"]} rows={[
  ["H1", "❌ <What is broken, and where it is configured>", "<Who does what>, <ISSUE-KEY>"],
  ["H2", "🧷 <A gap another issue owns>", "<ISSUE-KEY>; <the workaround until then>"],
]} />
````

## What is particular to a runbook

- **How it works comes before what to do**: one diagram, then 🔧 bullets naming the file behind each claim and a ⚠️ bullet for the edge.
- **The ways are compared in one table, and the choice is a `decision` callout led by 🧭.**
- **The inputs are collected before the steps**, each with its format, where it comes from and this case's value, so the steps never stop to look something up.
- **Each step's snippet follows it at the left margin, and the last step is a check** with its command and expected output.
- **The escalation section is filled only when the request names the path** for when the steps do not work: when to escalate, and to whom. Otherwise it is cut, like every section the request does not fill. It holds only what the request names; what to bring along or whom else to tell is filler unless the request says it.
- **A constraint that only some readers hit gets its own section before the gaps.**
- **Known gaps come last when the request's question runs into them**, above the open questions when there are any: ❌ for what is broken now, 🧷 for what another issue owns, each with the issue that carries it.
