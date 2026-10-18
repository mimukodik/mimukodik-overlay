@pixi -rsn=high

Nézd át ennek az issue-nak a kidolgozott leírását, mielőtt valaki jóváhagyja, és a hibákat te magad javítsd ki benne. Hibás az, ami az alábbi ellenőrzések valamelyikén elbukik: csak ezt javítsd, és minden mást, ami átment, hagyj változatlanul. Ne commitolj, és ne nyiss branchet vagy pull requestet. Az issue címkéit és státuszát hagyd úgy, ahogy vannak: az issue-t a program viszi tovább a verdikted alapján.

Ezeket párhuzamosan, subagentekkel ellenőrizd, mindegyiket tiszta kontextussal:
- Tények: minden állításnak, amit a leírás a kódról vagy a működéséről tesz, van bizonyítéka (fájl:sor a Háttér › Kód olvasva SHA-n, idézettel, vagy parancs és kimenete), és a bizonyíték azt mutatja, amit a leírás állít; vagy az állítás Nem igazolt jelöléssel a Feltételezések között áll. Minden webes állítás megfelel a lenti, webes forrásokra vonatkozó szabályoknak: minden linket nyiss meg, és minden olyan webes állításnál, amelyen döntés múlik, keress egyszer az állítás ellen szóló bizonyítékot. Ha egy állítás elbukik, keresd meg a helyes bizonyítékot, vagy javítsd az állítást arra, amit a bizonyíték mutat; csak ha egyik sem megy, tedd a Feltételezések közé, Nem igazolt (webes állításnál Megerősítetlen) jelöléssel.
- Reprodukció (Bug): a Reprodukálás lépései pontosan úgy működnek, ahogy le vannak írva, amikor a Kiindulást helyi vagy staging környezetre irányítod; éles adaton soha.
- Terv: a változtatás megoldja a problémát (Bugnál megszünteti a kiváltó okot), az elfogadási feltételek lefedik az elvárt eredményt, és a tesztek ezt igazolnák. Researchnél ehelyett: a linkelt kutatási terv megadja, milyen döntést szolgál a válasz; a hatókört; a forrásstratégiát, elöl az elsődleges forrásokkal; a lenti, webes forrásokra vonatkozó szabályokat; a kérdéseket, ugyanazokat, mint az elfogadási feltételek; a kereséseket, amelyekkel indul, kérdésenként legalább eggyel, amely a várt válasz ellen szóló bizonyítékot keresi; a szempontokat, amelyek szerint a lehetőségeket összehasonlítja; és azt, mit tartalmaz az eredmény.
- Jóváhagyhatóság: ez a subagent csak az Összefoglalót, a Feltételezéseket és a Nyitott kérdéseket kapja meg. Pusztán ezekből világosnak kell lennie, mit hagy jóvá a jóváhagyó.
Utána te magad ellenőrizd, hogy a lenti sablon minden szakasza a formátuma szerint ki van-e töltve (vagy a sablon üres értéke áll benne), és hogy megvan-e az Eredeti kérés szakasz. Olvasd el az issue kommentjeit is: ha valamelyikben olyan információ van, ami a munkához kell, de a leírásból hiányzik, írd bele a leírásba, mert a végrehajtó session csak a leírást olvassa.

Szabályok a webes forrásokra: csak olyan forrásra lehet hivatkozni, amelyet a hivatkozó megnyitott, és amely maga is kimondja az állítást. Egy állítás csak akkor megerősített, ha még két megnyitott forrás is ugyanezt állítja, mindhárom más-más kiadótól, és egyik sem a többi átvétele. Minden webes állítás mellett ott a bizonyítéka, a sablon Bizonyíték mezőjének formátumában. Ami így nem erősíthető meg, az Megerősítetlen jelöléssel a Feltételezések között marad; az a következtetés, amely csak Megerősítetlen állításokra épül, maga is a Feltételezések közé kerül, Megerősítetlen jelöléssel. Ahol a források ellentmondanak egymásnak, mindkettő szerepel a dátumával, átlagolás nélkül.

