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

Feature szakaszai (a <típusonkénti szakaszok> helyére):
```markdown
## Felhasználói igény
- Kinek: <mely felhasználóknak vagy szerepköröknek>
- Igény: <egy mondat: mit nem tudnak ma megtenni>
- Miért: <egy mondat: mit ad nekik>

## Elvárt működés
- Kiindulás: <teljes URL vagy a képernyő neve>
- Bejelentkezve: <szerepkör vagy tesztfiók> | Nincs bejelentkezve
- Előfeltételek: <beállítás = érték; beállítás = érték> | Nincs
1. <egy művelet: pontosan annak a felirata, amire kattintani kell, vagy pontosan a szöveg, amit be kell gépelni> → <mi látszik utána; a látható szöveget szó szerint idézd>
2. <egy művelet> → <mi látszik utána>

## Szélső esetek
- <egy helyzet> → <mi látszik; a látható szöveget szó szerint idézd>, soronként egy | Nincs

## UI / design
<link a wireframe-re a tervdokumentumban> | Nincs UI-változás | Nem kell wireframe: <ok>

## Megvalósítás vázlata
1. <útvonal a repó gyökerétől> — <a változtatás>

## Tesztek
- Teszt: <útvonal a repó gyökerétől> › <teszt neve> — Ellenőrzi: <mit ellenőriz>, soronként egy
```

