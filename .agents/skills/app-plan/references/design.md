# Document design

The visual system every plan and recap gets, whatever its content. `SKILL.md` ("The frame") sets the document's outer shape; this file shapes everything inside it. How each block is written is in `blocks.md` and `blocks-more.md`.

Contents: From content to block · Design format · Side by side · Callouts · Glyphs and lead-ins · Headings and rules · Tables · State labels · Long content · Diagrams and code · Steps · Prose · Short documents · No raw HTML · Labels

## From content to block

Take the requested content piece by piece and give each piece the shape its row names. A piece left as a plain paragraph when a row fits it is how a document ends up looking typed rather than designed.

| The requested content is… | Shape it as |
| --- | --- |
| What the document is for | The `brief` (`SKILL.md`, "The frame") |
| What it rests on; a goal the request states | The opening `info` callout (`SKILL.md`, "The frame") |
| The few things a reader must take away | `0. In short` (`SKILL.md`, "The frame") |
| Three or more items that share two or more attributes, each short enough for one row | A `table`, one row per item ("Tables") |
| Items that each carry a block of their own, such as prompts, templates or commands to copy | One section per item, headed by its glyph and name, with the item's other attributes as glyph-led lead-ins: those that say when to use it above the block (📌 what it is for), those that say what comes out of it below (🎯 what to expect, ✅ the check). `0. In short` gives each item a bullet: its glyph, its name in bold, the case it is for, its section number |
| Options judged on the same points | A comparison `table` with verdict glyphs, then the choice in a `decision` callout led by 🧭 |
| A state, a verdict, or a category from a small set | A state label ("State labels") |
| A procedure | Numbered steps, with the inputs in a table before them ("Steps") |
| Items a reader ticks off, such as acceptance criteria or a release checklist | A `checklist`, each item's label opening with its glyph |
| A command, a configuration, a snippet, an output; a prompt, template or message the reader copies whole | A `code` block with its `language` ("Diagrams and code") |
| Several files shown whole, with nothing to note on their lines | One `code-tabs` block, one tab per file, each tab labelled with its path |
| A file whose key lines each need a note; a map of the files a change turns on | One `annotated-code` block per file, under one `###` heading that names the map |
| A change to a file's code | A `diff` block, `mode: "split"` when the two sides are read against each other ("Side by side") |
| How parts connect; layers; a structure before and after | A `diagram` block ("Diagrams and code") |
| Calls between parties in order; a decision or a process with branches | A `mermaid` block ("Diagrams and code") |
| A directory layout; the files a change touches | A `file-tree` block, each entry's note opening with its glyph |
| Entities, their fields and their relations | A `data-model` block |
| One HTTP endpoint; a contract before and after | One `api-endpoint` block per endpoint, a changed one as two blocks under their own `###` headings ("Side by side") |
| A whole API | An `openapi-spec` block |
| A JSON payload to browse | A `json-explorer` block |
| One screen or UI state inside a section, such as a recap's before and after, when the request does not ask for a UX design | A `wireframe` block, one per state under its own `###` heading ("Diagrams and code"); a screen a plan makes as a design on its own, a captured before included, is a picture ("Design format") |
| A UX design the request asks for: screens to design, such as a mockup, wireframe or UI | The format "Design format" sets, one screen per block under its own `###` heading, or on the canvas where the request asks for a canvas or a flow of screens |
| A canvas, storyboard, UI, screen or product flow, or visual comparison the request asks for | Plan's canvas above the document, in the form `blocks.md` ("Canvas") gives, with `get-plan-blocks` ("Canvas storyboards") the live source where the Plan MCP can be called; the document below it keeps this design; a UX design on it keeps the format "Design format" sets |
| Two parallel artefacts, such as two configurations or before and after | Consecutive blocks, each under its own `###` heading, then its caveats ("Side by side") |
| One item's properties; how a mechanism works | Glyph-led bullets with bold lead-ins |
| A recommendation; the way chosen; a decision made | A `decision` callout led by 🧭 |
| A trap that breaks a later step; a part not yet final | A `warning` callout led by ❗ |
| A limit, a risk | A `warning` callout led by ⚠️, or a ⚠️ bullet when it is one of several |
| A question the reader should answer | A question in the one `question-form` at the bottom (`SKILL.md`, "The frame") |
| An action that loses data or cannot be undone | A `risk` callout led by ❗ |
| The request, or a goal the request states, that a section serves | A `success` callout led by 🎯; a goal is never inferred (`SKILL.md`, "The frame") |
| Something deliberately left out, with its reason | An `info` callout led by ✋ |
| A consequence drawn from facts | A row or bullet led by ➡️ that cites what it rests on |
| Evidence, a long list, per-item detail | Last in its section, with the sentence that matters left above it ("Long content") |
| A gap another person or issue owns | A row or bullet led by 🧷 that names the owner |
| Sources, when the request asks for them | The last numbered section, `📚 <n>. Sources`, one glyph per kind: 📄 file, 🔧 code, 📘 documentation |

