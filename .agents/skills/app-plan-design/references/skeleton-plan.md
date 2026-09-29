# Plan skeleton

Contents: Title · Skeleton · What is particular to a plan

A plan says what will be built and why: which decisions stand, what is deliberately left out, the target state, and the order of the work. **The sections are content**: keep the ones the request fills, in this order, and renumber them. **The shaping inside each section is design** and stays, whatever is cut. Its Hungarian twin is `skeleton-plan.hu.md` (`SKILL.md`, step 2). The skeleton is written as `plan.mdx`, and `round-trip.md` ("The MDX document shape") says how a plan written through the Plan MCP carries it into `content.blocks`. Its opening callout keeps only the lines `SKILL.md` ("The frame") allows, and is cut when none applies.

## Title

`<topic glyph> <subject>`

## Skeleton

````mdx
---
title: "<topic glyph> <subject>"
brief: "<One sentence on what the plan is for.>"
---

<Callout id="opening" tone="info">

📌 **Status:** <state label> <One sentence: where the plan stands.>

🔗 **Fact base:** [📒 <subject>](<the register's link>)

</Callout>

## ⚡ 0. In short

<Callout id="in-short" tone="success">

- <topic glyph> **<A claim that stands alone.>** <One or two sentences.>

</Callout>

---

## 🗺️ 1. Scope and deliberate omissions

<Table id="s1-scope" columns={["In the request", "Where it is in the plan"]} rows={[
  ["<One item of the request>", "<The section or ID that covers it>"],
]} />

<Callout id="s1-left-out" tone="info">

✋ **Deliberately left out:**

- <topic glyph> **<Item>:** <why, and where it goes instead>

</Callout>

---

## 🧭 2. Decision log

<Table id="s2-decisions" columns={["#", "Decision", "Who decided"]} rows={[
  ["D1", "<A decision the user made, in their words where they matter>", "🟢 USER"],
  ["G1", "<Something the request fixes, a choice it states included: a constraint, a deadline, an owner, an approach>", "🟢 GIVEN"],
  ["P1", "<A proposal drawn from the decisions and givens>", "🔵 PROPOSAL <the IDs it follows from>"],
]} />

---

## 🔬 3. <The facts that shape the plan>

<One sentence naming, by ID, the few facts that drive most decisions.>

### 3.1 <All N facts, with source and consequence>

<Table id="s3-facts" columns={["#", "Fact", "Source", "What follows from it"]} rows={[
  ["F1", "<Fact>", "[<source>](<link>)", "➡️ <Consequence, citing the decision ID>"],
]} />

---

## <topic glyph> 4. <One section per area of the plan>

<The area's diagram, matrix or catalogue table, or two artefacts each under its own ### heading.>

<Callout id="s4-draft" tone="warning">

❗ **Draft:** <What has to happen before this part is final.>

</Callout>

### 4.1 User stories: US1–US<n>

<Table id="s4-stories" columns={["#", "As a…", "I want…", "because…", "✅ Acceptance"]} rows={[
  ["US1", "<glyph> <role>", "<what they want>", "<why>", "<A check anyone can run>"],
]} />

---

## 🛣️ 5. <Order of the work>

<Diagram id="s5-phases">

```html
<div class="diagram-panel" data-rough><div class="diagram-node">🧪 0. <measurements></div><div class="diagram-node"><glyph> 1. <phase></div><div class="diagram-node"><glyph> 2. <phase></div></div>
```

```css
.diagram-panel { display: flex; gap: 12px; }
```

</Diagram>

<Table id="s5-measurements" columns={["#", "What we measure", "Why", "State"]} rows={[
  ["S1", "<What is measured, and how>", "<The decision or section it settles>", "🔴 TO MEASURE"],
]} />

---

## ⚠️ 6. Risks and open decisions

<Table id="s6-risks" columns={["#", "Topic", "Proposal"]} rows={[
  ["K1", "<A risk, or an open decision a measurement or the work settles>", "<Proposed handling, or the measurement that settles it>"],
]} />

### ❓ Open questions

<QuestionForm id="open-questions" questions={[
  { "id": "<question id>", "title": "<An open decision the reader answers, as a question>", "mode": "single", "options": [
    { "id": "<option id>", "label": "<The option the plan proposes>", "detail": "<What choosing it changes>", "recommended": true },
    { "id": "<other option id>", "label": "<Another option>", "detail": "<What choosing it changes>" }
  ] }
]} />
````

## What is particular to a plan

- **The scope table maps each item of the request to its place in the plan, and the ✋ note gives each omission its reason.** A request item with no row shows as missing, and an omission with a reason is not mistaken for an oversight. **The scope table is in every plan, whatever else is cut**, because every request has at least one item to map, so the request always fills its section. A goal the request states goes on the opening callout's 🎯 line (`SKILL.md`, "The frame"), never into the scope section, which holds only the scope table and the ✋ note; that line gives the plan an opening callout when it would have none otherwise.
- **The decision log keeps the user's decisions apart from givens and proposals, and holds no other row or label**: decision rows carry 🟢 USER; given rows, what the request sets as fixed rather than a fact from a source, carry 🟢 GIVEN, green because the plan works within them rather than reopening them; proposal rows carry 🔵 PROPOSAL and the IDs they follow from. **A choice the request states about something the plan did not hold open is a given, as every choice in the first request is, and 🟢 USER is only for a decision the plan held open until the user settled it**: a proposal the user accepted, a question the user answered or a risk row the user settled, each as its own rule below says. What was open draws the line, never the wording, because a request fixes every choice it states the same way, however it words each one. A proposal keeps its label until the user accepts it; then only the label changes, to 🟢 USER, and the row keeps its `P` ID and the IDs it follows from, because the prose cites rows by ID (`design.md`, "Tables"). **A decision still open, such as one the request says is still to be made, is never a row in the log, under any ID or label**, because its one place is the next bullet's, and no state label marks it (`design.md`, "State labels").
- **An open decision goes in exactly one place**: a row under risks and open decisions, with its proposed handling, when a measurement or the work settles it, or a question in the `question-form` under `### ❓ Open questions`, with the proposal as its recommended option, when the reader is to answer it. Never in both, because nothing above that form lists its questions again, and never in `0. In short` either (`SKILL.md`, "The frame"). **A risk row whose topic is a decision the form asks, or whose proposal only points to the form, is a second place and is not written.**
- **A risk is stated once, in its row under risks and open decisions, and any other section cites its `K` ID instead of restating it** (`design.md`, "Tables"), because the row is what an update changes as a measurement comes back or the risk is settled, and a copy elsewhere goes on stating what the row no longer says. A ❗ **Draft:** callout on an area or a measurement says what that part waits on, such as the measurement that has to come back, and never what may go wrong or why, not even as a clause giving its reason; a ⚠️ callout stating a risk the risks table holds is a second place; and no callout under the risks table repeats one of its rows. The scope table's row for a risk the request names is not a second place: it maps the request's item to the `K` ID and adds nothing to the row.
- **A question the reader has answered becomes a decision row when the plan is next updated**: a new row with the next free `D` ID and 🟢 USER, and the question leaves the form, so the decision stands in one place. The form's schema has no answer field (`get-plan-blocks`, `format: schema`), so the answer comes from the request or from a comment on the plan (`get-visual-plan` returns a `comments` field); a question without an answer in either stays in the form. The ID is new because a question, unlike an accepted proposal, never had a row to keep. A form left with no question is removed with its `### ❓ Open questions` heading, because a form holds at least one question (`blocks.md`, "Question form").
- **An open decision in a risk row leaves the risks table when the plan is next updated after it is settled, and becomes a new row in the decision log**, so the decision stands in one place, and text that cited the `K` ID now cites the new ID. When the user settled it, such as by stating the choice in the request, the new row takes the next free `D` ID and 🟢 USER, as an answered question does. Otherwise, when its measurement or the work settled it, the new row takes the next free `P` ID, 🔵 PROPOSAL and the IDs it follows from, such as its measurement's `S` ID, because the user did not settle it; the user's acceptance then changes it as the decision-log bullet above says. The `K` rows that stay keep their IDs, because the prose cites rows by ID. A risks table left with no row is removed, because a table with no row carries nothing; the section heading above it goes only as the next bullet says.
- **The risks and open decisions section is removed once it holds neither a risks table nor a question form**, and the sections after it are renumbered, references to them included, because a plan keeps only the sections its content fills.
- **The facts come last in their section, under the sentence that names the ones that matter**, because Plan has nothing that folds them away (`design.md`, "Long content"). The table is there for checking.
- **User stories close the section they belong to, under their own `###` heading**, each with an acceptance a person can check, after the area's content (`design.md`, "Long content").
- **The order of the work is a phase diagram and a measurement table.** Each measurement's 🔴 label changes when its result comes back into the document, through a patch on the same `planId` (`round-trip.md`, "Changing a document").
