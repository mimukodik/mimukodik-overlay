# Fact register skeleton

Contents: Title · Skeleton · What is particular to a register

A register collects the facts a plan or a decision rests on, each with its sources and how well it is verified; here the sources are the requested content, not filler. **The sections are content**: keep the ones the request fills, in this order, and reletter them. **The shaping inside each section is design** and stays, whatever is cut. Its Hungarian twin is `skeleton-register.hu.md` (`SKILL.md`, step 2). The skeleton is written as `plan.mdx`, and `round-trip.md` ("The MDX folder") says how a plan written through the Plan MCP carries it into `content.blocks`.

## Title

`📒 <subject>`, or `📒 <prefix> · <subject>` where `SKILL.md` ("The frame") allows a prefix.

## Skeleton

````mdx
---
title: "📒 <subject>"
brief: "<The question the facts answer, and what they are the base for.>"
---

## 🏷️ Legend

<Table id="legend" columns={["Mark", "Meaning"]} rows={[
  ["🟢 VERIFIED", "<What stands behind it: a primary source plus independent confirmations>"],
  ["🟡 PARTLY", "<Fewer confirmations or none, contradicting sources, or an undocumented key>"],
  ["🔴 TO MEASURE", "<Not verified; to be measured>"],
]} />

---

## 🟧 A. <Subject>

<Table id="a-facts" columns={["#", "Fact", "Primary source", "Confirmation", "State"]} rows={[
  ["<L>1", "<Fact, its key term in bold>", "[<source>](<link>), or 🧪 <own measurement: what ran, which version>", "[<source>](<link>) (\"<quoted line>\")", "🟢 VERIFIED"],
  ["<L>2", "<Fact that has its primary source alone>", "[<source>](<link>)", "–", "🟡 PARTLY"],
  ["<L>3", "➡️ **<Consequence>:** <what follows from the rows above>", "<L>1 + <L>…", "🧪 <the check behind it>", "<state label>"],
]} />

---

## 🟩 B. <Second subject, same table>

---

## ⚖️ C. Comparison

<Table id="c-comparison" columns={["<Setting>", "🟧 <Subject A>", "🟩 <Subject B>"]} rows={[
  ["**<Point compared>**", "✅ <how>", "⚠️ <the limit, citing its ID>"],
]} />

---

## <topic glyph> D. <What the facts are for>

<Callout id="d-request" tone="success">

🎯 **<The request>:** <What the request says the facts are for, and what it says the register does not do.>

</Callout>

### D1. <Principles drawn from the facts>

<Table id="d1-principles" columns={["#", "<Principle>", "Sources", "<Why it matters for the work>"]} rows={[
  ["P1", "<glyph> **<The principle in one line.>** <Its measure>", "[<source>](<link>) · [<source>](<link>)", "<What it changes>"],
]} />

### D2. <Reading list>

<Table id="d2-reading" columns={["Source", "Date", "<What it gives>"]} rows={[
  ["[<title>](<link>)", "<date>", "<One line>"],
]} />

<Callout id="d2-caveat" tone="warning">

⚠️ **<Caveat about the sources>:** <for example, sources that give no date>

</Callout>
````

## What is particular to a register

- **A register has no `0. In short`, however many sections it has**: its legend takes that place, as its one unlettered `##`, because a register is looked up by subject rather than read in order.
- **What the register is for is its `brief`**, so it opens with no callout unless `SKILL.md` ("The frame") gives the opening callout a line, such as a 🔗 line for the issue the register answers.
- **The legend comes before the first fact** and defines each state label by what stands behind it, so a label means the same in every row.
- **One lettered section per subject, one table per section**, with the primary source and the confirmations in separate columns. IDs take a letter per subject (`<L>`), and other documents cite them by ID.
- **A fact with only its primary source is 🟡 PARTLY, never 🟢 VERIFIED**, with `–` in its Confirmation cell, because VERIFIED needs independent confirmations beside the primary source; the legend keeps that meaning rather than being reworded to fit the facts. The Confirmation column stays even when every cell in it is `–`, so the reader sees which facts rest on one source alone.
- **An own measurement is a source like any other**, marked 🧪 with what ran and on which version.
- **A conclusion drawn from facts is its own row**, led by ➡️ and citing the rows it rests on.
- **Each subject keeps its colour square** (🟧 🟩 🟦 🟪) on its heading and its header cell in the comparison, which follows the subject tables with a verdict glyph opening each cell. A register that compares nothing gives each subject a topic glyph instead (`design.md`, "Glyphs and lead-ins").
- **The 🎯 callout in the section on what the facts are for carries only what the request says**: what the facts are for, and what the register does not do. It is cut when the request says neither, even when that section stays for its principles or reading list, because a goal is never inferred (`SKILL.md`, "The frame").
- **An `info` callout on how the facts were gathered** (💬 method) follows the legend only when the request asks for it.
