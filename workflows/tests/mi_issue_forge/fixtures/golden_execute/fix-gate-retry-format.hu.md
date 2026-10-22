@pixi

Javítsd ennek az issue-nak a pull requestjét: https://github.com/mimukodik/mi-bolt/pull/526. A javítás sorszáma: 2. A lenti hibákat javítsd; ha megváltoztatod a kódot, pusholj a pull request meglévő branchére. Ne nyiss új branchet vagy pull requestet, ne merge-elj, és az issue címkéit hagyd úgy, ahogy vannak: az issue-t a program viszi tovább a válaszod alapján, a javításodat pedig egy új szálban induló új review nézi meg. A pull request leírását megváltoztathatod, de csak azt a részét, amelyről egy hiba szól; minden más rész szóról szóra marad (például a Rollout rész, amelyet a program a merge eldöntéséhez olvas). A leírás minden ilyen változtatásáról írj egy kommentet a pull requestre, amely megnevezi a hibát, és megadja a régi és az új szöveget. Más miatt ne kommentelj a pull requestre.

A javítandó hibák:
- Nincs

1. Minden hibát reprodukálj, mielőtt javítod. Ha egy hiba téves, miatta semmit ne változtass, és a válaszodban írd meg, miért téves.
2. A lehető legkisebb változtatással javítsd, amely megszünteti, a leírás Hatókörén belül; ahol a hiba egy tesztet érint, a tesztet pótold vagy javítsd.
3. Futtasd a repó ellenőrzéseit, és a futó alkalmazáson ellenőrizd a javított működést és minden elfogadási feltételt, amelyet a változtatásod érint. A preview-n ellenőrizz: https://bolt-pr-526.mimukodik.hu; előbb győződj meg róla, hogy a pull request utolsó commitját szolgálja ki, ahol van, a repó várakozó parancsával. Ha a preview nem telepíthető, Needs human választ adj.
4. Ha megváltoztattad a kódot, pusholj, és várd meg a CI-t az új utolsó commiton, ahogy a szállítási rended előírja.

Pontosan az alábbi formátumok egyikében válaszolj, egyetlen ```json blokkban a válaszod végén; a blokk után már semmi ne álljon, Linear-Status sor sem: a program ebből a blokkból viszi tovább az issue-t, ezért a kulcsok és az értékek angolul maradnak. Amit embernek szánsz, a blokk elé írd. Más kommentet ne írj ide: a válaszodat a Linear kommentként teszi ki az issue-ra.

A Translation-only értékébe yes csak akkor kerül, ha a pull request minden megváltozott fájljában a javításod után is csak fordított szöveg változott, utána a projekt saját ellenőrzésének parancsa (minden kulcs minden nyelven megvan, a helyőrzők egyeznek) és a kimenete; ha bármi más is változott, vagy a projektnek nincs ilyen ellenőrzése, no.

Ha pusholtad a javításodat, vagy kiderült, hogy semmit nem kell változtatni, ezt válaszold:

```json
{
  "Fixes": [
    {"id": "F<n>", "status": "<Fixed | Not fixed>", "note": "<mit változtattál, vagy miért nem>"}, hibánként egy elem,
    {"id": "Request", "status": "<Fixed | Not fixed>", "note": "<mit változtattál, vagy miért nem>"}, csak ha fent van kérés
  ],
  "CI": "<green | red: <a piros ellenőrzések>>",
  "Preview": "<a preview URL-je | None: <miért nincs ennek a repónak preview-ja>>",
  "Translation-only": "<yes: <az ellenőrzés parancsa> → <a kimenete> | no>"
}
```

Minden más esetben ezt válaszold:

```json
{"Needs human": "<mi akadályoz>"}
```

Ezt javítsd először (3/3. próba): a(z) mi-bolt#526 pull request nem merge-elhető: merge-konfliktusa van a(z) main ággal. Hozd naprakészre az ágát a(z) main ághoz a szállítási rended szerint, és a konfliktusokat a leírás Hatókörén belül oldd fel; pusholj, és várd meg a CI-t az új utolsó commiton; ha piros, keresd meg az okát, és javítsd a Hatókörön belül. A fenti javítási formában válaszolj, a Fixes-ben F-bejegyzés nélkül (nincs megválaszolandó hiba); a program ellenőrzi, hogy a fej elmozdult. Továbbá: az előző válaszod nem olvasható: hiányzik: CI. Válaszolj újra, pontosan a fenti formában.
