# Plan skeleton

Contents: Title · Skeleton · What is particular to a plan

A plan says what will be built and why: which decisions stand, what is deliberately left out, the target state, and the order of the work. **The sections are content**: keep the ones the request fills, in this order, and renumber them. **The shaping inside each section is design** and stays, whatever is cut. Its Hungarian twin is `skeleton-plan.hu.md` (`SKILL.md`, step 2). The skeleton is written as `plan.mdx`, and `round-trip.md` ("The MDX folder") says how a plan written through the Plan MCP carries it into `content.blocks`. Its opening callout keeps only the lines `SKILL.md` ("The frame") allows, and is cut when none applies.

## Title

`<topic glyph> <subject>`, or `<topic glyph> <prefix> · <subject>` where `SKILL.md` ("The frame") allows a prefix.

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

- <topic glyph> **<A claim that stands alone.>** <One or two sentences> (<the ID of the row it rests on, if any>).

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
  ["D1", "<A decision the plan held open until the user settled it, in their words where they matter>", "🟢 USER"],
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

<Table id="s5-measurements" columns={["#", "What we measure", "Why", "Result", "State"]} rows={[
  ["S1", "<What is measured, and how, where the request says>", "<The decision or section it settles>", "–", "🔴 TO MEASURE"],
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

- **The scope table maps each item of the request to its place in the plan, and the ✋ note gives each omission its reason.** A request item with no row shows as missing, and an omission with a reason is not mistaken for an oversight. **The scope table is in every plan, whatever else is cut**, because every request has at least one item to map, so the request always fills its section. A goal the request states goes on the opening callout's 🎯 line (`SKILL.md`, "The frame"), never into the scope section, which holds only the scope table and the ✋ note; that line gives the plan an opening callout when it would have none otherwise. An update's request adds no row to the scope table, which maps the request the plan was written for; a row whose item the update settles changes only as the update bullets below say.
- **The decision log keeps the user's decisions apart from givens and proposals, and holds no other row or label**: decision rows carry 🟢 USER; given rows, what the request sets as fixed rather than a fact from a source, carry 🟢 GIVEN, green because the plan works within them rather than reopening them; proposal rows carry 🔵 PROPOSAL and the IDs they follow from. **A choice the request states about something the plan did not hold open is a given, as every choice in the first request is, and 🟢 USER is only for a decision the plan held open until the user settled it**: a proposal the user accepted, a question the user answered or a risk row the user settled, each as its own rule below says. What was open draws the line, never the wording, because a request fixes every choice it states the same way, however it words each one. A proposal keeps its label until the user accepts it; then only the label changes, to 🟢 USER, and the row keeps its `P` ID and the IDs it follows from, because the prose cites rows by ID (`design.md`, "Tables"). A proposal the user accepts with a change is a new decision: a new `D` row with 🟢 USER states what the user chose and names the proposal it replaces, such as "in place of P2", and the proposal row keeps its text and label. **A decision still open, such as one the request says is still to be made, is never a row in the log, under any ID or label**, because its one place is the next bullet's, and no state label marks it (`design.md`, "State labels").
- **An open decision goes in exactly one place**: a row under risks and open decisions, with its proposed handling, when a measurement or the work settles it, or a question in the `question-form` under `### ❓ Open questions`, with the proposal as its recommended option, when the reader is to answer it. Never in both, because nothing above that form lists its questions again, and never in `0. In short` either (`SKILL.md`, "The frame"). **A risk row whose topic is a decision the form asks, or whose proposal only points to the form, is a second place and is not written.**
- **A risk is stated once, in its row under risks and open decisions, and any other section cites its `K` ID instead of restating it** (`design.md`, "Tables"), because the row is what an update removes once the risk is settled, and a copy elsewhere goes on stating it after the row is gone. A ❗ **Draft:** callout on an area or a measurement says what that part waits on, such as the measurement that has to come back or a question under `### ❓ Open questions`, named by that heading and never with its options, and never what may go wrong or why, not even as a clause giving its reason; a ⚠️ callout stating a risk the risks table holds is a second place; and no callout under the risks table repeats one of its rows. The scope table's row for a risk the request names is not a second place: it maps the request's item to the `K` ID and adds nothing to the row.
- **A question the reader has answered becomes a decision row when the plan is next updated**: a new row with the next free `D` ID and 🟢 USER, never 🟢 GIVEN, even when the answer arrives in the request, because the plan held the question open (the decision-log bullet above); and the question leaves the form, so the decision stands in one place. The form's schema has no answer field (`get-plan-blocks`, `format: schema`), so the answer comes from the request or from a comment on the plan (`get-visual-plan` returns a `comments` field); a question without an answer in either stays in the form. The ID is new because a question, unlike an accepted proposal, never had a row to keep. A new `D` row goes after the log's last `D` row, or first when the log has none, and a new `P` row after its last `P` row, or last when it has none, the template's order (`D`, `G`, `P`), and a removed `K` ID is never given to a new risk, so a search for it still finds nothing. A form left with no question is removed with its `### ❓ Open questions` heading, because a form holds at least one question (`blocks.md`, "Question form").
- **A risk row, an open decision or a risk alike, leaves the risks table when the plan is next updated after it is settled, and becomes a new row in the decision log that states it as settled**, so the decision stands in one place: an open decision is settled once it is made, and a risk once every measurement its "Proposal" cell names has come back 🟢 VERIFIED or the work it names shows the risk will not happen, or once the user accepts or drops it. When the user settled it, by stating a choice about it in the request or a comment rather than only reporting a result, the new row takes the next free `D` ID and 🟢 USER, as an answered question does. Otherwise, when its measurement or the work settled it, the new row takes the next free `P` ID, 🔵 PROPOSAL and the IDs it follows from, the measurement's `S` ID among them where a measurement settled it, because the user did not settle it; the user's acceptance then changes it as the decision-log bullet above says. A measurement whose only purpose was the risk the user settled keeps its row and 🔴 TO MEASURE unless the request drops it, and a request that drops it removes the row with its citations. **The removal and the new row are one change**: a settled `K` row is never kept in the risks table, relabelled or reworded, and never removed without its new row, because a kept row goes on stating as open what is settled, and a removed one with no row loses the decision. The `K` rows that stay keep their IDs, because the prose cites rows by ID. A risks table left with no row is removed, because a table with no row carries nothing; the section heading above it goes only with the whole section, as a bullet below says.
- **The same update re-points every citation of the removed `K` row or of the answered question to the new row's ID**, wherever it sits: the scope table's "Where it is in the plan" cells, the IDs another decision row follows from, a fact's consequence, a measurement's "Why" cell, `0. In short`, a section's opening sentence, and any other sentence, table cell, callout or diagram label, a pointer to `### ❓ Open questions` for the answered question included. The old ID does not stay beside the new one, and the measurement's `S` ID does not stand in for the new ID, because the `S` row says what was measured and the new row what it settled. Text the update adds cites the new ID as well, so a search of the finished plan for the removed `K` ID finds nothing.
- **The risks and open decisions section is removed, with the `---` rule above its heading, once it holds neither a risks table nor a question form**, and the sections after it are renumbered, references to them included, because a plan keeps only the sections its content fills. A reference to the removed section itself is re-pointed to the row that now holds what it pointed at, as the re-pointing bullet above says.
- **An update changes only what the request asks for or settles, and what the rules in this file require of it**: the decision-log rows the bullets above add and the rows and questions they remove, and no other row the request does not ask for, such as a fact row stating a returned result, because the result has its own cell (the order-of-work bullet below) and a copy elsewhere goes on stating it once the measurement is repeated; the label of a proposal the user accepted, the tables, forms and sections those leave empty, the sections renumbered after them and the references to those sections, the citations it re-points, the "Result" and "State" cells of a measurement whose result came back (the order-of-work bullet below), a "Result" column added before "State" when a result comes back to a measurement table that has none, with `–` in every row without a result, because the result has no other cell; in `0. In short`, where the plan has it, each bullet that names a settled item, rewritten to state how it was settled, and a new bullet, after the callout's last, for each item the update settles that no bullet names, the rewritten and the new bullets alike stating their claim so it stands alone and ending in parentheses with the ID of the decision-log row the update wrote or relabelled for what it names, such as `(D1)`, or, where it wrote none, the `S` ID of the measurement it names, because that callout hands over everything in the plan but its open questions and open decisions and is read without the tables (`SKILL.md`, "The frame"); the ⚠️ bullet that said a picture was missing, where the update adds that picture, and the numbers of the `###` headings an added picture shifts in its section, with the references to them (`design.md`, "Design format"); and any text other than `0. In short` whose claim is that the settled item is still open or not yet known, wherever it sits: the `brief`, the 📌 status line, a heading, a table cell, a ✋ note or a ❗ **Draft:** callout. A ❗ **Draft:** callout that waits on the settled item alone goes; one that still waits on something else drops the settled item and keeps the rest of its text word for word; any other such text is rewritten to say the item is settled, changing only the words that call it open or not yet known, and a heading keeps its number and glyph, because it goes only with its whole section, and a heading that is a template's label, such as `⚠️ <n>. Risks and open decisions`, keeps it (`design.md`, "Labels"). Text outside `0. In short` that names the item as a step, a condition or a requirement, such as "the team closes S1", "phase 2 starts once S1 is closed" or "S1 is measured before phase 2", keeps its text, because it stays true once the item is settled. A decision-log row is never rewritten to say an item is settled or done, because each row there states a decision, a given or a proposal, never that something is awaited, and neither is a fact row, because it states what its source says, not where the plan stands. Everything else keeps its text word for word, in a block the update changes as in any other: each row, cell, column name, heading, diagram label and sentence, because a reader who has read the plan before trusts what an update did not name; text the update touches only because it cites a removed ID or the answered question changes that citation, and a word naming the cited row's kind that no longer fits, which is replaced by the new row's kind, such as "risk" by "proposal" before what is now a `P` ID, and nothing else, even where the settled decision would let its claim be put differently.
- **The facts come last in their section, under the sentence that names the ones that matter**, because Plan has nothing that folds them away (`design.md`, "Long content"). The table is there for checking.
- **User stories close the section they belong to, under their own `###` heading**, each with an acceptance a person can check, after the area's content (`design.md`, "Long content").
- **The order of the work is a phase diagram and a measurement table.** Each measurement's 🔴 TO MEASURE label changes when its result comes back into the document, through a patch on the same `planId` (`round-trip.md`, "Changing a document"), or in the folder's own `plan.mdx` where the plan is an MDX folder. "What we measure" keeps its text, the result goes into the "Result" cell as a phrase or one sentence, and the "State" cell holds the label alone, verbatim (`design.md`, "State labels"), because the result has its own cell: 🟢 VERIFIED when the whole measurement is done and its result lets the plan go ahead as it has it on what its "Why" cell names, 🔴 DISPROVED when it is done and its result does not, and 🟡 PARTLY while only part of it is done, whatever that part shows, because the label tells the reader whether the plan still holds, not whether a risk came true. A measurement that comes back 🟢 VERIFIED is a settled item for the update bullet above, whether or not it settles a `K` row, because what waits on it may now go ahead. Under 🟡 PARTLY the "Result" cell holds only the part that came back, because "What we measure" still names the whole and the label says the rest is to come, and no ❗ **Preliminary:** callout is added for it, because the label already marks the result as unfinished. The result is stated once, in that cell: the new decision row and any other text cite the `S` ID for the figure instead of repeating it. The measurement table takes no legend (`design.md`, "State labels"), because the "Result" cell beside each label shows what it judges. **A measurement that comes back 🔴 DISPROVED or 🟡 PARTLY settles nothing by itself**: its "Result" and "State" cells change, with the "Result" column added where the table has none; under 🔴 DISPROVED, so does text whose only claim is that the measurement is still to be done or its result not yet known, such as a heading calling it still to be measured, though never a step or a requirement that names it, a ❗ **Draft:** callout, a decision-log row or a fact row: it is rewritten to say it is done, citing its `S` ID rather than its result, because the measurement is done though what it gates is not settled; the `K` row whose "Proposal" cell names it, every ❗ **Draft:** callout and all other text that waits on it keep their text, and `0. In short` gains no bullet, because what the plan does after a failed measurement is the user's to decide, and an unfinished one decides nothing yet; the request settles it where it says what follows, as the bullets above say, and otherwise the message that hands the update over names, for a 🔴 DISPROVED measurement, what its "Why" cell cites as waiting on the user, and for a 🟡 PARTLY one, what its "Why" cell cites as waiting on the rest of the measurement.
- **The screens a plan makes on its own judgement are one `P` row with 🔵 PROPOSAL and the IDs it follows from**, naming the screens, what a removal takes away, and that the request did not ask for them. The row is what tells the reader the screens are the plan's own addition, and a request that rejects them takes the row and the pictures away together. The scope table holds no row for them, because it maps the request's items and these are none, and in a first plan `0. In short` gains no bullet for them, because the `P` row is the one place a proposal stands and the pictures carry themselves; in an update the new row is a new decision-log row like any other, and `0. In short` follows the rules of this file for it.
- **An update makes a screen on its own judgement (`design.md`, "Design format") only for the UI scope the update's own request adds**, a new screen or a change to a screen the request names, and for no other screen, because an update changes only what the request asks for or settles and what the rules in this file require of it. Everything else keeps its text word for word.