A kind of content with no row here takes the block whose entry in `blocks.md` or `blocks-more.md` says it is right for that content.

## Design format

- **A UX design the request asks for takes the format the request names, and nothing else changes it.** Where the request names no format, every screen is an `image`, a rendered picture (`blocks-more.md`, "Image"). Where it names HTML, every screen is a `wireframe` block, or a canvas artboard where the request asks for a canvas or a flow of screens (`blocks.md`, "Wireframe", "Canvas"); a request for screen code that does not say HTML is asked about before writing (`SKILL.md`, "Writing through the Plan MCP"). Where it asks for something clickable, a prototype or screens to click through, it is `content.prototype`, whose controls move between screens (`blocks-more.md`, "Prototype"); opening an image or panning a canvas is not clickable. "Wireframe", "mockup", "storyboard", "canvas" and "flow" name no format on their own. A request for two formats gets both, neither replacing the other.
- **The rule covers a screen the request asks to be designed**: a design, a mockup, a look, a layout, or a screen of the product. A screen the document shows because the change it covers is about that screen, such as a recap's before and after, is not a design ask: a recap's before and after stays a `wireframe` ("From content to block"). **A plan makes a UX design on its own, unasked, of each screen its change adds, alters or removes that a person sees change, and of no other screen.** A style-only change counts, such as a colour, a spacing or a frame, and so does a state the change creates, such as an error, an empty list or a filtered view. A change of words or of a shown value alone, a change no person can see, and a backend-only or data-only change count for none. **Every such screen is a picture** (`blocks-more.md`, "Image"), made as the plan builds it, on each surface the request names and on each other surface where the change looks different there, each under its own `###` heading in the section that covers the change; a screen that stands now keeps, on each of those surfaces, that surface's before beside that surface's after, the before captured from the running screen on that surface as "A picture shows the screen as the design has it" sets; a before of one surface never stands in for another's, because an after alone reads as the screen the change left alone; a screen the change adds has no before; a screen it removes whole is its before alone, because the change leaves no after; a before that cannot be captured on a surface is left out there, and that surface's after still made, as "No obstacle changes a format or holds back the document" sets. No unaffected state, no repeated layout and no redesign is added. It is never a canvas. A `wireframe` may stand beside a picture only where the request names HTML, and never in its place. A request that asks for a UX design of some screens takes the format this section sets for those, and this rule covers the other screens the change touches. "Text only", "no mockups" and "no design" turn it off for the whole document. Where the writer cannot tell whether a change alters what a person sees, it decides and records the screens as `skeleton-plan.md` sets. A recap makes none of these, because every block of it comes from the change (`skeleton-recap.md`).
- **A picture shows the screen as the design has it.** A screen shown as it runs now, because the design leaves it unchanged, it is the before of a change, or the request asks for the current state, is captured from the running screen under its own heading; a screen the design changes or adds is drawn and delivered as a picture, and HTML may draw it, because the reader gets the picture, not what drew it. Examine what the environment offers for turning a screen into an image file before drawing; where nothing can, the pictures are left out as "No obstacle changes a format or holds back the document" sets. A picture made either way is checked before it goes into the document (`blocks-more.md`, "Image").
- **On the canvas a picture is `<img src="assets/<file>" alt="…">` alone in the artboard's `html`**, the file sent as `blocks-more.md` ("Image") says, never a screen drawn in HTML and CSS standing in for it (unverified).
- **No obstacle changes a format or holds back the document.** A picture is never redrawn as HTML or a placeholder, and requested HTML or a requested prototype is never delivered as a picture: not for a file that did not store, a field limit or a missing tool. A file not stored is sent again as a smaller capture (`blocks-more.md`, "Image"). Whatever keeps a picture from being made holds back that picture alone, never the document, whether the picture is a screen the request asks to be designed or one a plan makes on its own: a file still not stored, a before that cannot be captured from the running screen, nothing in the environment that can turn a screen into an image file, or other guidance in context that the picture work follows and that stops, asks first or wants a setup before it goes on. That picture is left out, every picture that can be made is still made and checked, and the document is written with everything else in the same write, because a document held back for one picture gives the reader nothing. Every picture left out, a before, an after, a screen the change adds or a screen the request asks to be designed, still gets its own `###` heading in the section that covers the change, with a ⚠️ caveat bullet under it saying the picture is missing ("Side by side"); a picture that would be a canvas artboard gets that ⚠️ bullet in the document directly below the canvas instead, naming the artboard, because an artboard carries a label and no bullets (`blocks.md`, "Canvas"). The bullet is a caveat in text, never a placeholder standing in the picture's place, and it is part of that screen for the content test (`SKILL.md`, "Content and look are separate questions"), because a picture left out without it misleads: an after alone reads as the screen the change left alone, a before alone as a screen the change removes, and a screen with no picture at all as one the change does not touch. Each picture left out is asked about after the write, never before it, in the reply after each write, a create or an update alike, after the document's link where the write gives one, or the folder's paths where the document is an MDX folder: the reply names the picture and what would let it be made and asks the user for that, or, for a file still not stored, whether to change the format (`SKILL.md`, "Writing through the Plan MCP"); an answer that lets it be made adds it through a patch on the same `planId` (`round-trip.md`, "Changing a document"), or in the folder's own `plan.mdx` where the document is an MDX folder, and the same change removes that picture's ⚠️ bullet, whatever kind of picture it is.

