@pixi -rsn=high

Javítsd ennek az issue-nak a pull requestjét: https://github.com/mimukodik/mi-bolt/pull/526. A javítás sorszáma: 2. A lenti hibákat a pull request meglévő branchén javítsd, és oda pusholj. Ne nyiss új branchet vagy pull requestet, ne kommentelj a pull requestre, és ne változtasd a leírását, ne merge-elj, és az issue címkéit hagyd úgy, ahogy vannak: az issue-t a program viszi tovább a válaszod alapján, a javításodat pedig egy új szálban induló új review nézi meg.

A javítandó hibák:
- Nincs

1. Minden hibát reprodukálj, mielőtt javítod. Ha egy hiba téves, miatta semmit ne változtass, és a válaszodban írd meg, miért téves.
2. A lehető legkisebb változtatással javítsd, amely megszünteti, a leírás Hatókörén belül; ahol a hiba egy tesztet érint, a tesztet pótold vagy javítsd.
3. Futtasd a repó ellenőrzéseit, és a futó alkalmazáson ellenőrizd a javított működést és minden elfogadási feltételt, amelyet a változtatásod érint. A preview-n ellenőrizz: https://bolt-pr-526.mimukodik.hu; előbb győződj meg róla, hogy a pull request utolsó commitját szolgálja ki, ahol van, a repó várakozó parancsával. Ha a preview nem telepíthető, Needs human választ adj.
4. Pusholj, és várd meg a CI-t az új utolsó commiton, ahogy a szállítási rended előírja.

Pontosan az alábbi formátumok egyikében válaszolj, és a válaszod a formátum utolsó sorával érjen véget, Linear-Status sor nélkül: a program ebből a formátumból viszi tovább az issue-t, ezért a kulcsszavak és az értékek angolul maradnak. Más kommentet ne írj ide: a válaszodat a Linear kommentként teszi ki az issue-ra.

A Translation-only sorba yes csak akkor kerül, ha a pull request minden megváltozott fájljában a javításod után is csak fordított szöveg változott, utána a projekt saját ellenőrzésének parancsa (minden kulcs minden nyelven megvan, a helyőrzők egyeznek) és a kimenete; ha bármi más is változott, vagy a projektnek nincs ilyen ellenőrzése, no.

Ha pusholtad a javításodat, vagy kiderült, hogy semmit nem kell változtatni, ezt válaszold:

Fixes:
- F<n>: <Fixed | Not fixed> — <mit változtattál, vagy miért nem>, hibánként egy sor
- Request: <Fixed | Not fixed> — <mit változtattál, vagy miért nem>, csak ha fent van kérés
CI: <green | red: <a piros ellenőrzések>>
Preview: <a preview URL-je | None: <miért nincs ennek a repónak preview-ja>>
Translation-only: <yes: <az ellenőrzés parancsa> → <a kimenete> | no>

Minden más esetben ezt válaszold:

Needs human: <mi akadályoz>

Ezt javítsd először (3/3. próba): a(z) mi-bolt#526 pull request nem merge-elhető: merge-konfliktusa van a(z) main ággal. Hozd naprakészre az ágát a(z) main ághoz a szállítási rended szerint, és a konfliktusokat a leírás Hatókörén belül oldd fel; pusholj, és várd meg a CI-t az új utolsó commiton; ha piros, keresd meg az okát, és javítsd a Hatókörön belül. A fenti javítási formában válaszolj, a Fixes: alatt F-sor nélkül (nincs megválaszolandó hiba); a program ellenőrzi, hogy a fej elmozdult. Továbbá: az előző válaszod nem olvasható: hiányzik a(z) CI sor. Válaszolj újra, pontosan a fenti formában.
