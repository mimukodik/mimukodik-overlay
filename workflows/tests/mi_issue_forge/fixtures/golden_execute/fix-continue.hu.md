@pixi -rsn=high

Javítsd ennek az issue-nak a pull requestjét: https://github.com/mimukodik/mi-bolt/pull/431. A javítás sorszáma: 2. A lenti hibákat a pull request meglévő branchén javítsd, és oda pusholj. Ne nyiss új branchet vagy pull requestet, ne kommentelj a pull requestre, és ne változtasd a leírását, ne merge-elj, és az issue címkéit hagyd úgy, ahogy vannak: az issue-t a program viszi tovább a válaszod alapján, a javításodat pedig egy új szálban induló új review nézi meg.

Az előző javítási lépés ezen állt meg: a program ezt írta: „Pixi válasza a javítási lépésre nem volt olvasható, és 3 próba után sem javult.”. Az alábbi kérés erre válaszol.

Válaszolt: Gábor Harangozó, 2026-10-20. A kérése az alábbi; kövesd, és ahol ellentmond a leírásnak, a kérés az irányadó:

> Csak a túlnyúlást javítsd, a feliratot hagyd.

A javítandó hibák:
- F3 [blocking] frontend/src/cart/CartButton.tsx:42 — A fizetés gomb 375 px alatt túlnyúlik a kártyán — Evidence: Chrome 360×740-en a preview-n, cart-360.png képernyőkép

1. Minden hibát reprodukálj, mielőtt javítod. Ha egy hiba téves, miatta semmit ne változtass, és a válaszodban írd meg, miért téves.
2. A lehető legkisebb változtatással javítsd, amely megszünteti, a leírás Hatókörén belül; ahol a hiba egy tesztet érint, a tesztet pótold vagy javítsd.
3. Futtasd a repó ellenőrzéseit, és a futó alkalmazáson ellenőrizd a javított működést és minden elfogadási feltételt, amelyet a változtatásod érint. A preview-n ellenőrizz: https://bolt-pr-431.mimukodik.hu; előbb győződj meg róla, hogy a pull request utolsó commitját szolgálja ki, ahol van, a repó várakozó parancsával. Ha a preview nem telepíthető, Needs human választ adj.
4. Pusholj, és várd meg a CI-t az új utolsó commiton, ahogy a szállítási rended előírja.

Pontosan a(z) ~/github/mimukodik/mi-issue-forge-prompts/hu/reply-fix.md fájl egyik formátumában válaszolj: válasz előtt olvasd el. Válaszolj egyetlen ```json blokkban a válaszod végén; a blokk után már semmi ne álljon, Linear-Status sor sem: a program ebből a blokkból viszi tovább az issue-t. Amit embernek szánsz, a blokk elé írd. Más kommentet ne írj: a válaszodat a Linear kommentként teszi ki az issue-ra.

A Preview értékébe a preview URL-jét írd, vagy azt, hogy "None: <miért nincs ennek a repónak preview-ja>".