## Side by side

- **Plan has no side-by-side container, neither a `columns` nor a `tabs` block**, so two parallel artefacts are consecutive top-level blocks. Each goes under its own `###` heading that names it (`### 2.1 🟧 Before`, `### 2.2 🟩 After`), then its caveats as glyph-led bullets under it; the heading is the label, never text inside the block.
- **Two versions of code are one `diff` block**, which holds both sides itself; `mode: "split"` shows them next to each other at the full document width. Several changed files are one `diff` each, with its `filename`, under its own `###` heading.
- **Two UI states are one block each**, under their own `###` headings, a `wireframe` unless they belong to a UX design the request asks for; the states of a UX design a plan makes on its own judgement are pictures ("Design format").
- **A contract compared field by field is a `table`** whose `columns` name the two states.

## Callouts

A callout's colour tells the reader what kind of message it holds before they read a word, so each kind of message keeps one tone. Plan draws a tone as a coloured bar and a tint, with no icon and no label, so the lead glyph is what names the kind:

| Tone | Lead glyph | Holds |
| --- | --- | --- |
| `info` | 🔗 🎯 📌 | The opening callout |
| `info` | ✋ | What was deliberately left out, each item with its reason |
| `info` | 💬 | Why something is the way it is, when the request asks why |
| `decision` | 🧭 | A recommendation, a decision or the way chosen; a rule that explains the table above it |
| `success` | a topic glyph per bullet | `0. In short` |
| `success` | 🎯 | The request, or a goal the request states, that a section serves |
| `warning` | ❗ | What to do or check before acting: a trap that breaks a later step, a part that is not final |
| `warning` | ⚠️ | A limit, a risk |
| `risk` | ❗ | An action that loses data or cannot be undone |

