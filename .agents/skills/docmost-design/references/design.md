# Page design

The visual system every page gets, whatever its content. `SKILL.md` ("The frame") sets the page's outer shape; this file shapes everything inside it. How each block is written is in `blocks.md` and `blocks-more.md`.

Contents: From content to block · Callouts · Glyphs and lead-ins · Headings and rules · Tables · Badges · Collapsing · Diagrams and code · Steps · Prose · Short pages · Labels

## From content to block

Take the requested content piece by piece and give each piece the shape its row names. A piece left as a plain paragraph when a row fits it is how a page ends up looking typed rather than designed.

| The requested content is… | Shape it as |
| --- | --- |
| What the page is for; what it rests on | The opening `info` callout (`SKILL.md`, "The frame") |
| The few things a reader must take away | `0. In short` (`SKILL.md`, "The frame") |
| Three or more items that share two or more attributes, each short enough for one row | A table, one row per item ("Tables") |
| Items that each carry a block of their own, such as prompts, templates or commands to copy | One section per item, headed by its glyph and name, with the item's other attributes as glyph-led lead-ins: those that say when to use it above the block (📌 what it is for), those that say what comes out of it below (🎯 what to expect, ✅ the check). `0. In short` gives each item a bullet: its glyph, a bold claim naming it and the case it is for, ending in a full stop (`SKILL.md`, "The frame"), and its section number |
| Options judged on the same points | A comparison table with verdict glyphs, then the choice in an `info` callout led by 🧭 |
| A state, a verdict, or a category from a small set | A status badge ("Badges") |
| A procedure | Numbered steps, with the inputs collected before them ("Steps") |
| A command, a configuration, a snippet, an output; a prompt, template or message the reader copies whole | A fenced code block with its language ("Diagrams and code") |
| How parts connect; a branching process; calls in order | A mermaid diagram ("Diagrams and code") |
| A directory layout | A `text` code block with one glyph annotation per line |
| Two parallel artefacts, such as two configurations or before and after | Two columns, each a glyph-led bold label, the block, then the caveats the request gives as ⚠️ bullets |
| One item's properties; how a mechanism works | Glyph-led bullets with bold lead-ins |
| A recommendation; the way chosen | An `info` callout led by 🧭 |
| A trap that breaks a later step; a part not yet final | A `warning` callout led by ❗ |
| A limit, a risk, an open question | A `warning` callout led by ⚠️, or a ⚠️ bullet when it is one of several |
| An action that loses data or cannot be undone | A `danger` callout led by ❗ |
| The request, or a goal the request states, that a section serves | A `success` callout led by 🎯; a goal is never inferred (`SKILL.md`, "The frame") |
| Something deliberately left out, with its reason | A note callout led by ✋, each item with its reason, and where it goes instead only when the request says |
| A consequence drawn from facts | A row or bullet led by ➡️ that cites what it rests on |
| Evidence, a long list, per-item detail | A collapsible, with the sentence that matters left above it ("Collapsing") |
| A gap another person or issue owns | A row or bullet led by 🧷 that names the owner |
| Sources, when the request asks for them | The last section, `📚 <n>. Sources`, collapsed, one glyph per kind: 🔧 a code location (a file and line, a function), 📄 any other file or web page, 📘 documentation; a register's sources go in its fact rows instead (`skeleton-register.md`) |
| Child pages | `### 📎 Subpages` with the child page list, last on the page |

A kind of content with no row here takes the block whose "Use it for" line in `blocks.md` or `blocks-more.md` fits it.

## Callouts

A callout's colour tells the reader what kind of message it holds before they read a word, so each kind of message keeps one colour:

| Callout | Lead glyph | Holds |
| --- | --- | --- |
| `info` | 📌 🎯 🔗 | The opening callout |
| `info` | 🧭 | A recommendation or the way chosen; a rule that explains the table above it |
| `success` | a topic glyph per bullet | `0. In short` |
| `success` | 🎯 | The request, or a goal the request states, that a section serves |
| `warning` | ❗ | What to do or check before acting: a trap that breaks a later step, a part that is not final |
| `warning` | ⚠️ | A limit, a risk, an open question |
| `danger` | ❗ | An action that loses data or cannot be undone |
| note | ✋ | What was deliberately left out, each item with its reason |
| note | 💬 | Why something is the way it is, when the request asks why; how the content was gathered (**Method:**), when the request asks for it |

