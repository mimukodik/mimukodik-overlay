# Plan skeleton

Contents: Title · Skeleton · What is particular to a plan

A plan says what will be built and why: which decisions stand, what is deliberately left out, the target state, and the order of the work. **The sections are content**: keep the ones the request fills, in this order, and renumber them. **The shaping inside each section is design**: whatever content a section keeps takes the shape the skeleton shows for it. A line, row or block inside a section holds content, so it is kept only when the request fills it, as the section is (`SKILL.md`, "Content and look are separate questions"). A Hungarian page is built from this skeleton's twin, `skeleton-plan.hu.md`, and a page in any other language from the skeleton below (`design.md`, "Labels").

## Title

`<topic glyph> <subject>`

## Skeleton

````markdown
:::info
📌 **Status:** <span data-type="status" data-color="blue">PLAN</span> <One sentence: where the plan stands.>

🔗 **Fact base:** [<glyph> <page title>](<docmost base URL>/s/<space>/p/<slugId>)
:::

## ⚡ 0. In short

:::success
- <topic glyph> **<A claim that stands alone, ending in a full stop, not a label ending in a colon.>** <One or two sentences.>
:::

---

## 🗺️ 1. Scope and deliberate omissions

| In the request | Where it is in the plan |
| --- | --- |
| **<One item of the request>** | <The section or ID that covers it> |

<div data-type="callout" data-callout-type="note">

✋ **Deliberately left out:**

- <topic glyph> **<Item>:** <why, and where it goes instead where the request says>

</div>

---

## 🧭 2. Decision log

| # | Decision | Who decided |
| --- | --- | --- |
| D1 | <A decision the user made, in their words where they matter> | <span data-type="status" data-color="green">USER</span> |
| G1 | <Something the request sets as fixed rather than as the user's choice: a constraint, a deadline, an owner; never a decision it leaves open> | <span data-type="status" data-color="green">GIVEN</span> |
| P1 | <A proposal drawn from the decisions and givens> | <span data-type="status" data-color="blue">PROPOSAL</span> <the IDs it follows from> |

---

## 🔬 3. <The facts that shape the plan>

<One sentence naming, by ID, the few facts that drive most decisions.>

<details>
<summary>🔬 <All N facts with source and consequence> (expandable)</summary>
<div data-type="detailsContent">

| # | Fact | Source | What follows from it |
| --- | --- | --- | --- |
| F1 | <Fact> | [<glyph> <source>](<URL>) | ➡️ <Consequence, citing the decision ID> |
| F2 | <Fact> | **Request** | ➡️ <Consequence, citing the decision ID> |

</div>
</details>

---

## <topic glyph> 4. <One section per area of the plan>

<details>
<summary>👤 User stories: US1–US<n> (expandable)</summary>
<div data-type="detailsContent">

| # | As a… | I want… | because… | ✅ Acceptance |
| --- | --- | --- | --- | --- |
| US1 | 👤 <role> | <what they want> | <why> | <A check anyone can run, and the result that passes it> |

</div>
</details>

<The area's diagram, matrix, catalogue table or two columns.>

:::warning
❗ **Draft:** <What has to happen before this part is final.>
:::

---

## 🛣️ 5. <Order of the work>

```mermaid
flowchart LR
  S["🧪 0. <measurements>"] --> A["<glyph> 1. <phase>"]
  A --> B["<glyph> 2. <phase>"]
```

| # | What we measure | Why | State |
| --- | --- | --- | --- |
| S1 | <What is measured, and how where the request says> | <The decision or section it settles> | <span data-type="status" data-color="red">TO MEASURE</span> |

---

## ⚠️ 6. Risks and open decisions

| # | Topic | Proposal |
| --- | --- | --- |
| K1 | <Risk or open decision> | <Proposed handling, or the measurement that settles it> |

### 📎 Subpages

<div data-type="subpages"></div>
````

## What is particular to a plan

- **The scope table maps each item of the request to its place in the plan, and the ✋ note gives each omission its reason.** A request item with no row shows as missing, and an omission with a reason is not mistaken for an oversight. A goal the request states goes on the opening callout's 🎯 line (`SKILL.md`, "The frame"), where every page carries it, never into the scope section, which holds only the scope table and the ✋ note.
- **The decision log keeps the user's decisions apart from givens and proposals**: decision rows carry a green user badge; given rows, what the request sets as fixed rather than a fact from a source, carry a green given badge, green because the plan works within them rather than reopening them; proposal rows carry a blue proposal badge and the IDs they follow from. A proposal keeps its badge until the user accepts it.
- **An open decision is a row under risks and open decisions, never a row in the decision log.** A proposal row is a choice that follows from the user's decisions and the givens and cites their IDs; a choice they do not settle, or one the request leaves open, is an open decision. The log carries the three badges the bullet above names and no other: no badge with another label, whatever its colour, and never two badges in one cell. Each open decision is one risk row, and a risk row holds a risk or an open decision, never a given restated. Every row in the log is a decision made, a given, or a proposal that follows from them, so an open decision placed there tells the reader it is made while the risks section says it is not.
- **Proposal rows and a fact's consequence are the plan's own reasoning, and the one content a plan adds beyond the request**: each follows from IDs on the page and cites them. A proposal that no decision, given or fact on the page leads to is not written, and an open decision's Proposal cell is `–` unless the request or those IDs settle one.
- **The facts collapse, the sentence that names the ones that matter does not.** The table is there for checking.
- **A fact the request itself gives cites the request as its source**, with the **Request** label the skeleton shows.
- **User stories open the section they belong to, collapsed, when the request names the users the plan serves and what they need**, each with an acceptance a person can check; an owner is a given (`G`), not a user.
- **The order of the work is a phase diagram, and a measurement table when the request names something to measure**, each measurement drawn where the request places it, and a measurement's node is numbered `0.` only when it comes before the first phase; nothing else restates the phases, because the area sections carry them. Each measurement's red badge changes when its result comes back into the page.