- **Every callout sets `tone`**, because the tone is its kind.
- **`decision` holds only what was decided, recommended or set as a rule**, so a reader looking for the choices finds them by colour.
- **`risk` is red and means irreversible**: data lost, or an action that cannot be undone. A risk in the everyday sense, something that may go wrong, is a `warning` led by ⚠️, so red keeps one meaning.
- **One message per callout**, opened by its glyph and a bold label, in one or two short paragraphs or one list. Two messages in one box hide the second behind the first one's colour.
- **A callout follows the block it comments on**: the table, then the recommendation drawn from it; the input list, then the trap in it. Only the opening callout and `0. In short` stand before what they cover. The reader meets the evidence first and leaves the section with its conclusion.
- **A section rarely needs more than one callout**; ordinary explanation stays a bullet or a sentence. When everything is boxed, nothing stands out.
- **Never a quote block in place of a callout**: a quote has no colour and no kind, so a warning and an aside look the same.

## Glyphs and lead-ins

- **The frame's glyph rule reaches every `##` heading, diagram node and `file-tree` note too**; a `###` heading takes a glyph only when its subject has its own icon ("Headings and rules"). A bold lead-in is either a label ending in a colon (`**Release:**`) or in a question mark (`**Already pushed?**`), or a whole claim ending in a full stop (`**The key is the user id.**`). A reader running down the left edge learns each line's kind from the glyph and the document's gist from the bold.
- **One glyph per line, at its start**, never two in a row and never inside a sentence: at the start it classifies the line, inside a sentence it is noise. The one other glyph a line may carry is a state label after its bold label ("State labels").
- **Glyphs are Unicode characters**: Plan prints a `:shortcode:` such as `:warning:` as typed.
- **A field Plan prints as plain text takes no markdown**, such as the `title`, the `brief`, a `checklist` item's label and note, a `question-form`'s questions and options, and a `file-tree` entry's note. That list is not complete: each block's entry in `blocks.md` and `blocks-more.md` marks its plain-text fields under **Fields**. Bold or backticks there print as typed, so where the design gives such a line a glyph, the glyph alone leads it.
- **A fixed marker means the same thing in every document**, so the reader learns the vocabulary once:

| Glyph | Marks |
| --- | --- |
| 📌 | What an item is for; the document's status line |
| 🎯 | A goal the request states, or the request itself; what to expect from an item |
| 🔗 | The issue, pull request, branch or plan the document rests on |
| ⚡ | `0. In short` |
| 🧭 | A recommendation, a decision, a direction |
| ✋ | Deliberately left out |
| 💬 | An aside, a comment, a quoted concern |
| 👤 | A person, a role, a user story |
| ➡️ | A consequence drawn from what precedes it |
| 🧪 | A measurement, a check, a test |
| 🔧 | A mechanism, a code location |
| 📄 | A file or a document |
| 📘 | Official documentation |
| ✅ | Works, allowed, done, accepted; also an acceptance column |
| ❌ | Fails, broken |
| ⛔ | Denied, blocked |
| ❓ | Unknown; the open questions |
| ⚠️ | A caveat, a risk, a limit |
| ❗ | Must be read before acting |
| 🧷 | A known gap that someone else owns |
| 📚 | Sources |

- **Any glyph outside that table and the state labels is a topic icon, chosen for its subject**: the title's, each section heading's, each bullet's in `0. In short`. A subject keeps one icon across the document. When a document compares subjects, each gets a colour square (🟧 🟩 🟦 🟪) on every heading, header cell and diagram node about it, so the eye can follow one subject through tables and diagrams; squares, because the colour circles are state labels.
- **Inline code holds everything a reader types or looks up**: identifiers, paths, commands, keys, values. It separates what to copy from what to read.
- **Bold is for lead-ins and at most one key term in a sentence**; beyond that it stops being emphasis.