- **One message per callout**, opened by its glyph and a bold label, in one or two short paragraphs or one list. Two messages in one box hide the second behind the first one's colour.
- **A callout follows the block it comments on**: the table, then the recommendation drawn from it; the input list, then the trap in it. Only the opening callout, `0. In short` and a 🎯 callout on the request a section serves stand before what they cover. The reader meets the evidence first and leaves the section with its conclusion.
- **A section rarely needs more than one callout**; ordinary explanation stays a bullet or a sentence. When everything is boxed, nothing stands out.
- **Never a quote block in place of a callout**: a quote has no colour and no kind, so a warning and an aside look the same.

## Glyphs and lead-ins

- **The frame's glyph rule reaches every `##` heading, collapsible summary and diagram node too**; a `###` heading takes a glyph only when its subject has its own icon ("Headings and rules"). A bold lead-in is either a label ending in a colon (`**Release:**`) or in a question mark (`**Already pushed?**`), or a whole claim ending in a full stop (`**The key is the user id.**`); a `0. In short` bullet always takes the claim, never a label (`SKILL.md`, "The frame"). A reader running down the left edge learns each line's kind from the glyph and the page's gist from the bold.
- **One glyph per line, at its start**, never two in a row and never inside a sentence: at the start it classifies the line, inside a sentence it is noise. A link's own glyph inside its text (`blocks.md`, "Link") is part of the title, not a second marker.
- **A fixed marker means the same thing on every page**, so the reader learns the vocabulary once:

| Glyph | Marks |
| --- | --- |
| 📌 | What the page or an item is for; the page's status line |
| 🎯 | A goal the request states, or the request itself; what to expect from an item |
| 🔗 | The page, issue or change the page rests on |
| ⚡ | `0. In short` |
| 🧭 | A recommendation, a decision, a direction |
| ✋ | Deliberately left out |
| 💬 | An aside, a comment, a quoted concern |
| 👤 | A person, a role, a user story |
| ➡️ | A consequence drawn from what precedes it |
| 🧪 | A measurement, a check step other than the final check ("Steps"), a test |
| 🔧 | A mechanism or a part of a system (an endpoint, a service, a secret, a queue); a code location |
| 📄 | A file or a document |
| 📘 | Official documentation |
| ✅ | Works, allowed, done, accepted; the final check, the step that confirms a procedure worked ("Steps"), and the **Check:** line ("Labels"); also an acceptance column |
| ❌ | Fails, broken |
| ⛔ | Denied, blocked |
| ❓ | Unknown |
| ⚠️ | A caveat, a risk, a limit |
| ❗ | Must be read before acting |
| 🧷 | A known gap that someone else owns |
| 📚 | Sources |
| 📎 | Child pages |

- **Any glyph outside that table and the step kinds in "Steps" is a topic icon, chosen for its subject, and a topic icon is never a glyph from that table**, because the reader would read the marker's kind into it: the title's, each `0. In short` bullet's, and each section heading's except where a template gives the heading a fixed marker (`⚡ 0. In short`, `🧭 <n>. Decision log`, `⚠️ <n>. Risks and open decisions`, `⚠️ <n>. Known gaps`, `📚 <n>. Sources`, `📎 Subpages`). A subject keeps one icon across the page, but never in place of a fixed marker: a line that a template or a rule opens with a fixed marker keeps that marker whatever subject the line is about, because a line has one glyph and the marker is what tells the reader the line's kind. When a page compares subjects, each gets a colour glyph (🟠 🟢 🔵 🟣) on every heading, header cell and diagram node about it, so the eye can follow one subject through tables and diagrams.
- **Inline code holds everything a reader types or looks up**: identifiers, paths, commands, keys, values. It separates what to copy from what to read.
- **Bold is for lead-ins and at most one key term in a sentence**; beyond that it stops being emphasis.

## Headings and rules

- **Sections are numbered from `0. In short` in reading order.** A register letters its subjects `A.`, `B.` instead and has no `0. In short`; `skeleton-register.md` ("What is particular to a register") says why. The numbers let other text point at a section ("see 3.") instead of repeating it.
- **A heading says the section's point or asks its question**, "🔍 1. How does the bot find the user?" or "👥 5. Channels also need team membership", rather than naming a category such as "Architecture": a reader who reads only the headings gets the argument. The fixed headings a skeleton or "Labels" prints are the exception, because a reader looks them up by name.
- **Subsections are `###` headings, `<n>.<m> <title>`**, or `<L><m>. <title>` in a register as its skeleton shows, with a glyph only when the subsection is about a subject that has its own icon; `### 📎 Subpages` is the one unnumbered subsection. Nothing goes deeper: a fourth level means the section wants splitting.
- **No rule sits between the opening callout and the first heading**; the rules separate sections, and the opening belongs to all of them.

## Tables

