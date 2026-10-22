# Pull request review válasza

A kulcsok és az értékek angolul maradnak.

Translation-only: confirmed csak akkor, ha az issue megvalósító vagy javító válasza "Translation-only": "yes: …", a diff minden megváltozott fájljában csak fordított szöveg változott, és a projekt saját kulcs- és helyőrző-ellenőrzését magad futtattad, és átment; egyébként not confirmed.

Ezt válaszold:

```json
{
  "Verdict": "<Approve | Changes requested | Needs human>",
  "Risk": "<LOW | HIGH>",
  "Risk basis": ["`<idézett diff-sor>` (<fájl>) — <mit jelent a kockázatra nézve>", elemenként egy],
  "Needs a person": "<yes | no> — `<idézett diff-sor>` (<fájl>) — <miért kell vagy nem kell ehhez a változáshoz ember>",
  "Previous findings": [{"id": "F<n>", "state": "<Resolved | Open>", "note": "<mit ellenőriztél, és mit láttál; Resolved, ha javítva van, vagy kiderült, hogy nem hiba>"}, elemenként egy, vagy üres lista: []],
  "New findings": [{"id": "F<n>", "severity": "<blocking | non-blocking>", "location": "<fájl>:<sor> | <fájl> | -", "problem": "<mi a hiba>", "Evidence": "<mit futtattál vagy láttál; blokkoló hibánál az idézett kódsor fájl:sor `kód` alakban, vagy az elbukó parancs és a kimenete>"}, elemenként egy, a prompt által megadott számtól tovább számozva, vagy üres lista: []],
  "Blocked by": "<Needs human esetén: mi akadályozza a reviewt; egyébként None>",
  "Translation-only": "<confirmed | not confirmed>"
}
```
