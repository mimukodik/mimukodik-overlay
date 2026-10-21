@pixi -rsn=high

Valósítsd meg ezt az issue-t: a leírásában szereplő változást egyetlen, reviewra kész pull requestként szállítsd le, a szállítási rended (berek-delivery) szerint. A leírás jóvá van hagyva; a Hatókör, az Elfogadási feltételek és az Igazolás a szerződés. Ne merge-elj, és az issue címkéit hagyd úgy, ahogy vannak: az issue-t a program viszi tovább a válaszod alapján.

Kódváltozás a leírás olvasása óta (Kód olvasva: 02570dca, most: main, 70359acb): a leírás 6 hivatkozott fájljából 3 változott a(z) main ágon. Minden idézett hivatkozás, most a(z) main ágon újrakeresve:
- `templates/plan/app/pages/PlansPage.tsx:6941 @ 02570dca` — áthelyeződött, új sor: 6953 (még: 7102, 7330)
- `templates/plan/app/components/plan/PlanVisualSurface.tsx:120-159 @ 02570dca` — ugyanott
- `templates/plan/app/components/plan/read/ReadEditToggle.tsx:11-12 @ 02570dca` — a leírás sorszáma rossz, helyesen: 14
- `templates/plan/app/components/plan/read/PlanReadModeRoute.tsx:674-676 @ 02570dca` — nem található
- `.github/workflows/ci.yml:76,167,411,723,931 @ 02570dca` — nem található: `name: Security guards`
- `templates/plan/app/components/plan/read/PlanStaticReadView.tsx:484-538 @ 02570dca` — nincs ellenőrizve: nincs keresendő idézet
Minden „nem található” tételt oldj fel újra a mostani kódon, mielőtt építesz rá; ahol az eredmény mást mond, mint a leírás, az 1. lépés dönti el, mit teszel.

1. Mielőtt bármit változtatsz, vesd össze a leírást a kóddal. A leírás azon a commiton idézi a kódot, amelyen olvasták; az alapág azóta elmozdult. Minden hivatkozott fájlt nyiss meg most az alapágon, keresd meg az idézett sorokat, és onnan dolgozz, ahol most vannak; ahol egy idézet eltűnt, a kód dönt. Amit a kódról állít (mire mutat egy sor, melyik függvény fut, mi a kiváltó ok), az feltételezés: mindent, amire a változtatásod épül, magad kövess végig azon az úton, amelyet a teszt vagy a felhasználó ténylegesen bejár, a repó mostani alapágán. Ellenőrizd a Háttér › Repó alatt megnevezett repót, a Feltételezések minden döntését és minden nyitott kérdés javasolt lehetőségét is. Ha a követésed csak egy tényben tér el (rossz függvénynév vagy sor), és a cél és a Hatókör ugyanaz marad, a kód szerint dolgozz, és minden eltérést nevezz meg a pull request leírásában és a válaszodban, az utolsó sorai fölött. Ha a Hatókört vagy a kiváltó okot változtatja meg, vagy a leírás ellentmond önmagának, több repót igényel annál az egynél, amelyet megnevez, vagy olyan hozzáférést, amellyel nem rendelkezel, ne rögtönözz: semmit ne változtass, és Needs human választ adj.
2. Ha ehhez az issue-hoz már van nyitott pull request, annak a branchén folytasd, ne nyiss újat.
3. Pontosan a Hatókört valósítsd meg, a leírásban megnevezett tesztekkel.
4. Ellenőrizd, hogy minden elfogadási feltétel teljesül, úgy, ahogy az „Igazolja” mezője mondja; Követésnél a megnevezett utat magad kövesd végig a kódban, és minden lépéséhez idézz fájl:sort. Ha a változásnak nincs futási hatása (csak komment vagy doksi), a preview és a böngésző elmarad: minden megváltoztatott állításhoz mutasd meg azt a parancsot, amelynek a kimenete bizonyítja (például egy keresést, amely megtalálja a megnevezett függvényt, vagy egy tesztfuttatást ideiglenes naplózással, amely megmutatja, hogy a megnevezett függvény fut), és az ideiglenes naplózást pusholás előtt vedd ki. Minden más változást a futó alkalmazáson ellenőrizz. Ahol a repónak van preview-ja, a pull request preview-ját a szállítási rended szerint telepítsd, és ott ellenőrizz; ahol nincs, a sandboxodban futtasd az alkalmazást és a teszteket. API-változásnál valódi kéréseket küldj, és minden kérést a válaszával együtt őrizz meg. UI-változásnál böngészőben teszteld: képernyőkép előtte és utána, ugyanakkora ablakméretben, és minden megváltozott folyamatról egy 10–30 másodperces videó. Ha a változás egyik sem, mutasd meg, hogy az alkalmazás elindul, és az érintett oldalak vagy végpontok működnek. A képernyőképeket és a videókat csatolmányként tedd fel ehhez az issue-hoz, ne kommentben, mindegyiket azzal a feltétellel címezve, amelyet igazol. Ha a preview nem telepíthető (például minden preview-hely foglalt), Needs human választ adj.
5. A pull requestet úgy fejezd be, ahogy a szállítási rended előírja: a leírását a megnyitásakor írd meg, és tedd bele a preview linkjét, amint a preview fut; zöld CI az utolsó commitján; a belső, tiszta kontextusú review; végül reviewra kész állapot. A pull requestre ne írj vizuális összefoglaló (visual recap) kommentet. Ha már reviewra kész, ne kommentelj a pull requestre, és ne változtasd a leírását.

Pontosan az alábbi formátumok egyikében válaszolj, és a válaszod a formátum utolsó sorával érjen véget, Linear-Status sor nélkül: a program ebből a formátumból viszi tovább az issue-t, ezért a kulcsszavak és az értékek angolul maradnak. Más kommentet ne írj ide: a válaszodat a Linear kommentként teszi ki az issue-ra.

A Translation-only sorba yes csak akkor kerül, ha a pull request minden megváltozott fájljában csak fordított szöveg változott, utána a projekt saját ellenőrzésének parancsa (minden kulcs minden nyelven megvan, a helyőrzők egyeznek) és a kimenete; ha bármi más is változott, vagy a projektnek nincs ilyen ellenőrzése, no.

Ha a pull request reviewra kész, és minden elfogadási feltétel teljesült, a 4. lépés szerint ellenőrizve, ezt válaszold:

PR: <a pull request URL-je>
Preview: <a preview URL-je | None: <miért nincs ennek a repónak preview-ja>>
Translation-only: <yes: <az ellenőrzés parancsa> → <a kimenete> | no>

Minden más esetben, akkor is, ha a pull request draft maradt, ezt válaszold:

Needs human: <mi akadályoz, a pull request URL-jével, ha van>
