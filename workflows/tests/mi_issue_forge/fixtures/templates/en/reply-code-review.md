# Pull request review reply

The keys and values stay in English.

Translation-only: write confirmed only if the implement or fix reply on this issue says "Translation-only": "yes: …", every changed file in the diff changes only translated text, and you ran the project's own key and placeholder check yourself and it passed; otherwise write not confirmed.

Reply:

```json
{
  "Verdict": "<Approve | Changes requested | Needs human>",
  "Risk": "<LOW | HIGH>",
  "Risk basis": ["`<quoted diff line>` (<file>) — <what it means for the risk>", one per item],
  "Needs a person": "<yes | no> — `<quoted diff line>` (<file>) — <why this change does or does not need a person>",
  "Previous findings": [{"id": "F<n>", "state": "<Resolved | Open>", "note": "<what you checked and saw; Resolved if it is fixed or turned out not to be a problem>"}, one per item, or [] if there is none],
  "New findings": [{"id": "F<n>", "severity": "<blocking | non-blocking>", "location": "<file>:<line> | <file> | -", "problem": "<what is wrong>", "Evidence": "<what you ran or saw; for a blocking finding the quoted code line as file:line `code`, or the failing command and its output>"}, one per item, numbered on from the number the prompt gives, or [] if there is none],
  "Blocked by": "<with Needs human, what stops the review; otherwise None>",
  "Translation-only": "<confirmed | not confirmed>"
}
```
