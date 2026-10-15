# Question form

- **Use it for** the questions the reader should answer: one form, last in the document, under `### ❓ Open questions` (`SKILL.md`, "The frame").
- **Fields:** `questions` (required, 1–40 items), each `id` (required, 1–120), `title` (required, 1–260, plain text), `mode` (required: `single`, `multi`, `freeform`), `subtitle` (700, plain text), `options` (40 items), `allowOther` and `required` (booleans), `placeholder` (240, plain text); each option `id` (required, 1–120), `label` (required, 1–220, plain text), `detail` (800, plain text), `recommended` (boolean), and `wireframe` or `diagram`, a preview in that block's `data` shape (unverified); `submitLabel` (80, plain text).
- **JSON form** (unverified):

```json
{
  "id": "open-questions",
  "type": "question-form",
  "data": {
    "questions": [
      { "id": "retry-limit", "title": "How many times may a payment be retried?", "mode": "single", "options": [
        { "id": "three", "label": "Three times", "detail": "The payment provider's own limit.", "recommended": true },
        { "id": "five", "label": "Five times" }
      ] },
      { "id": "keep", "title": "What else must a retry keep?", "mode": "freeform" }
    ]
  }
}
```

- **MDX form** (lint):

```mdx
<QuestionForm
  id="open-questions"
  questions={[
    {
      id: "retry-limit",
      title: "How many times may a payment be retried?",
      subtitle: "The payment provider allows three retries.",
      mode: "single",
      options: [
        {
          id: "three",
          label: "Three times",
          detail: "The payment provider's own limit.",
          recommended: true,
        },
        {
          id: "five",
          label: "Five times",
          detail: "Needs the provider to raise its limit.",
        },
      ],
      required: true,
    },
    {
      id: "keep",
      title: "What else must a retry keep?",
      mode: "freeform",
      placeholder: "Fields, headers or limits",
    },
  ]}
  submitLabel="Send answers"
/>
```

- **In the design**, questions and options are plain text (`design.md`, "Glyphs and lead-ins"); the recommended option carries `recommended: true` rather than a word in its label, and `subtitle` holds the one line of context a question needs.