Kitöltött példa (Feature):
```markdown
# Plan: archiválás, visszaállítás és törlés a terv ⋮ menüjéből, Eltávolítás alatt

## Összefoglaló
A tervoldal ⋮ menüjében nincs Archiválás, ezért egy tervet csak a tervlistában lévő kártyájáról lehet archiválni. A tulajdonosoknak, adminoknak és szerkesztőknek, akiknél nyitva van egy terv, vissza kell menniük a listára, hogy félretegyék. A változtatás után a tervoldal ⋮ menüje és a tervkártya menüje is az Eltávolítás ponttal végződik, amelynek almenüjében az Archiválás vagy a Visszaállítás az archívumból és a meglévő törlés található.

## Háttér
- Repó: mimukodik/agent-native
- Kód olvasva: 23aefe88
- Terület: Plan › tervoldal › ⋮ menü (Tervműveletek)
- Tervdokumentum: Nincs
- Kapcsolódó issue-k:
  - BER-679 — kapcsolódik
  - BER-952 — kapcsolódik

## Hatókör
- Benne van:
  - Eltávolítás almenü (Archiválás vagy Visszaállítás az archívumból, elválasztó, Törlés...) a tervoldal ⋮ menüjének végén, a különálló Törlés... helyén
  - Ugyanez az almenü a nem törölt tervkártya menüjében, csak ha a néző szerkesztheti a tervet
  - Sikerüzenet a tervoldalon végzett archiválás és visszaállítás után
- Nincs benne:
  - Hogy ki archiválhat vagy törölhet tervet; a szerveroldali ellenőrzések nem változnak
  - A nézethez kötött listagyorsítótárak optimista frissítése (BER-952)
  - A Töröltek fül kártyamenüje

## Felhasználói igény
- Kinek: hosztolt tervek tulajdonosainak, adminjainak és szerkesztőinek
- Igény: a tervoldalról nem tudják archiválni vagy visszaállítani a tervet, csak a tervlistában lévő kártyájáról.
- Miért: a terv nyitott állapotban is félretehető, nem kell visszamenni a listára.

## Elvárt működés
- Kiindulás: egy piszkozat állapotú hosztolt terv tervoldala
- Bejelentkezve: a terv tulajdonosa
- Előfeltételek: Beállítások › Nyelv › A felület nyelve = Magyar (hu-HU)
1. Kattints a jobb felső „Tervműveletek” ⋮ gombra → a menü utolsó pontja „Eltávolítás”.
2. Vidd az egeret az „Eltávolítás” fölé → megnyílik egy almenü „Archiválás”, egy elválasztó és „Törlés...” ponttal.
3. Kattints az „Archiválás” pontra → mindkét menü bezárul, a tervoldal ugyanazon az URL-en és görgetési helyen nyitva marad, és megjelenik „Az Archiváltak közé került.” üzenet.
4. Kattints a „Tervműveletek” gombra, majd vidd az egeret az „Eltávolítás” fölé → az almenüben az „Archiválás” helyén „Visszaállítás az archívumból” áll.
5. Kattints a „Visszaállítás az archívumból” pontra → megjelenik a „Visszaállítva az archívumból.” üzenet.
6. Kattints a „Tervműveletek” gombra, vidd az egeret az „Eltávolítás” fölé, kattints a „Törlés...” pontra → mindkét menü bezárul, utána megnyílik a „Törlöd ezt: terv?” párbeszédablak, benne a fókusszal.
7. Kattints a „Mégse” gombra → a párbeszédablak bezárul, a terv nem törlődik.
8. Nyisd meg a tervlistát, az „Összes” fület, és egy általad szerkeszthető terv kártyájának menüjét → a menüben ugyanaz az „Eltávolítás” almenü látszik; az ottani „Archiválás” üzenet nélkül kiveszi a kártyát az „Összes” listából.

## Szélső esetek
- A néző a terv hozzászólója vagy olvasója → a „Tervműveletek” menüben nincs „Eltávolítás”.
- A terv helyi fájl vagy helyi híd módban van nyitva → a „Tervműveletek” menüben nincs „Eltávolítás”.
- Olyan kártya, amelynek tervét a néző nem szerkesztheti → a menüjében nincs „Eltávolítás” és „Archiválás” sem.
- Az archiválás szokásos szerverhibával elbukik → a terv megtartja előző állapotát, és megjelenik a „Nem sikerült archiválni a tervet.” üzenet.
- Az archiválás csak részben készült el → a terv újratöltődik, és megjelenik „A frissítés csak részben fejeződött be. Újrapróbálás előtt töltsd újra a tervet; a megjegyzések már mentve lehetnek.” üzenet.
- Az első archiválási kérés még folyamatban van → az „Archiválás” pont le van tiltva.
- Az almenü választás nélkül, Escape-pel zárul be → nem nyílik párbeszédablak, és semmi nem változik.
- Kártya a „Töröltek” fülön → a menüje továbbra is közvetlenül a „Visszaállítás” és a „Végleges törlés” pontot mutatja.

## UI / design
Nem kell wireframe: egyetlen almenü, ugyanúgy felépítve, mint a menü meglévő Exportálás almenüje

## Megvalósítás vázlata
1. templates/plan/app/pages/PlansPage.tsx — kis közös Eltávolítás almenü `DropdownMenuSub`-ból, az Exportáláshoz hasonlóan; a jogosultsági feltételt és a callbackeket minden hívó maga adja át.
2. templates/plan/app/pages/PlansPage.tsx — a tervoldal Törlés blokkja Eltávolítás lesz, `currentPlanDeleteTarget` feltétellel; a Törlés... továbbra is a `pendingReaderMenuActionRef`-et állítja, és a gyökérmenü `onCloseAutoFocus` kezelője nyitja meg a párbeszédablakot.
3. templates/plan/app/pages/PlansPage.tsx — a nem törölt kártya műveletei az Eltávolítás alá kerülnek, amely csak akkor látszik, ha a `plan.viewerCanEdit` igaz.
4. templates/plan/app/pages/PlansPage.tsx — a `handleArchivePlan` tervoldali opciót kap: a `planBundleQueryKey(planId, viewerQueryScope)` foltozása, mentése és visszagörgetése a `PlanStatusControl` mintájára, sikerüzenet csak a tervoldalról, a mutáció külön `useUpdatePlanStatus` példányon (`archiveStatus`), a ponton `disabled={archiveStatus.isPending}`.
5. templates/plan/app/i18n/en-US.ts — `plansPage.overview.remove`, `plansPage.reader.archiveSucceeded`, `plansPage.reader.unarchiveSucceeded`.
6. templates/plan/app/i18n/hu-HU.ts — ugyanez a három kulcs magyarul.

## Tesztek
- Teszt: templates/plan/app/pages/PlansPage.menu-item-closes-before-dialog.spec.tsx › Remove submenu (BER-807) › Delete… in the Remove submenu closes both menus and opens the dialog on the page — Ellenőrzi: elsőként készül, a 23aefe88-on piros; a párbeszédablak csak a két menü bezárulása után nyílik meg
- Teszt: templates/plan/app/pages/PlansPage.menu-item-closes-before-dialog.spec.tsx › Remove submenu (BER-807) › reverses the page label, writes archived/draft and shows page-only success toasts — Ellenőrzi: az `archived` és `draft` küldött értéket, a felirat cseréjét és mindkét üzenetet
- Teszt: templates/plan/app/pages/PlansPage.menu-item-closes-before-dialog.spec.tsx › Remove submenu (BER-807) › rolls the page bundle and base lists back on an ordinary archive error — Ellenőrzi: a terv- és listagyorsítótár visszakapja az előző állapotot
- Teszt: templates/plan/app/pages/PlansPage.menu-item-closes-before-dialog.spec.tsx › Remove submenu (BER-807) › gates page Remove for viewer — Ellenőrzi: olvasó ⋮ menüjében nincs Eltávolítás
- Teszt: templates/plan/app/pages/PlansPage.menu-item-closes-before-dialog.spec.tsx › Remove submenu (BER-807) › shows card Remove only for viewerCanEdit=false — Ellenőrzi: a néző által nem szerkeszthető kártyán nincs Eltávolítás és Archiválás
- Teszt: templates/plan/e2e/plan-remove.spec.ts › archive and unarchive from the plan page persist after reload (BER-807) — Ellenőrzi: archiválás, visszaállítás és újratöltés után a terv `draft`, és újra Archiválást kínál

## Elfogadási feltételek
- [ ] Olyan terven, amelyet a néző kezelhet, az Eltávolítás › Archiválás nyitva hagyja a tervoldalt, és „Az Archiváltak közé került.” üzenetet mutatja — Igazolja: Elvárt működés, 3. lépés
- [ ] Az almenü Törlés... pontja a meglévő törlési párbeszédablakot csak a két menü bezárulása után nyitja meg — Igazolja: teszt templates/plan/app/pages/PlansPage.menu-item-closes-before-dialog.spec.tsx › Remove submenu (BER-807) › Delete… in the Remove submenu closes both menus and opens the dialog on the page
- [ ] A tervkártya menüje ugyanazt az Eltávolítás almenüt mutatja — Igazolja: Elvárt működés, 8. lépés
- [ ] Aki nem kezelheti a tervet, annak a tervoldalon nincs Eltávolítás — Igazolja: teszt templates/plan/app/pages/PlansPage.menu-item-closes-before-dialog.spec.tsx › Remove submenu (BER-807) › gates page Remove for viewer
- [ ] Az archiválás és a visszaállítás újratöltés után is megmarad — Igazolja: teszt templates/plan/e2e/plan-remove.spec.ts › archive and unarchive from the plan page persist after reload (BER-807)

## Igazolás
- Videó (a változtatás után): éles környezet, egy eldobható terv, az Elvárt működés 1–8. lépése
- Tesztek:
  - templates/plan/app/pages/PlansPage.menu-item-closes-before-dialog.spec.tsx › Remove submenu (BER-807) › Delete… in the Remove submenu closes both menus and opens the dialog on the page
  - templates/plan/app/pages/PlansPage.menu-item-closes-before-dialog.spec.tsx › Remove submenu (BER-807) › gates page Remove for viewer
  - templates/plan/e2e/plan-remove.spec.ts › archive and unarchive from the plan page persist after reload (BER-807)
- CI-ellenőrzések: Lint & format, Typecheck, Fast tests, Plan E2E tests, Build

## Feltételezések
- F1: A visszaállítás továbbra is `draft` állapotot ír, nem az archiválás előttit — Miért: ma is így működik — Bizonyíték: templates/plan/app/pages/PlansPage.tsx:3254 @ 23aefe88 `const newStatus = archive ? "archived" : "draft";`
- F2: Ha az Eltávolítás rejtve marad a néző által nem szerkeszthető kártyán, senki nem veszít jogot — Miért: a szerver szerkesztői jog nélkül már most elutasítja az állapotváltást — Bizonyíték: templates/plan/actions/update-visual-plan.ts:770 @ 23aefe88 `await assertPlanEditor(args.planId);`
- F3: A tervoldal megtartja a feltételét: tulajdonos, admin és szerkesztő — Miért: a `canManagePlan` erre a szerepkör-ellenőrzésre épül — Bizonyíték: templates/plan/app/pages/PlansPage.tsx:2504 @ 23aefe88 `return role === "owner" || role === "admin" || role === "editor";`
- F4: Az archiválás saját mutációs példányt kap — Miért: a szöveg automatikus mentése ugyanazt az `updatePlan` megfigyelőt használja, és elejthetné az archiválás visszagörgetését — Bizonyíték: templates/plan/app/pages/PlansPage.tsx:5542 @ 23aefe88 `await updatePlan.mutateAsync(`
- F5: Csak az en-US és a hu-HU nyelvhez kellenek új kulcsok — Miért: a Plan app ezt a kettőt szállítja — Bizonyíték: templates/plan/app/i18n/index.ts:8 @ 23aefe88 `"hu-HU": () => import("./hu-HU"),`

## Nyitott kérdések
Nincs

## Eredeti kérés
> Plan: archive (and unarchive) from the plan page's ⋮ menu, beside Delete
>
> it should be possible to archive or delete from the top-right menu of the plan editor too.
```
