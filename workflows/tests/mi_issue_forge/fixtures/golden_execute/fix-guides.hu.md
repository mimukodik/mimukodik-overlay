@pixi -rsn=high

Javítsd ennek az issue-nak a pull requestjét: https://github.com/mimukodik/agent-native/pull/270. A javítás sorszáma: 1. A lenti hibákat a pull request meglévő branchén javítsd, és oda pusholj. Ne nyiss új branchet vagy pull requestet, ne kommentelj a pull requestre, és ne változtasd a leírását, ne merge-elj, és az issue címkéit hagyd úgy, ahogy vannak: az issue-t a program viszi tovább a válaszod alapján, a javításodat pedig egy új szálban induló új review nézi meg.

A javítandó hibák:
- F1 [blocking] frontend/src/cart/CartButton.tsx:42 — The checkout button overflows the card below 375 px width — Evidence: Chrome at 360×740 on the preview, screenshot cart-360.png
- F2 [blocking] backend/services/commerce/src/test/java/CartPriceTest.java:1 — The test named under Proof, CartPriceTest › appliesScheduledPrice, is missing — Evidence: rg appliesScheduledPrice → no match

1. Minden hibát reprodukálj, mielőtt javítod. Ha egy hiba téves, miatta semmit ne változtass, és a válaszodban írd meg, miért téves.
2. Előbb olvasd el a .agents/guides/HOW_TO_DEVELOP.md fájlt, és aszerint dolgozz. A lehető legkisebb változtatással javítsd, amely megszünteti, a leírás Hatókörén belül; ahol a hiba egy tesztet érint, a tesztet pótold vagy javítsd.
3. Futtasd a repó ellenőrzéseit, és a futó alkalmazáson ellenőrizd a javított működést és minden elfogadási feltételt, amelyet a változtatásod érint. Preview nélkül ellenőrizz: az alkalmazást úgy indítsd és ellenőrizd, böngészőben is, ahogy a .agents/guides/HOW_TO_TEST.md mondja. Ha a .agents/guides/HOW_TO_TEST.md nincs meg, vagy az alkalmazás nem indul el úgy, ahogy leírja, Needs human választ adj.
4. Pusholj, és várd meg a CI-t az új utolsó commiton, ahogy a szállítási rended előírja.

Pontosan az alábbi formátumok egyikében válaszolj, és a válaszod a formátum utolsó sorával érjen véget, Linear-Status sor nélkül: a program ebből a formátumból viszi tovább az issue-t, ezért a kulcsszavak és az értékek angolul maradnak. Más kommentet ne írj ide: a válaszodat a Linear kommentként teszi ki az issue-ra.

A Translation-only sorba yes csak akkor kerül, ha a pull request minden megváltozott fájljában a javításod után is csak fordított szöveg változott, utána a projekt saját ellenőrzésének parancsa (minden kulcs minden nyelven megvan, a helyőrzők egyeznek) és a kimenete; ha bármi más is változott, vagy a projektnek nincs ilyen ellenőrzése, no.

Ha pusholtad a javításodat, vagy kiderült, hogy semmit nem kell változtatni, ezt válaszold:

Fixes:
- F<n>: <Fixed | Not fixed> — <mit változtattál, vagy miért nem>, hibánként egy sor
- Request: <Fixed | Not fixed> — <mit változtattál, vagy miért nem>, csak ha fent van kérés
CI: <green | red: <a piros ellenőrzések>>
Preview: None: verified locally as HOW_TO_TEST says
Translation-only: <yes: <az ellenőrzés parancsa> → <a kimenete> | no>

Minden más esetben ezt válaszold:

Needs human: <mi akadályoz>
