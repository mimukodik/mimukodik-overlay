@pixi -rsn=high

Javítsd ennek az issue-nak a pull requestjét: https://github.com/mimukodik/agent-native/pull/270. A javítás sorszáma: 4. A lenti hibákat a pull request meglévő branchén javítsd, és oda pusholj. Ne nyiss új branchet vagy pull requestet, ne kommentelj a pull requestre, és ne változtasd a leírását, ne merge-elj, és az issue címkéit hagyd úgy, ahogy vannak: az issue-t a program viszi tovább a válaszod alapján, a javításodat pedig egy új szálban induló új review nézi meg.

Visszaküldte: Gábor Harangozó, 2026-10-20. A kérése az alábbi; kövesd, és ahol ellentmond a leírásnak, a kérés az irányadó:

> A régi gomb-felirat egyelőre maradjon.
> Az új szöveghez marketing-jóváhagyás kell.

A javítandó hibák:
- Nincs

1. Minden hibát reprodukálj, mielőtt javítod. Ha egy hiba téves, miatta semmit ne változtass, és a válaszodban írd meg, miért téves.
2. Előbb olvasd el a .agents/guides/HOW_TO_DEVELOP.md fájlt, és aszerint dolgozz. A lehető legkisebb változtatással javítsd, amely megszünteti, a leírás Hatókörén belül; ahol a hiba egy tesztet érint, a tesztet pótold vagy javítsd.
3. Futtasd a repó ellenőrzéseit, és a futó alkalmazáson ellenőrizd a javított működést és minden elfogadási feltételt, amelyet a változtatásod érint. Preview nélkül ellenőrizz: az alkalmazást úgy indítsd és ellenőrizd, böngészőben is, ahogy a .agents/guides/HOW_TO_TEST.md mondja. Ha a .agents/guides/HOW_TO_TEST.md nincs meg, vagy az alkalmazás nem indul el úgy, ahogy leírja, Needs human választ adj.
4. Pusholj, és várd meg a CI-t az új utolsó commiton, ahogy a szállítási rended előírja.

Pontosan a(z) ~/github/mimukodik/mi-issue-forge-prompts/hu/reply-fix.md fájl egyik formátumában válaszolj: válasz előtt olvasd el. Válaszolj egyetlen ```json blokkban a válaszod végén; a blokk után már semmi ne álljon, Linear-Status sor sem: a program ebből a blokkból viszi tovább az issue-t. Amit embernek szánsz, a blokk elé írd. Más kommentet ne írj: a válaszodat a Linear kommentként teszi ki az issue-ra.

A Preview értékébe ezt írd: "None: verified locally as HOW_TO_TEST says".
