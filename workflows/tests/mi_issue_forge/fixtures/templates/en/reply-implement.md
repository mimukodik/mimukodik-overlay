# Implement reply

The keys and values stay in English.

In Translation-only, write yes only if every changed file of the pull request changes only translated text, followed by the command of the project's own check that every key exists in every language and the placeholders match, and its output; if anything else changed, or the project has no such check, write no.

If the pull request is ready for review and every acceptance criterion held, verified as step 4 of the prompt says, reply:

```json
{
  "PR": "<pull request URL>",
  "Preview": "<as the prompt says>",
  "Translation-only": "<yes: <the check's command> → <its output> | no>"
}
```

In every other case, including a pull request left as a draft, reply:

```json
{"Needs human": "<what stops you, with the pull request URL if there is one>"}
```
