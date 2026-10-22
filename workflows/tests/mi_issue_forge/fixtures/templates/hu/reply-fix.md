# Javítás válasza

A kulcsok és az értékek angolul maradnak.

A Translation-only értékébe yes csak akkor kerül, ha a pull request minden megváltozott fájljában a javításod után is csak fordított szöveg változott, utána a projekt saját ellenőrzésének parancsa (minden kulcs minden nyelven megvan, a helyőrzők egyeznek) és a kimenete; ha bármi más is változott, vagy a projektnek nincs ilyen ellenőrzése, no.

Ha pusholtad a javításodat, vagy kiderült, hogy semmit nem kell változtatni, ezt válaszold:

```json
{
  "Fixes": [
    {"id": "F<n>", "status": "<Fixed | Not fixed>", "note": "<mit változtattál, vagy miért nem>"}, a prompt hibáinként egy elem,
    {"id": "Request", "status": "<Fixed | Not fixed>", "note": "<mit változtattál, vagy miért nem>"}, csak ha a promptban van kérés
  ],
  "CI": "<green | red: <a piros ellenőrzések>>",
  "Preview": "<ahogy a prompt mondja>",
  "Translation-only": "<yes: <az ellenőrzés parancsa> → <a kimenete> | no>"
}
```

Minden más esetben ezt válaszold:

```json
{"Needs human": "<mi akadályoz>"}
```
