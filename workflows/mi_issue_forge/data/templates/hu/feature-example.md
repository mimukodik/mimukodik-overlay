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
