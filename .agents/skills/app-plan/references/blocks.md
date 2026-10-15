# Plan blocks the design uses

The blocks every plan and recap is built from: when each is right, its fields, how to write it into `content.blocks` and into a folder's `plan.mdx`, and its place in the design (`design.md`). Every other block and surface Plan has is in `blocks-more.md`.

Contents: Verification marks · Every block · The blocks

## Verification marks

Each write form carries one mark:

- **stored**: written through the Plan MCP to a scratch plan in this form and read back identical with `get-visual-plan`. No form in this catalogue carries it.
- **catalogue**: copied verbatim from the authoring examples `get-plan-blocks` returns. Plan generates those from its own serializer and round-trips each through its strict parser, so the form imports as this block; how it renders is not measured.
- **lint**: passed the Plan CLI's offline lint (`plan local check` on `@agent-native/core` 0.193.0), and nothing stronger. The mark records how the form was checked; no step of a write runs that lint. It reads few tags: it caught a checklist item or a question with no `id` and a question with no `mode`, and it passed a `Columns` block, an unclosed `<RichText>`, a callout `tone` outside the five, a `Table` whose `columns` was a string, and rich text holding a literal `\n`. It proves little.
- **unverified**: not measured. Every structured JSON form here carries this mark, since none has been written through the Plan MCP. Write it only when the block is needed, and read the document back before relying on it.

What an entry says about how Plan renders a field, as markdown or as plain text that prints `**` as typed, was read in Plan's source rather than seen in a document, and is unverified.

**Fields** lists a block's `data` from its published schema (`get-plan-blocks`, `format: schema`): a number is a maximum length in characters, `a–b` a length range, `n items` a maximum count, and a field not marked required is optional.

**An MDX form keeps its blank lines exactly as shown.** A tag with markdown between its opening and closing tags (`<RichText>`, `<Callout>`, `<Endpoint>`, `<Diagram>`) needs a blank line after the opening tag and before the closing one: without them the tag is parsed as inline text inside a paragraph rather than as a block (read in Plan's source).

## Every block

- **The blocks go into `content.blocks` in reading order, each in the form `round-trip.md` ("Writing a plan") gives**, which also sets the limits on its `id` and the object the blocks go in. A block's `type` is its type, and its `data` holds the fields its entry's file under `blocks/` lists.
- **`title`, `summary` and `editable` stay unset.** They sit beside `data` on every block; a `title` is replaced by a `###` heading above the block (`SKILL.md`, "The frame"), and the design has no use for the other two.
- **In MDX a block is its component tag, with `id` and every `data` field as attributes of that one tag**: text as `"…"`, anything else inside braces, such as `{1}`, `{true}` or `{[…]}`. Each entry names its tag.
- **Four `data` fields take another attribute name in MDX**, because their own name is an envelope field: the `summary` of `api-endpoint` is `dataSummary`, and the `title` of `file-tree`, `json-explorer` and `openapi-spec` is `dataTitle` (`get-plan-blocks`, "Data fields with a different MDX attribute name"). Under the bare name the value lands in the envelope and the block's own heading stays empty, with no error. In JSON the field keeps its own name.
- **Those `data.title` fields are a heading inside the block, and the design leaves them unset**, because the `###` heading above the block already names it.

## The blocks

Each block has its own file under `blocks/`, and its line below says what it is for. Read the file of each block the draft uses, and only those; `design.md` ("From content to block") says which block fits which content.

- **Rich text** (`blocks/rich-text.md`): every heading, rule, paragraph, list and procedure.
- **Table** (`blocks/table.md`): three or more items with shared attributes, options compared on the same points, a mapping.
- **Callout** (`blocks/callout.md`): one message in one tone: a decision, a trap, a risk, a goal, what the document rests on.
- **Checklist** (`blocks/checklist.md`): items a reader ticks off, such as acceptance criteria.
- **Code** (`blocks/code.md`): a command, configuration, snippet or output, and anything the reader copies whole.
- **Code tabs** (`blocks/code-tabs.md`): several files shown whole, with nothing to note on their lines.
- **Annotated code** (`blocks/annotated-code.md`): a file whose key lines each need a note; a map of the files a change turns on.
- **Diff** (`blocks/diff.md`): a change to a file's code.
- **Diagram** (`blocks/diagram.md`): how parts connect, layers, a structure before and after.
- **Mermaid** (`blocks/mermaid.md`): calls between parties in order; a decision or a process with branches.
- **File tree** (`blocks/file-tree.md`): a directory layout; the files a change touches.
- **Data model** (`blocks/data-model.md`): entities, their fields and their relations.
- **API endpoint** (`blocks/api-endpoint.md`): one HTTP endpoint.
- **OpenAPI spec** (`blocks/openapi-spec.md`): a whole API.
- **JSON explorer** (`blocks/json-explorer.md`): a JSON payload to browse.
- **Wireframe** (`blocks/wireframe.md`): one screen or UI state inside a section.
- **Question form** (`blocks/question-form.md`): the questions the reader should answer, in one form at the end.
- **Canvas** (`blocks/canvas.md`): a storyboard, mockup or screen flow the request asks for, drawn above the document.
