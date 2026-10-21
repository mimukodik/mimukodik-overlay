@pixi -rsn=high

Valósítsd meg ezt az issue-t: a leírásában szereplő változást egyetlen, reviewra kész pull requestként szállítsd le, a szállítási rended (berek-delivery) szerint. A leírás jóvá van hagyva; a Hatókör, az Elfogadási feltételek és az Igazolás a szerződés. Ne merge-elj, és az issue címkéit hagyd úgy, ahogy vannak: az issue-t a program viszi tovább a válaszod alapján.

Az előző megvalósítási lépés ezen állt meg: Pixi ezt válaszolta: „Needs human: I need the staging login to check the form.”. Az alábbi kérés erre válaszol.

Válaszolt: Gábor Harangozó, 2026-10-20. A kérése az alábbi; kövesd, és ahol ellentmond a leírásnak, a kérés az irányadó:

> A staging belépés: qa@mimukodik.hu, a jelszó a csapat széfjében van, staging-qa néven.

1. Mielőtt bármit változtatsz, ellenőrizd, hogy a leírás még érvényes: a Háttér › Repó alatt megnevezett repó, a kód, amelyre a leírás hivatkozik, a Feltételezések minden döntése és minden nyitott kérdés javasolt lehetősége. Ha a leírás már nem egyezik a kóddal, ellentmond önmagának, több repót igényel annál az egynél, amelyet megnevez, vagy olyan hozzáférést igényel, amellyel nem rendelkezel, ne rögtönözz: semmit ne változtass, és Needs human választ adj.
2. Ha ehhez az issue-hoz már van nyitott pull request, annak a branchén folytasd, ne nyiss újat.
3. Pontosan a Hatókört valósítsd meg, a leírásban megnevezett tesztekkel.
4. A futó alkalmazáson ellenőrizd, hogy minden elfogadási feltétel teljesül, úgy, ahogy az „Igazolja” mezője mondja. Ahol a repónak van preview-ja, a pull request preview-ját a szállítási rended szerint telepítsd, és ott ellenőrizz; ahol nincs, a sandboxodban futtasd az alkalmazást és a teszteket. API-változásnál valódi kéréseket küldj, és minden kérést a válaszával együtt őrizz meg. UI-változásnál böngészőben teszteld: képernyőkép előtte és utána, ugyanakkora ablakméretben, és minden megváltozott folyamatról egy 10–30 másodperces videó. Egyébként mutasd meg, hogy az alkalmazás elindul, és az érintett oldalak vagy végpontok működnek. A képernyőképeket és a videókat csatolmányként tedd fel ehhez az issue-hoz, ne kommentben, mindegyiket azzal a feltétellel címezve, amelyet igazol. Ha a preview nem telepíthető (például minden preview-hely foglalt), Needs human választ adj.
5. A pull requestet úgy fejezd be, ahogy a szállítási rended előírja: a leírását a megnyitásakor írd meg, és tedd bele a preview linkjét, amint a preview fut; zöld CI az utolsó commitján; a belső, tiszta kontextusú review; végül reviewra kész állapot. A pull requestre ne írj vizuális összefoglaló (visual recap) kommentet. Ha már reviewra kész, ne kommentelj a pull requestre, és ne változtasd a leírását.

Pontosan az alábbi formátumok egyikében válaszolj, és a válaszod a formátum utolsó sorával érjen véget, Linear-Status sor nélkül: a program ebből a formátumból viszi tovább az issue-t, ezért a kulcsszavak és az értékek angolul maradnak. Más kommentet ne írj ide: a válaszodat a Linear kommentként teszi ki az issue-ra.

Ha a pull request reviewra kész, és minden elfogadási feltétel teljesült a futó alkalmazáson, ezt válaszold:

PR: <a pull request URL-je>
Preview: <a preview URL-je | None: <miért nincs ennek a repónak preview-ja>>

Minden más esetben, akkor is, ha a pull request draft maradt, ezt válaszold:

Needs human: <mi akadályoz, a pull request URL-jével, ha van>
