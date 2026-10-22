# Fix reply

The keys and values stay in English.

In Translation-only, write yes only if every changed file of the pull request, after your fix, changes only translated text, followed by the command of the project's own check that every key exists in every language and the placeholders match, and its output; if anything else changed, or the project has no such check, write no.

If you pushed your fix, or everything turned out to need no change, reply:

```json
{
  "Fixes": [
    {"id": "F<n>", "status": "<Fixed | Not fixed>", "note": "<what you changed, or why not>"}, one per finding of the prompt,
    {"id": "Request", "status": "<Fixed | Not fixed>", "note": "<what you changed, or why not>"}, only if the prompt has a request
  ],
  "CI": "<green | red: <the failing checks>>",
  "Preview": "<as the prompt says>",
  "Translation-only": "<yes: <the check's command> → <its output> | no>"
}
```

In every other case, reply:

```json
{"Needs human": "<what stops you>"}
```