## Headings and rules

- **Sections are numbered from `0. In short` in reading order.** A register letters its subjects `A.`, `B.` instead and has no `0. In short`; `skeleton-register.md` ("What is particular to a register") says why. The numbers let other text point at a section ("see 3.") instead of repeating it.
- **A heading says the section's point or asks its question**, "🔍 1. How does the bot find the user?" or "👥 5. Channels also need team membership", rather than naming a category such as "Architecture": a reader who reads only the headings gets the argument.
- **Subsections are `###` headings, `<n>.<m> <title>`**, with a glyph only when the subsection is about a subject that has its own icon. Nothing goes deeper: a fourth level means the section wants splitting, and Plan gives a heading an anchor only down to `###`.
- **A block's heading is a `rich-text` block whose last line is the `###` heading, directly above the block**, numbered as a subsection. The block's own `title` is never set: Plan shows it as a small muted label that cannot be edited in place, while a `###` heading is editable and appears in the document's outline. A section's `##` heading directly above a block heads it too, and a callout that comments on the block above it needs no heading.
- **A `---` rule stands on its own line, first in its `rich-text` block or with a blank line above it**: directly under a line of text it turns that line into a heading instead of drawing a rule.
- **No rule sits between the opening callout and the first heading**; the rules separate sections, and the opening belongs to all of them.

## Tables

- **A table beats prose** when three or more items share two or more attributes, when options are judged on the same points, or when the content maps one thing to another (a request item to where it is covered, an input to where it comes from). One item's properties stay glyph-led bullets, and an item that carries a code block or a diagram gets its own section, because a cell holds text and those are blocks ("From content to block"). Reading across a row is faster than parsing the same sentence frame again.
- **`columns` names every column**; a column that holds a verdict or a state is named for it ("State", "✅ Acceptance").
- **The first column identifies the row**: an ID when other text cites the row, otherwise the row's name, in inline code when it is an identifier and in bold when it is a label. An ID is the row kind's letter and a number, and the letter is the same in every language: `D` decision, `G` given, `P` proposal, `F` fact, `US` user story, `S` measurement, `K` risk or open decision, `H` gap, `P` principle. A fixed letter is learnt once, and a row keeps its ID when its document is rewritten in another language. A register's subject tables number their rows with the subject's letter instead (`skeleton-register.md`). `P` is a proposal in a plan and a principle in a register; a document that holds both keeps `P` for the kind whose table comes first and gives the other a letter the list does not use. A kind the list does not name takes the initial of its English name where the list does not use that letter, and another letter the list does not use where it does. The prose cites the ID instead of repeating the row. A `0. In short` bullet states its claim so it reads on its own, then ends with one pair of parentheses: the ID of each row it rests on that has one, comma-separated, such as `(D1, G2)`, or the section number where its template or "From content to block" gives one, such as `(1.)`. A row without an ID is not given one for the bullet, and a bullet with nothing to cite ends with its sentence, without parentheses.
- **A comparison table puts the subjects in the header cells**, each with its colour square, the points compared down the first column in bold, and opens each cell with a verdict glyph (✅ ❌ ⚠️ ⛔ ❓) before a few words: the glyph answers, the words qualify.
- **A cell holds a phrase or one sentence.** A cell that needs a paragraph shows that the column belongs in its own section or at the end of it ("Long content"). An empty value is `–`; a consequence opens with ➡️.
- **The table's takeaway follows it in a callout** when there is one ("Callouts").

## State labels