- **A table beats prose** when three or more items share two or more attributes, when options are judged on the same points, or when the content maps one thing to another (a request item to where it is covered); a procedure's inputs are items, not a mapping ("Steps"). One item's properties stay glyph-led bullets, and an item that carries a code block or a diagram gets its own section, because no cell can hold either ("From content to block"). Reading across a row is faster than parsing the same sentence frame again.
- **The header row is real and names each column**; a column that holds a verdict or a state is named for it ("State", "✅ Acceptance").
- **The first column identifies the row**: an ID when other text cites the row, otherwise the row's name, in inline code when it is an identifier and in bold when it is a label. An ID is the row kind's letter and a number, and the letter is the same in every language: `D` decision, `G` given, `P` proposal, `F` fact, `US` user story, `S` measurement, `K` risk or open decision, `H` gap, `P` principle. A fixed letter is learnt once, and a row keeps its ID when its page is rewritten in another language. A register's subject tables number their rows with the subject's letter instead (`skeleton-register.md`). `P` is a proposal in a plan and a principle in a register; a page that holds both keeps `P` for the kind whose table comes first and gives the other a letter the list does not use. A kind the list does not name takes the initial of its English name where the list does not use that letter, and another letter the list does not use where it does. The prose cites the ID instead of repeating the row.
- **A comparison table puts the subjects in the header cells** (a runbook's ways table puts each way in a row, as its skeleton shows), each with its colour glyph, the points compared down the first column in bold, and opens each cell with a verdict glyph (✅ ❌ ⚠️ ⛔ ❓) before a few words: the glyph answers, the words qualify.
- **A cell holds a phrase or one sentence.** A cell that needs a paragraph shows that the column belongs in its own section or a collapsible. A value the request does not give is `–`, never one made up to fill the column; a consequence opens with ➡️.
- **The table's takeaway follows it in a callout** when there is one ("Callouts").

## Badges

- **A state, a verdict or a category from a small fixed set is a status badge, not a word**: a label in capitals, one to three words, whose colour carries the meaning.
- **Colours mean the same on every page**: green done, verified, decided, safe; yellow partial, limited, needs care; red open, blocked, still to measure, destructive; blue a proposal, a plan, or a neutral category; gray not applicable. Purple has no fixed meaning, so a page that uses it defines it in a legend.
- **Badges sit where the reader scans for state**: after the bold label of a status line or the bold claim of a bullet in `0. In short`, and in a table's state, decision or category column. Never inside a sentence or in a heading.
- **A legend comes before the first badge when a badge stands for a judgement** (what "verified" requires), as a `Mark | Meaning` table; a self-explanatory badge needs none.
- **One label keeps one colour on the whole page.**

## Collapsing

- **Collapse what the reader checks rather than reads**: the evidence behind a conclusion, a full list of which only a few items matter, a section's user stories, long output, sources. Never the answer, the steps or the decisions.
- **The sentence the reader needs stays visible above the collapsible**, naming by ID the few items that matter, so nobody has to open it to follow the page.
- **The summary line opens with a glyph, says what is inside with a count or an ID range, and ends with the `(expandable)` label** ("Labels"): the count tells the reader whether opening it is worth it.

## Diagrams and code

- **Draw a diagram when the content is a structure, a flow, a branching decision or an order of calls**: anything the reader would otherwise rebuild in their head from sentences. The diagram opens the section it explains, after only a collapsed user-story list where the section has one (`skeleton-plan.md`), and bullets or a table under it give the detail.
- **The diagram type follows the question**: `flowchart LR` for what connects to what, who reads what, or phases in order; `flowchart TD` for a decision or a process, with question diamonds and labelled yes and no edges; `sequenceDiagram` with `autonumber` for calls between parties in order; a `text` code block for a directory tree, one glyph annotation per line, aligned in a column.
- **A node label opens with its glyph and a short name**, then, after a line break, the detail a reader would look up, such as a path or a command. A subject keeps its colour glyph in every node; a dotted edge marks an indirect or optional link, a `⛔` edge label a denied one.
- **Every command, configuration, snippet and output, and anything else the reader copies whole, such as a prompt or a template, is a fenced code block with its language** (`bash`, `yaml`, `json`, `toml`, `sql`, `text`, …; a prompt is `text`, or `markdown` when it is written in markdown): the language gives it highlighting, the block shows where copying starts and stops, and its copy button takes the whole block. Commands are exact and runnable, with `<placeholders>` only where the reader supplies the value. A check command short enough for one line may instead sit in inline code inside the ✅ **Check:** line after the command it checks, or in a table's check column, as `example-recipes.md` shows; a command the reader runs as a step is always a code block. A check the request names by what it reads, such as a view or a table, is written as the shortest command that reads it (`SELECT * FROM <view>;`) in a code block, and nothing more is added to it.
- **A check command is followed by the ✅ Check line** ("Labels"), in every step and section, not only the last: a check command reads a state, such as a `get`, a `status` or a query, and the line gives the output the request names for it (a state to look for, such as `CrashLoopBackOff`) as what means it passed or failed, and, only where the request says where each output leads, which output sends the reader where. The line states an output to compare, never only what to look at; where the request names no output, the line gives the state the request says the check confirms (`the pool is exhausted`) and adds no number, row or route of its own. A command that changes something gets the line only when the request asks how to see that it worked, and the line then names the check and its expected output, as `example-recipes.md` shows. A step sentence that already says what should hold does not replace the line, because the reader compares it with what the command has just printed.

## Steps

- **A procedure is a numbered list, one step per item**: a glyph for the kind of step (🌿 branch, ✍️ edit, 🧪 check, 📬 review, 🚀 release, ✅ final check), or the topic icon of what the step acts on when the list names no kind for it; then a bold step name and one sentence with the concrete value. ✅ opens only the final check, the step that confirms the procedure worked (the last bullet below), even when it acts on a part with its own icon, because a line a rule gives a fixed marker keeps it whatever its subject ("Glyphs and lead-ins"). Every other check step opens with 🧪, and so does a cause's own diagnostic check even when it is the list's last item, because it tells the reader which cause they have, not that the procedure worked.
- **A step's code block follows it at the left margin**, and the next step keeps counting after it.
- **The inputs a procedure needs are collected before the first step**, each with its name, format, where it comes from, and this case's value, so the reader never stops mid-procedure to look something up. Three or more go in a table; one or two go as glyph-led bullets, the input's name as the bold label, because a table needs three items ("Tables"). A symptom, an alert or a check is not an input, and neither is what a check reads, such as a view, a dashboard or a log: it goes in the step that checks it.
- **The final check closes the procedure when the request names one**: the ✅ step, with its command and the ✅ **Check:** line under it ("Diagrams and code"), built from a check the request names, such as re-running its first check. Where the request names none, the procedure ends with its last requested step, whatever its kind, and has no ✅ step, because a check is never invented.

## Prose

- **A paragraph is one to three sentences and says what no block on the page says**: the point of a section before its table, or the one fact that joins two blocks. Everything else is shaped into a block, because a run of paragraphs gives the eye nothing to hold on to.

## Short pages

- **A short page gets the full look, not a lighter one.** What shrinks is the number of sections, never the shaping: the opening callout, glyph-led headings with rules between them, glyph-led lines, and a table, callout, badge or code block wherever the content fits one. `example-recipes.md` works one through.

## Labels

A label is the fixed text a template prints: a heading, a bold lead-in, a column header, a badge, the end of a collapsible's summary. `SKILL.md` ("The frame") sets the page's language, and the language sets where the labels come from:

- **A Hungarian page prints every label verbatim from the Hungarian templates** and never translates one, because a label translated afresh comes out differently on each page. Its template is the Hungarian one `SKILL.md` (step 2) names; a label its template lacks is taken from the Hungarian template that carries it. A badge no Hungarian template carries is written in Hungarian for this page only, from a word the request itself uses where there is one, and never on a skeleton's fixed rows, whose badges are the template's.
- **A page in any other language takes its labels from the English templates**: its skeleton's, and the frame's below. An English page prints them verbatim; a page in another language prints them translated into its language.

| Where it goes | Label |
| --- | --- |
| The opening callout's 📌 line (`SKILL.md`, "The frame") | **What is this page for?**; on a page with a status, **Status:** and then the badge instead |
| The opening callout's 🔗 line, when the page rests on a fact register | **Fact base:** |
| The opening callout's 🔗 line, when the page is for an issue | **Issue:** |
| The opening callout's 🔗 line, when the page rests on another page or a change | **Based on:** |
| The opening callout's 🎯 line, which carries only a goal the request states | **What do we expect from it?** |
| A 💬 note callout under the opening callout on how the content was gathered, when the request asks for it | **Method:** |
| The first section | `⚡ 0. In short` |
| A 🧭 `info` callout | **Recommendation:** |
| A ✋ note callout | **Deliberately left out:** |
| The ✅ line under a check command, or under a command whose check the request asks for ("Diagrams and code") | **Check:** |
| A ❗ `warning` callout on a part whose content is not settled | **Draft:** |
| A ❗ `warning` callout on a result that may still change | **Preliminary:** |
| The end of a collapsible's summary line | `(expandable)` |
| The sources section, where "From content to block" gives the page one | `📚 <n>. Sources` |
| The heading above the child page list | `📎 Subpages` |
| Badges | `PLAN` and `PROPOSAL` blue; `USER`, `GIVEN` and `VERIFIED` green; `PARTLY` yellow; `TO MEASURE` red |