Minden kérdésedet írd bele a leírásba, mert az issue jóváhagyója ott olvassa: a Nyitott kérdések közé, ha az alábbiak közül legalább egy igaz rá, különben a Feltételezések közé:
- látható viselkedést változtat vagy üzleti következménye van, és legalább két észszerű megoldás közül lehet választani;
- biztonságot, személyes adatot, hitelesítést vagy fizetést érint, vagy visszafordíthatatlanul módosít éles adatot;
- olyan hozzáférést igényel, amellyel nem rendelkezel.
Ennek megfelelően rendezd át a meglévő tételeket is a Feltételezések és a Nyitott kérdések között.

Ha szerinted rossz a típuscímke, ne változtasd meg, hanem a válasz Unresolved részében írd le, miért. Ami a javításaid után is elbukik egy ellenőrzésen, azt a fenti szabály szerint vedd fel a Feltételezések vagy a Nyitott kérdések közé, és sorold fel az Unresolved részben. Ha egy állítást Nem igazolt vagy Megerősítetlen jelöléssel a Feltételezések közé teszel, az javítás, nem megoldatlan pont.

A verdikted:
- Ready: semmi nem bukott el.
- Fixed: minden, ami elbukott, javítva.
- Needs human: maradt megoldatlan pont, beleértve azt is, ha szerinted rossz a típuscímke. A szabálynak megfelelő nyitott kérdés önmagában nem megoldatlan pont.

Mentsd a javításaidat. Előbb olvasd el újra az issue-t. Ha már nincs rajta a pixi-plan-review címke, rajta van a pixi-skip, vagy már nincs Triage-ben, valaki más átvette: a javításaidból ne ments semmit, és Needs human verdiktet válaszolj, a Changed alatt „- Nincs”, az Unresolved alatt pedig ez álljon: „- Menet közben átvették; semmit nem mentettem”. Különben mentsd az összes javításodat a leírásba; Ready verdiktnél nincs mit menteni. Utána olvasd vissza az issue-t; ha a mentésed nem ment át (a Linear egy üres sort tehet a kódblokk elé; ez magában nem sikertelen mentés), ismételd meg egyszer. Ha másodszorra sem ment át, Needs human verdiktet válaszolj, és az Unresolved részben sorold fel, mi nem ment át. A leírást egyszer nézd át: a javításaidat egy új szálban induló új ellenőrzés nézi meg.

Pontosan ebben a formátumban válaszolj, és a válaszod a formátum utolsó sorával érjen véget, Linear-Status sor nélkül: a program ebből a formátumból viszi tovább az issue-t, ezért a kulcsszavak és a verdikt angolul maradnak. Más kommentet ne írj: a válaszodat a Linear kommentként teszi ki az issue-ra.

Verdict: <Ready | Fixed | Needs human>
Changed:
- <mit javítottál, soronként egy, vagy egyetlen sor: „- Nincs”>
Unresolved:
- <mit nem tudtál kijavítani, és miért, soronként egy, vagy egyetlen sor: „- Nincs”>