- **A state, a verdict or a category from a small fixed set is a state label, not a word**: a colour circle and a label in capitals, one to three words, such as `🟢 VERIFIED`. Plan has no badge ("No raw HTML"), so the circle carries the colour.
- **The state labels under "Labels" are the whole set for who decided a row, how far a fact is confirmed, and whether a measurement is still to come or what it showed, and no other is coined for those.** A template's cell for one of those states, a plan's "Who decided" and "State" cells or a register's "State" cell, opens with one of them verbatim; only the "Who decided" cell of a `P` row adds anything after it, the IDs it follows from, whether it still carries 🔵 PROPOSAL or the user has accepted it (`skeleton-plan.md`); a Hungarian document's set is the list that closes `frame.hu.md`. A state of those kinds the set does not name, such as a decision still open, gets no label, because a coined label reads as part of the fixed vocabulary while meaning what nobody defined. It goes where its template puts it instead: an open decision goes to a plan's risks or its questions, never into its decision log (`skeleton-plan.md`, "What is particular to a plan"). A category the requested content sets out, such as how much each recipe in `example-recipes.md` changes, is not such a state and takes a label of its own.
- **Colours mean the same in every document**: 🟢 done, verified, decided, safe; 🟡 partial, limited, needs care; 🔴 open, blocked, still to measure, disproved, destructive; 🔵 a proposal, a plan, or a neutral category; ⚪ not applicable. 🟣 has no fixed meaning, so a document that uses it defines it in a legend.
- **State labels sit where the reader scans for state**: after the bold label of a status line or of a bullet in `0. In short`, and first in a table's state, decision or category cell. Never inside a sentence or in a heading.
- **A legend comes before the first state label when a label stands for a judgement** (what "verified" requires), as a `Mark | Meaning` table; a self-explanatory label needs none, and neither does a plan's measurement table, whose "Result" cell beside each label shows what it judges (`skeleton-plan.md`).
- **One label keeps one colour in the whole document.**

## Long content

