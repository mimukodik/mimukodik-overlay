# Fact register skeleton

Contents: Title · Skeleton · What is particular to a register

A register collects the facts a plan or a decision rests on, each with its sources and how well it is verified; here the sources are the requested content, not filler. **The sections are content**: keep the ones the request fills, in this order, and reletter them. **The shaping inside each section is design**: whatever content a section keeps takes the shape the skeleton shows for it. A line, row or block inside a section holds content, so it is kept only when the request fills it, as the section is (`SKILL.md`, "Content and look are separate questions"). A Hungarian page is built from this skeleton's twin, `skeleton-register.hu.md`, and a page in any other language from the skeleton below (`design.md`, "Labels").

## Title

`📒 <subject>`

## Skeleton

````markdown
:::info
📌 **What is this page for?** <The question the facts answer, in one sentence, and what they are the base for where the request says.>
:::

## 🏷️ Legend

| Mark | Meaning |
| --- | --- |
| <span data-type="status" data-color="green">VERIFIED</span> | <What stands behind it: a primary source plus independent confirmations> |
| <span data-type="status" data-color="yellow">PARTLY</span> | <Fewer confirmations or none, contradicting sources, or an undocumented key> |
| <span data-type="status" data-color="red">TO MEASURE</span> | <Not verified; to be measured> |

---

## <subject glyph> A. <Subject>

| # | Fact | Primary source | Confirmation | State |
| --- | --- | --- | --- | --- |
| <L>1 | <Fact, its key term in bold> | [<glyph> <source>](<URL>), or 🧪 <own measurement: what ran, which version> | [<glyph> <source>](<URL>) ("<quoted line>") | <span data-type="status" data-color="green">VERIFIED</span> |
| <L>2 | ➡️ **<Consequence>:** <what follows from the rows above> | <L>1 + <L>… | 🧪 <the check behind it> | <badge> |

---

## <subject glyph> B. <Second subject, same table>

---

## ⚖️ C. Comparison

| <Setting> | <subject glyph> <Subject A> | <subject glyph> <Subject B> |
| --- | --- | --- |
| **<Point compared>** | ✅ <how> | ⚠️ <the limit, citing its ID> |

---

## <topic glyph> D. <What the facts are for>

:::success
🎯 **<The request>:** <What the request says the facts are for, and what it says the page does not do.>
:::

### D1. <Principles drawn from the facts>

| # | <Principle> | Sources | <Why it matters for the work> |
| --- | --- | --- | --- |
| P1 | <glyph> **<The principle in one line.>** <Its measure> | [<glyph> <source>](<URL>) · [<glyph> <source>](<URL>) | <What it changes> |

### D2. <Reading list>

<details>
<summary>📚 <N sources: date and what each gives> (expandable)</summary>
<div data-type="detailsContent">

| Source | Date | <What it gives> |
| --- | --- | --- |
| [<glyph> <title>](<URL>) | <date> | <One line> |

</div>
</details>

:::warning
⚠️ **<Caveat about the sources>:** <for example, sources that give no date>
:::
````

## What is particular to a register

- **A register has no `0. In short`, however many sections it has**: its legend takes that place, as its one unlettered `##`, because a register is looked up by subject rather than read in order.
- **The legend comes before the first fact** and defines each badge the page uses by what stands behind it, so a badge means the same in every row.
- **One lettered section per subject, one table per section**, with the primary source and the confirmations in separate columns. IDs take a letter per subject (`<L>`), and other pages cite them by ID. Facts that share no subject with another go together in one section named as the page's subject, because a one-row table is no table (`blocks.md`, "Table").
- **A fact's cell is one sentence with its key term in bold where the sentence names it** (**TLS 1.3** drops static RSA key exchange), never opened by a bold label, whether or not the text after the label names the term again, because the `#` column already identifies the row. The ➡️ conclusion row keeps its label, as the skeleton shows.
- **A fact's sources go in its own row, and a register has no sources section**, lettered or not, even when the request asks for sources: the `📚 Sources` section `design.md` gives other pages does not apply here. The Primary source and Confirmation columns already carry each source beside the fact it backs, so a sources section would only repeat them away from that fact. A request for sources is met by those columns; the reading list stays only when the request asks for reading material.
- **A fact with only its primary source is PARTLY, never VERIFIED**, with `–` in its Confirmation cell, because VERIFIED needs independent confirmations beside the primary source; the legend keeps that meaning rather than being reworded to fit the facts. The Confirmation column stays even when every cell in it is `–`, so the reader sees which facts rest on one source alone.
- **An own measurement is a source like any other**, marked 🧪 with what ran and on which version.
- **A conclusion drawn from facts is its own row, only when the request asks for it**, led by ➡️ and citing the rows it rests on; principles, dates and a caveat on the sources follow the same condition.
- **The comparison follows the subject tables**, with the subjects' colour glyphs in its header and a verdict glyph opening each cell.
- **Each subject's heading takes its colour glyph (🟠 🟢 🔵 🟣) when the page has a comparison section, and a topic icon otherwise** (`design.md`, "Glyphs and lead-ins").
- **The 🎯 callout in the section on what the facts are for carries only what the request says**: what the facts are for, and what the page does not do. It is cut when the request says neither, even when that section stays for its principles or reading list, because a goal is never inferred (`SKILL.md`, "The frame").
- **A note callout on how the facts were gathered** (💬 method) goes under the opening callout only when the request asks for it.