Az issue típusának sablonja; ehhez mérd a leírás formátumát (közös váz, a típus szakaszai, kitöltött példa, ha van):
Közös váz (minden típus):
```markdown
# <Terület>: <mi a hiba vagy mi változik, ahogy a felhasználó látja; a „# ” utáni teljes sor legfeljebb 80 karakter, a Terület pedig a Háttér › Terület sorban megnevezett alkalmazás>

## Összefoglaló
<Pontosan 3 mondat: (1) mi történik, vagy mire van szükség; (2) kit érint és hogyan; (3) mi lesz más, ha ez elkészül.>

## Háttér
- Repó: <tulajdonos/repó>
- Kód olvasva: <8 karakteres commit SHA; az issue-ban minden „@ <SHA>” ezt használja>
- Terület: <alkalmazás> › <oldal> › <komponens>
- Tervdokumentum: <link> | Nincs
- Kapcsolódó issue-k:
  - <azonosító> — <ez az issue blokkolja | blokkolja ezt az issue-t | kapcsolódik>, soronként egy; ha nincs ilyen, ezt írd: „- Kapcsolódó issue-k: Nincs”

## Hatókör
- Benne van:
  - <soronként egy változás>
- Nincs benne:
  - <soronként egy tétel>, vagy egyetlen sor: „  - Nincs”

<típusonkénti szakaszok>

## Elfogadási feltételek
- [ ] <egy megfigyelhető eredmény; Researchnél egy kérdés, amelyre az eredmény válaszol> — Igazolja: <teszt <útvonal> › <teszt neve> | az Igazolás videója | Reprodukálás lépései, <n>. lépés | Elvárt működés, <n>. lépés | a Cél mérése | a kutatás eredménye>

## Igazolás
- Videó (a változtatás után): <mit kell mutatnia> | Nem szükséges: <ok>
- Tesztek:
  - <útvonal> › <teszt neve>, soronként egy: az Elfogadási feltételekben megnevezett tesztek, Bugnál a Regressziós teszt is, pontosan úgy, ahogy ott áll; ha nincs ilyen, ezt írd: „- Tesztek: Nincs”
- CI-ellenőrzések: <ellenőrzések neve, vesszővel elválasztva> | Nincs

## Feltételezések
- F1: <a döntésed, vagy egy állítás, amelyre a terv épül> — Miért: <ok> — Bizonyíték: <útvonal>:<sor> @ <SHA> `<idézett kód>` | <parancs> → <kimenet> | <URL> (<ÉÉÉÉ-HH-NN>), megerősítik: <URL> (<ÉÉÉÉ-HH-NN>), <URL> (<ÉÉÉÉ-HH-NN>) | Megerősítetlen: <URL> (<ÉÉÉÉ-HH-NN>), egy vagy több | Megerősítetlen: erre épül: F<n>, egy vagy több | Vitatott: <URL> (<ÉÉÉÉ-HH-NN>): <mit állít> vs <URL> (<ÉÉÉÉ-HH-NN>): <mit állít> | Nem igazolt
<soronként egy, számozva: F1, F2, …; a dátum az, amikor az adott forrás megjelent vagy utoljára frissült; Nem igazolt: nem található rá bizonyíték; ha nincs ilyen, a szakasz egyetlen sora: „Nincs”>

## Nyitott kérdések
- K1: <a szükséges döntés> — Szabály: <látható viselkedés vagy üzleti következmény | biztonság, személyes adat, hitelesítés, fizetés vagy visszafordíthatatlan éles adat | nincs hozzáférés>
  - Lehetőségek: A) <lehetőség> · B) <lehetőség> [· C) <lehetőség>]
  - Javasolt: <betű> — Miért: <ok>
<számozva: K1, K2, …; ha nincs ilyen, a szakasz egyetlen sora: „Nincs”>

## Eredeti kérés
> <eredeti cím>
>
> <eredeti leírás; minden sora „> ” jellel kezdődik, az üres sor egy magában álló „>”; ha nincs leírás, a szakasz csak a cím sora>
```