- **Plan has nothing that folds a section away** ("No raw HTML"). What the reader checks rather than reads (the evidence behind a conclusion, a full list of which only a few items matter, a section's user stories, long output, sources) goes last in its section, as a table or a list. The answer, the steps and the decisions come before it.
- **The sentence the reader needs stays above it**, naming by ID the few items that matter, so nobody has to read the whole list to follow the document.
- **Long output is a `code` block with `maxLines`**, which shows that many lines until the reader opens it, and a long payload is a `json-explorer` with `collapsedDepth`.

## Diagrams and code

- **Draw a diagram when the content is a structure, a flow, a branching decision or an order of calls**: anything the reader would otherwise rebuild in their head from sentences. The diagram opens the section it explains, and bullets or a table under it give the detail.
- **The block follows the question**: a `diagram` block for what connects to what, who reads what, layers, or a structure before and after, laid out in two dimensions (panels, layers, lanes, grouped regions), with a single row only when the parts really follow one another, such as phases in order; a `mermaid` block where its grammar reads more clearly than a layout: `sequenceDiagram` with `autonumber` for calls between parties in order, `flowchart TD` for a decision or a process, with question diamonds and labelled yes and no edges; a `file-tree` block for a directory tree, one glyph-led note per entry.
- **A `diagram` is HTML and CSS in `data.html` and `data.css`, built from Plan's own classes** (`.diagram-panel`, `.diagram-card`, `.diagram-node`, `.diagram-box`, `.diagram-pill`, `.diagram-muted`, and the `data-rough` attribute) and coloured only through `--wf-*` tokens: no hex, `rgb()` or `hsl()` value and no custom font, because Plan themes the diagram and draws it in its sketch style.
- **A `wireframe` is a semantic HTML fragment in `data.html`** on a `surface` (`desktop`, `mobile`, `popover`, `panel`, `browser`), under the same colour and font rules as a diagram; scoped styles go in its `css` field, never in a `<style>` tag.
- **A node label opens with its glyph and a short name**, then, on a second line, the detail a reader would look up, such as a path or a command. A subject keeps its colour square in every node; a dotted edge marks an indirect or optional link, a `⛔` edge label a denied one.
- **Every command, configuration, snippet and output, and anything else the reader copies whole, such as a prompt or a template, is a `code` block with its `language`** (`bash`, `yaml`, `json`, `toml`, `sql`, `text`, …; a prompt is `text`, or `markdown` when it is written in markdown), and its `filename` when it is a file's content: the language gives it highlighting, and the copy button takes the whole block. Commands are exact and runnable, with `<placeholders>` only where the reader supplies the value. A procedure's code sits in its steps instead ("Steps").
- **A check command is followed by its expected result** in one sentence, so the reader knows when it worked.

## Steps

- **A procedure is a numbered list in a `rich-text` block, one step per item**: a glyph for the kind of step (🌿 branch, ✍️ edit, 🧪 local check, 📬 review, 🚀 release, ✅ final check), a bold step name, and one sentence with the concrete value.
- **A step's code is a fenced code block with its language, right under the step at the left margin**, and the step after it is written with its own number (`3.`), because the fence ends the list and the next list starts from the number it is given.
- **The inputs a procedure needs are collected in a table before the first step**: name, format, where it comes from, and this case's value. The reader never stops mid-procedure to look something up.
- **The last step is a check** with its command and expected result.

## Prose

- **A paragraph is one to three sentences and says what no block in the document says**: the point of a section before its table, or the one fact that joins two blocks. Everything else is shaped into a block, because a run of paragraphs gives the eye nothing to hold on to.

## Short documents

- **A short document gets the full look, not a lighter one.** What shrinks is the number of sections, never the shaping: the opening callout, glyph-led headings with rules between them, glyph-led lines, and a table, callout, state label or code block wherever the content fits one. `example-recipes.md` works one through.

## No raw HTML

Plan renders markdown as GitHub-flavoured markdown (tables, task lists, strikethrough, Unicode emoji) and prints any HTML inside it as text. So the forms a markdown writer builds from HTML have these replacements:

| Built from HTML elsewhere | In Plan |
| --- | --- |
| A status badge | A state label ("State labels") |
| A collapsible section | Last in its section, or a `code` block with `maxLines` ("Long content") |
| A grey note callout | An `info` callout led by ✋ or 💬 ("Callouts") |
| Columns | Consecutive blocks under their own `###` headings ("Side by side") |
| A list of child pages | None: no block lists other documents, and a plan this one rests on goes on the opening callout's 🔗 line |

## Labels

A label is the fixed text a template prints: a heading, a bold lead-in, a column header, a state label. `SKILL.md` ("The frame") sets the document's language, and the language sets where the labels come from:

- **A Hungarian document prints every label verbatim from the Hungarian template it is built from** (`SKILL.md`, step 2) and never translates one, because a label translated afresh comes out differently in each document; a label its template lacks is taken from the Hungarian template that carries it.
- **A document in any other language takes its labels from the English templates**: its template's, and the frame's below. An English document prints them verbatim; a document in another language prints them translated into its language.

| Where it goes | Label |
| --- | --- |
| The opening callout's 📌 line, which carries only a status the request asks for | **Status:**, then the state label |
| The opening callout's 🔗 line, when the document rests on a fact register | **Fact base:** |
| The opening callout's 🎯 line, which carries only a goal the request states | **What do we expect from it?** |
| A 💬 `info` callout after the opening callout on how the content was gathered, when the request asks for it | **Method:** |
| The first section | `⚡ 0. In short` |
| A 🧭 `decision` callout with a recommendation | **Recommendation:** |
| A ✋ `info` callout | **Deliberately left out:** |
| The ✅ line after a command, with the check that shows it worked | **Check:** |
| A ❗ `warning` callout on a part whose content is not settled | **Draft:** |
| A ❗ `warning` callout on a result that may still change | **Preliminary:** |
| The last numbered section, when the request asks for sources | `📚 <n>. Sources` |
| The heading above the `question-form`, when the request has open questions | `❓ Open questions` |
| State labels | `🔵 PLAN` and `🔵 PROPOSAL`; `🟢 USER`, `🟢 GIVEN` and `🟢 VERIFIED`; `🟡 PARTLY`; `🔴 TO MEASURE` and `🔴 DISPROVED` |
