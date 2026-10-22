@pixi

Valósítsd meg ezt az issue-t: a leírásában szereplő változást egyetlen, reviewra kész pull requestként szállítsd le, a szállítási rended (berek-delivery) szerint. A leírás jóvá van hagyva; a Hatókör, az Elfogadási feltételek és az Igazolás a szerződés. Ne merge-elj, és az issue címkéit hagyd úgy, ahogy vannak: az issue-t a program viszi tovább a válaszod alapján.

Az előző megvalósítási lépés ezen állt meg: Pixi ezt válaszolta: „Needs human: I need the staging login to check the form.”. Az alábbi kérés erre válaszol.

Válaszolt: Gábor Harangozó, 2026-10-20. A kérése az alábbi; kövesd, és ahol ellentmond a leírásnak, a kérés az irányadó:

> A staging belépés: qa@mimukodik.hu, a jelszó a csapat széfjében van, staging-qa néven.

1. Mielőtt bármit változtatsz, vesd össze a leírást a kóddal. A leírás a Háttér › Kód olvasva alatti commiton idézi a kódot. Nézd meg, elmozdult-e azóta az alapág: minden hivatkozott fájlt nyiss meg most az alapágon, keresd meg az idézett sorokat, és onnan dolgozz, ahol most vannak; ahol egy idézet eltűnt, a kód dönt. Amit a kódról állít (mire mutat egy sor, melyik függvény fut, mi a kiváltó ok), az feltételezés: mindent, amire a változtatásod épül, magad kövess végig azon az úton, amelyet a teszt vagy a felhasználó ténylegesen bejár, a repó mostani alapágán. Ellenőrizd a Háttér › Repó alatt megnevezett repót, a Feltételezések minden döntését és minden nyitott kérdés javasolt lehetőségét is. Ha a követésed csak egy tényben tér el (rossz függvénynév vagy sor), és a cél és a Hatókör ugyanaz marad, a kód szerint dolgozz, és minden eltérést nevezz meg a pull request leírásában és a válaszodban, az utolsó sorai fölött. Ha a Hatókört vagy a kiváltó okot változtatja meg, vagy a leírás ellentmond önmagának, több repót igényel annál az egynél, amelyet megnevez, vagy olyan hozzáférést, amellyel nem rendelkezel, ne rögtönözz: semmit ne változtass, és Needs human választ adj.
2. Ha ehhez az issue-hoz már van nyitott pull request, annak a branchén folytasd, ne nyiss újat.
3. Pontosan a Hatókört valósítsd meg, a leírásban megnevezett tesztekkel.
4. Ellenőrizd, hogy minden elfogadási feltétel teljesül, úgy, ahogy az „Igazolja” mezője mondja; Követésnél a megnevezett utat magad kövesd végig a kódban, és minden lépéséhez idézz fájl:sort. Ha a változásnak nincs futási hatása (csak komment vagy doksi), a preview és a böngésző elmarad: minden megváltoztatott állításhoz mutasd meg azt a parancsot, amelynek a kimenete bizonyítja (például egy keresést, amely megtalálja a megnevezett függvényt, vagy egy tesztfuttatást ideiglenes naplózással, amely megmutatja, hogy a megnevezett függvény fut), és az ideiglenes naplózást pusholás előtt vedd ki. Minden más változást a futó alkalmazáson ellenőrizz. Ahol a repónak van preview-ja, a pull request preview-ját a szállítási rended szerint telepítsd, és ott ellenőrizz; ahol nincs, a sandboxodban futtasd az alkalmazást és a teszteket. API-változásnál valódi kéréseket küldj, és minden kérést a válaszával együtt őrizz meg. UI-változásnál böngészőben teszteld: képernyőkép előtte és utána, ugyanakkora ablakméretben, és minden megváltozott folyamatról egy 10–30 másodperces videó. Ha a változás egyik sem, mutasd meg, hogy az alkalmazás elindul, és az érintett oldalak vagy végpontok működnek. A képernyőképeket és a videókat csatolmányként tedd fel ehhez az issue-hoz, ne kommentben, mindegyiket azzal a feltétellel címezve, amelyet igazol. Ha a preview nem telepíthető (például minden preview-hely foglalt), Needs human választ adj.
5. A pull requestet csak akkor nyisd meg draftként, amikor a CI-nak futnia kell rajta: előbb jön a munka és a helyi ellenőrzések, a draftot ott nyisd meg, ahol a CI-nak futnia kell. A pull requestet úgy fejezd be, ahogy a szállítási rended előírja: a leírását a megnyitásakor írd meg, és tedd bele a preview linkjét, amint a preview fut; zöld CI az utolsó commitján; a belső, tiszta kontextusú review; végül reviewra kész állapot. A pull requestre ne írj vizuális összefoglaló (visual recap) kommentet. Ha már reviewra kész, ne kommentelj a pull requestre, és ne változtasd a leírását.

Pontosan az alábbi formátumok egyikében válaszolj, egyetlen ```json blokkban a válaszod végén; a blokk után már semmi ne álljon, Linear-Status sor sem: a program ebből a blokkból viszi tovább az issue-t, ezért a kulcsok és az értékek angolul maradnak. Amit embernek szánsz, a blokk elé írd. Más kommentet ne írj ide: a válaszodat a Linear kommentként teszi ki az issue-ra.

A Translation-only értékébe yes csak akkor kerül, ha a pull request minden megváltozott fájljában csak fordított szöveg változott, utána a projekt saját ellenőrzésének parancsa (minden kulcs minden nyelven megvan, a helyőrzők egyeznek) és a kimenete; ha bármi más is változott, vagy a projektnek nincs ilyen ellenőrzése, no.

Ha a pull request reviewra kész, és minden elfogadási feltétel teljesült, a 4. lépés szerint ellenőrizve, ezt válaszold:

```json
{
  "PR": "<a pull request URL-je>",
  "Preview": "<a preview URL-je | None: <miért nincs ennek a repónak preview-ja>>",
  "Translation-only": "<yes: <az ellenőrzés parancsa> → <a kimenete> | no>"
}
```

Minden más esetben, akkor is, ha a pull request draft maradt, ezt válaszold:

```json
{"Needs human": "<mi akadályoz, a pull request URL-jével, ha van>"}
```