Improvement szakaszai (a <típusonkénti szakaszok> helyére):
```markdown
## Jelenlegi állapot
<egy-két mondat: hogyan működik most>

## Cél
- <mit mérünk> — Most: <érték> (<hogyan mérték>) — Cél: <érték>, soronként egy; ha refaktornál nincs szám, a Most és a Cél a kód konkrét állapota

## Viselkedésváltozás
Igen: <mit vesz észre a felhasználó> | Nem: refaktor, a viselkedés nem változhat

## Változatlan viselkedés
- Lefedi: <útvonal a repó gyökerétől> › <teszt neve>, soronként egy | Nincs
- Karakterizációs tesztek, elsőként megírva a Kód olvasva commiton: <útvonal a repó gyökerétől> › <teszt neve> — Rögzíti: <milyen viselkedést>, soronként egy | Nincs

## Megvalósítás vázlata
1. <útvonal a repó gyökerétől> — <a változtatás>

## Tesztek
- Teszt: <útvonal a repó gyökerétől> › <teszt neve> — Ellenőrzi: <mit ellenőriz>, soronként egy

## Kockázatok
- <mi romolhat el> — Elkapja: <teszt vagy ellenőrzés> | Nem kapja el: <miért>, soronként egy | Nincs
```

Kitöltött példa (Improvement):
```markdown
# Plan: oszlopméretű WebP/AVIF képek a dokumentumban, az eredeti megmarad

## Összefoglaló
A tervdokumentum minden képe az eredeti, 1–1,5 MB-os teljes oldalas PNG-ként töltődik le, pedig a dokumentum oszlopa sokkal kisebben mutatja. Egy képekkel teli terv minden olvasója körülbelül 9 MB-ot vár hideg betöltéskor egy 26 képes tervnél. A változtatás után a dokumentum oszlopméretű WebP vagy AVIF változatokat kap, a teljes méretű nézet és a letöltés pedig az érintetlen eredetit.

## Háttér
- Repó: mimukodik/agent-native
- Kód olvasva: ccda269c
- Terület: Plan › tervoldal › a dokumentum képei
- Tervdokumentum: Nincs
- Kapcsolódó issue-k:
  - BER-893 — kapcsolódik
  - BER-897 — kapcsolódik

## Hatókör
- Benne van:
  - Az URL, amelyről a dokumentum a https://plan-uploads.mimukodik.hu címen tárolt képet betölti: a `PlanImageViewer`-ben (képblokkok, Markdown-képek) és a BlockNote képblokkjában
  - Visszaesés az eredetire, ha egy változat nem töltődik be
- Nincs benne:
  - A tárolt fájl és az URL-je: soha nem kicsinyítjük, nem tömörítjük újra és nem írjuk át
  - A Cloudflare képátalakítás bekapcsolása a zónára: berek-változtatás, amely ennek a telepítése előtt élesedik
  - A hajtás alatti képek lusta betöltése (K1)

## Jelenlegi állapot
A dokumentum `<img>` eleme és a teljes méretű lightbox is a tárolt feltöltési URL-t használja, így a böngésző az eredeti képernyőképet tölti le. A tervdokumentum a BlockNote szerkesztő, amelynek képblokkja a BlockNote saját blokkja, és egyáltalán nem a `PlanImageViewer`-en keresztül rajzol.

## Cél
- Hideg betöltéskor átvitt képbájtok a 26 képes terven — Most: körülbelül 9 MB (az issue adata: 26 teljes oldalas, 2×-es PNG, darabonként 1–1,5 MB; a változtatás előtt újramérendő a Chrome DevTools › Network lapon, Disable cache mellett) — Cél: kevesebb, mint az újramért Most fele, ugyanígy mérve
- A dokumentum képeinek formátuma — Most: PNG (az `<img>` a tárolt eredetit tölti) — Cél: WebP vagy AVIF
- Változatot betöltő képek a BlockNote képblokkokban — Most: egy sem (kódolvasás: a blokk a BlockNote saját blokkja, F1) — Cél: minden kép, amely a https://plan-uploads.mimukodik.hu címen van

## Viselkedésváltozás
Igen: a dokumentum képei oszlopméretű WebP vagy AVIF formában érkeznek és gyorsabban töltődnek; a teljes méretű nézet és a letöltés továbbra is az eredeti PNG-t mutatja.

## Változatlan viselkedés
- Lefedi: Nincs
- Karakterizációs tesztek, elsőként megírva a Kód olvasva commiton: Nincs

## Megvalósítás vázlata
1. templates/plan/app/components/plan/plan-image-delivery.ts — új: a https://plan-uploads.mimukodik.hu `/uploads/` alatti https URL-jéhez 960 px-es `src`, 480/960/1920-as `srcSet` és `sizes` a `/cdn-cgi/image/width=<w>,fit=scale-down,format=auto,onerror=redirect/<útvonal>` mintára; minden más URL-re `null`.
2. templates/plan/app/components/plan/PlanImageViewer.tsx — a dokumentum `<img>` eleme a segédfüggvényt használja, és hibánál egyszer visszaesik az eredetire; a lightbox `<img>` eleme és a letöltés a `src`-t tartja meg.
3. templates/plan/shared/plan-blocknote-schema.ts — a böngésző lecserélhesse a BlockNote saját `image` specifikációját, amely a `...defaultBlockSpecs` révén kerül be; a szerveroldali séma megtartja.
4. templates/plan/app/components/editor/blocknote/PlanBlockNoteEditor.tsx — a séma olyan `image` specifikációval épül, amely szerkeszthető és csak olvasható nézetben is a segédfüggvényen át rajzol, a blokkban pedig a tárolt URL marad.

## Tesztek
- Teszt: templates/plan/app/components/plan/PlanImageViewer.spec.tsx › delivers responsive previews but opens the untouched original — Ellenőrzi: a dokumentum `<img>` elemén a 960-as változat, a `srcset` és a `sizes` van; a lightbox `<img>` elemén az eredeti URL
- Teszt: templates/plan/app/components/plan/PlanImageViewer.spec.tsx › falls back without retrying a failed transformation and handles a new file — Ellenőrzi: egyetlen visszaesés az eredetire, újrapróbálási hurok nélkül
- Teszt: templates/plan/app/components/plan/PlanImageViewer.spec.tsx › leaves other origins, local files and already transformed URLs alone — Ellenőrzi: csak a plan-uploads URL-ek változnak
- Teszt: templates/plan/e2e/table-cells/images.browser.ts › BlockNote image delivery with editable=false — Ellenőrzi: egy valódi, plan-uploads URL-ű BlockNote képblokk a változat `src` és `srcset` értékével rajzol (ugyanez a teszt editable=true értékkel is fut)
- Teszt: templates/plan/e2e/table-cells/images.browser.ts › a hidden plan body reveals with an image below the fold — Ellenőrzi: az a terv is megjelenik, amelynek BlockNote képblokkja a hajtás alatt kezdődik

## Kockázatok
- A teljes méretű nézet vagy a letöltés a változatot kapja az eredeti helyett — Elkapja: templates/plan/app/components/plan/PlanImageViewer.spec.tsx › delivers responsive previews but opens the untouched original
- A zónán ki van kapcsolva az átalakítás, vagy elfogyott a havi keret, ezért a változatok hibára futnak — Elkapja: templates/plan/app/components/plan/PlanImageViewer.spec.tsx › falls back without retrying a failed transformation and handles a new file
- Egy kép, amely el sem kezd töltődni, rejtve tartja a tervet, mert a terv csak akkor jelenik meg, ha minden `<img>` eleme kész — Elkapja: templates/plan/e2e/table-cells/images.browser.ts › a hidden plan body reveals with an image below the fold
- Valós használatban kisebb a bájtmegtakarítás, mint a tesztben — Nem kapja el: nincs automatikus mérés; az Igazolás DevTools-mérése fedi le

## Elfogadási feltételek
- [ ] A 26 képes terv hideg betöltése kevesebb, mint fele annyi képbájtot visz át, mint a változtatás előtti mérés — Igazolja: a Cél mérése
- [ ] A dokumentumban a képek WebP vagy AVIF formában érkeznek — Igazolja: a Cél mérése
- [ ] A teljes méretű nézet az eredeti PNG-t mutatja — Igazolja: teszt templates/plan/app/components/plan/PlanImageViewer.spec.tsx › delivers responsive previews but opens the untouched original
- [ ] A BlockNote képblokkok szerkeszthető és csak olvasható nézetben is a változatot töltik be — Igazolja: teszt templates/plan/e2e/table-cells/images.browser.ts › BlockNote image delivery with editable=false

## Igazolás
- Videó (a változtatás után): Chrome DevTools › Network, Disable cache, a 26 képes terv hideg betöltése a változtatás után, a képsorok típusával és méretével, végül dupla kattintás egy képre, amely az eredeti PNG-t tölti be
- Tesztek:
  - templates/plan/app/components/plan/PlanImageViewer.spec.tsx › delivers responsive previews but opens the untouched original
  - templates/plan/e2e/table-cells/images.browser.ts › BlockNote image delivery with editable=false
- CI-ellenőrzések: Lint & format, Typecheck, Fast tests, Plan E2E tests, Build

## Feltételezések
- F1: A dokumentumot a BlockNote saját képblokkja rajzolja, ezért a `PlanImageViewer` módosítása önmagában nem éri el — Miért: a tervséma a BlockNote alapértelmezett specifikációit terjeszti ki, köztük az `image`-et — Bizonyíték: templates/plan/shared/plan-blocknote-schema.ts:236 @ ccda269c `...defaultBlockSpecs,`
- F2: A szövegblokkok Markdown-képein nem kell a lusta betöltésen változtatni — Miért: már most lustán töltődnek — Bizonyíték: templates/plan/app/components/plan/PlanMarkdownReader.tsx:175 @ ccda269c `loading="lazy"`
- F3: A 26 képes terv a plan-d93074c75c324204 — Miért: a méréshez egy rögzített terv kell — Bizonyíték: Nem igazolt

## Nyitott kérdések
- K1: Ebben az issue-ban töltődjenek-e lustán a hajtás alatti képek? A terv csak akkor jelenik meg, ha minden `<img>` eleme kész (templates/plan/app/components/plan/PlanDocumentRevealBeacon.tsx:35 @ ccda269c `const imagesReady = [...body.querySelectorAll("img")].every(`), így egy görgetésre váró kép rejtve tartja a tervet — Szabály: látható viselkedés vagy üzleti következmény
  - Lehetőségek: A) A BlockNote képblokkok úgy töltődnek, mint most; egy külön issue előbb úgy alakítja a megjelenítést, hogy csak a látótér közeli képekre várjon, és csak utána kapcsolja be a lusta betöltést · B) Ebben az issue-ban módosul a megjelenítés és kapcsol be a lusta betöltés
  - Javasolt: A — Miért: a bájtcél nem függ a lusta betöltéstől, a megjelenítés hibája pedig minden olvasónak üresen hagyja a tervet
- K2: Be van-e kapcsolva a telepítés előtt a Cloudflare képátalakítás a plan-uploads.mimukodik.hu zónára, a fiók havi keretén belül? A Cloudflare-fiók és a mimukodik/berek ebben a sessionben nem olvasható — Szabály: nincs hozzáférés
  - Lehetőségek: A) valaki, akinek van hozzáférése, megerősíti, vagy a telepítés előtt bekapcsolja a berekben · B) telepítés ellenőrzés nélkül; ha ki van kapcsolva, minden változat visszaesik az eredetire, és a bájtcél nem teljesül
  - Javasolt: A — Miért: átalakítás nélkül a változtatás semmit nem takarít meg

## Eredeti kérés
> Plan images: serve lighter pictures in the document, keep the original for full size
>
> Screen pictures in plans are full-page PNGs captured at 2× scale, each 1–1.5 MB. A plan with 26 of them downloads about 9 MB on a cold load, even though the document column shows each one far smaller than its real size.
```
