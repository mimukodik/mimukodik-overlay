@pixi -rsn=high

Dolgozd ki ezt az issue-t: írd át a leírását úgy, hogy pusztán ebből meg lehessen valósítani a munkát, és a jóváhagyónak elég legyen az Összefoglalót, a Feltételezéseket és a Nyitott kérdéseket elolvasnia. Csak tervezz: ne commitolj, és ne nyiss branchet vagy pull requestet. Az issue címkéit és státuszát hagyd úgy, ahogy vannak: az issue-t a program viszi tovább a válaszod alapján.

1. Először nézd meg, nincs-e duplikátum. Ha egy régebbi issue, amelynek a státusza nem Done, Canceled vagy Duplicate, ugyanerről szól, ez az issue annak duplikátuma: semmit ne változtass, és ugorj egyenesen a válaszra. Ha más kapcsolódó issue-t találsz, jegyezd fel, hogy az új leírás mentésekor kapcsolódóként, blokkolóként vagy blokkoltként összekösd őket ezzel.

2. Válaszd ki a típust:
   - Bug: másképp működik, mint kellene.
   - Feature: új funkció a felhasználóknak.
   - Improvement: működik, de lehetne jobb. Ide tartozik a refaktor és a technikai adósság is; ilyenkor a viselkedés nem változhat.
   - Research: az eredmény válasz vagy döntés, nem kód. Csak a közös vázat használja.

3. Járj utána. Ami komolyabb utánajárást igényel, azt add ki subagenteknek.
   - Keresd meg a repót és az érintett kódot. Minden állítást, amit a kódról vagy a működéséről teszel, bizonyítékkal támassz alá: fájl:sor annak a commitnak a SHA-jával, amelyen olvastad, és egy rövid idézet a kódból, vagy a futtatott parancs és a kimenete. Amit nem tudtál igazolni, az hipotézis: vedd fel a Feltételezések közé, Bizonyíték: Nem igazolt jelöléssel.
   - Bug: reprodukáld lokálisan vagy stagingen, éles adaton soha. Készíts róla videót a videós skillel; ha nem sikerül, írd be: „Nem készült: <ok>”. Ha a kiváltó ok nem derül ki, írd le a legvalószínűbb magyarázatot, és vedd fel a Feltételezések közé.
   - Research: a kutatási tervet a Plan appban írd meg, és linkeld a Háttér szakaszban; ebből a tervből fog lefutni a kutatás. Benne legyen, milyen döntést szolgál a válasz; a hatókör (mi van benne és mi nincs, és melyik időszak); a forrásstratégia (először elsődleges források, például hivatalos dokumentáció, szabványok, forráskód és gyártói bejelentések, utána független elemzések, a legfrissebbek elöl); a lenti szabályok a webes forrásokra; a megválaszolandó kérdések, ugyanazok, mint az elfogadási feltételek; a keresések, amelyekkel indul, kérdésenként legalább eggyel, amely a várt válasz ellen szóló bizonyítékot keresi; a szempontok, amelyek szerint a lehetőségeket összehasonlítja; és mit tartalmaz az eredmény: minden kérdésre választ, minden állítás mellett a bizonyítékával, a Megerősítetlen állításokat pedig a Feltételezések között.
   - Szabályok a webes forrásokra, minden webes forrásra, amit használsz, és a kutatási tervben is: keress alaposan, több különböző kereséssel, és a válaszod ellen szóló bizonyítékot is keresd, ne csak a mellette szólót. Csak olyan forrásra hivatkozz, amelyet megnyitottál, és amely maga állítja azt, amire hivatkozol. Egy állítás csak akkor megerősített, ha még két megnyitott forrás is ugyanezt állítja, mindhárom más-más kiadótól, és egyik sem a többi átvétele. Minden webes állítás mellé írd oda a bizonyítékát, a sablon Bizonyíték mezőjének formátumában. Amit így nem tudsz megerősíteni, az Megerősítetlen jelöléssel marad, és a Feltételezések közé kerül; az a következtetés, amely csak Megerősítetlen állításokra épül, maga is a Feltételezések közé kerül, Megerősítetlen jelöléssel. Ahol a források ellentmondanak egymásnak, mindkettőt add meg a dátumával, ne átlagold őket.
   - Ha egy folyamatábra, wireframe vagy diagram segít, rajzold meg a Plan appban, és linkeld a Háttér szakaszban.

4. Készítsd el az új leírást a típus sablonjával. Minden szakaszt a formátuma szerint tölts ki; ahol nincs mit írni, oda a sablon üres értéke kerüljön (ha mást nem ad meg, „Nincs”). Researchnél a <típusonkénti szakaszok> sort hagyd ki. Az eredeti kérést szó szerint tartsd meg az Eredeti kérés szakaszban; ha a leírásban már van Eredeti kérés szakasz, azt hagyd úgy, ahogy van.

5. Minden kérdést, amelyet az issue, a kommentek és a kód nyitva hagy, írj bele a leírásba, mert az issue jóváhagyója ott olvassa. A Nyitott kérdések közé írd, ha az alábbiak közül legalább egy igaz rá, különben a Feltételezések közé:
   - látható viselkedést változtat vagy üzleti következménye van, és legalább két észszerű megoldás közül lehet választani;
   - biztonságot, személyes adatot, hitelesítést vagy fizetést érint, vagy visszafordíthatatlanul módosít éles adatot;
   - olyan hozzáférést igényel, amellyel nem rendelkezel.
   A Feltételezéseknél add meg a döntésedet és az okát, a Nyitott kérdéseknél a lehetőségeket és a javaslatodat. A tervet a döntésedre vagy a javaslatodra építsd.

6. Ments. Előbb olvasd el újra az issue-t. Ha már nincs rajta a pixi-elaborating címke, rajta van a pixi-skip, vagy már nincs Triage-ben, valaki más átvette: ne ments semmit, és ezt válaszold: „Needs human: Menet közben átvették; semmit nem mentettem.” Különben:
   - Kész a leírás: mentsd az új leírást, utána kösd össze a kapcsolódó issue-kat ezzel.
   - Nem tudod befejezni a leírást, mert egy szakaszt feltételezéssel vagy nyitott kérdéssel sem lehet kitölteni (például nem tudod megnyitni a repót), vagy mert a kérés olyan ellentmondást tartalmaz, amit semmilyen feltételezés nem hidal át: a leírást és a kapcsolatokat hagyd úgy, ahogy vannak.
   Utána olvasd vissza az issue-t; ha a mentésed nem ment át (a Linear egy üres sort tehet a kódblokk elé; ez magában nem sikertelen mentés), ismételd meg egyszer. Ha másodszorra sem ment át, ezt válaszold: „Needs human: <mi nem ment át>”.

7. Pontosan az egyik alábbi formátumban válaszolj, és a válaszod a formátum utolsó sorával érjen véget, Linear-Status sor nélkül: a program ebből a formátumból viszi tovább az issue-t, ezért a kulcsszavak angolul maradnak. Más kommentet ne írj: a válaszodat a Linear kommentként teszi ki az issue-ra.

   Ha a kész leírást elmentetted, ezt válaszold:

   Type: <Bug | Feature | Improvement | Research>
   Summary: <egy mondat arról, miről szól most az issue>
   Assumptions: <szám>
   Open questions: <szám>

   Ha ez az issue duplikátum, ezt válaszold:

   Duplicate of: <az eredeti issue azonosítója, például BER-123, más nélkül>

   Minden más esetben ezt válaszold:

   Needs human: <mi hiányzik, és miért nem tudtál továbblépni>

Issue-leírás sablonok (közös váz, típusonkénti szakaszok, kitöltött példák):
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

Bug szakaszai (a <típusonkénti szakaszok> helyére):
```markdown
## Reprodukálás lépései
- Kiindulás: <teljes URL vagy a képernyő neve>
- Bejelentkezve: <szerepkör vagy tesztfiók> | Nincs bejelentkezve
- Előfeltételek: <beállítás = érték; beállítás = érték> | Nincs
1. <egy művelet: pontosan annak a felirata, amire kattintani kell, vagy pontosan a szöveg, amit be kell gépelni>
2. <egy művelet>

## Tényleges eredmény
<egy mondat; a látható szöveget szó szerint idézd>

## Elvárt eredmény
<egy mondat; a látható szöveget szó szerint idézd>

## Környezet
- Észlelve: <helyi | staging | éles>, <ÉÉÉÉ-HH-NN>
- Reprodukálva: <helyi | staging> | Nem sikerült reprodukálni: <ok>
- Verzió: <tag vagy deploy neve> (<SHA>)
- Böngésző / eszköz: <név és verzió> | Nem releváns

## Gyakoriság
<m> reprodukálási próbából <n>

## Hatás
- Súlyosság: <Blokkoló | Súlyos | Kisebb | Kozmetikai; az elsőt válaszd, amelyik illik: Blokkoló = a fő folyamat nem végezhető el; Súlyos = a fő folyamat hibás eredménnyel zárul, vagy csak kerülőúttal végezhető el; Kisebb = csak a fő folyamaton kívüli folyamat érintett; Kozmetikai = csak a megjelenés hibás>
- Kit érint: <mely felhasználókat vagy szerepköröket>
- Kerülőút: <hogyan kerülik meg a felhasználók> | Nincs

## Reprodukció bizonyítéka
<link a hibáról bármilyen javítás előtt készült videóra> | Nem készült: <ok>

## Kiváltó ok
- Hely: <útvonal a repó gyökerétől>:<sor> @ <SHA> `<idézett kód>`; helyenként egy sor
- Miért hibás: <egy vagy két mondat>
- Bizonyosság: Igazolt — <parancs és kimenete | elbukó teszt> | Hipotézis

## Javítás módja
1. <útvonal a repó gyökerétől> — <a változtatás>

## Regressziós teszt
- Teszt: <útvonal a repó gyökerétől> › <teszt neve>
- Ellenőrzi: <mit ellenőriz>
- Elbukik ezen: <SHA>
```

Kitöltött példa (Bug):
```markdown
# Plan: magyar felületen az eszköztár legfeljebb 1 mp-ig angol feliratokat mutat

## Összefoglaló
Ha egy magyar felületnyelvű felhasználó megnyit vagy újratölt egy tervoldalt, a felső eszköztár legfeljebb egy másodpercig angol feliratokat mutat, mielőtt magyarra vált. Ez minden ilyen felhasználót érint, akinek a böngészője nem magyar nyelvű, minden betöltéskor. A javítás után az eszköztár az első képkockától magyar feliratokat mutat.

## Háttér
- Repó: mimukodik/agent-native
- Kód olvasva: 23aefe88
- Terület: Plan › tervoldal › felső eszköztár
- Tervdokumentum: Nincs
- Kapcsolódó issue-k:
  - BER-539 — kapcsolódik

## Hatókör
- Benne van:
  - Az a nyelv, amellyel a Plan app először renderel
- Nincs benne:
  - A szerveroldali renderelés és a gyorsítótára
  - Más alkalmazások fordításai

## Reprodukálás lépései
- Kiindulás: https://plan.mimukodik.hu/plans/plan-84d0685cd1ef46df
- Bejelentkezve: bármely felhasználó
- Előfeltételek: Beállítások › Nyelv › A felület nyelve = Magyar (hu-HU); a böngésző nyelve = en-GB; Chrome DevTools › Network throttling = Fast 4G
1. Nyomd meg a Ctrl+Shift+R-t, hogy az oldal gyorsítótár nélkül töltődjön újra.
2. Figyeld a felső eszköztárat, amíg az oldal be nem töltődik.

## Tényleges eredmény
Az eszköztár 250–930 ms-ig a „Read”, „Edit” és „Share” feliratot mutatja, utána az „Olvasás”, „Szerkesztés” és „Megosztás” feliratot.

## Elvárt eredmény
Az eszköztár az első látható képkockától az „Olvasás”, „Szerkesztés” és „Megosztás” feliratot mutatja.

## Környezet
- Észlelve: éles, 2026-10-13
- Reprodukálva: helyi
- Verzió: main-131 (23aefe88)
- Böngésző / eszköz: Chrome 141, asztali gép

## Gyakoriság
3 reprodukálási próbából 3

## Hatás
- Súlyosság: Kozmetikai
- Kit érint: azokat a felhasználókat, akiknek a felülete magyar, a böngészőjük nyelve viszont nem
- Kerülőút: a böngésző nyelvét magyarra állítani

## Reprodukció bizonyítéka
[ber-931-before.mp4](https://uploads.linear.app/example/ber-931-before.mp4)

## Kiváltó ok
- Hely: templates/plan/app/root.tsx:135 @ 23aefe88 `return getLocaleInitScript();`
- Hely: packages/core/src/localization/server.ts:104 @ 23aefe88 `const safeLocale = normalizeLocaleCode(options.locale) ?? DEFAULT_LOCALE;`
- Miért hibás: az init script nem kap paramétert, ezért a DEFAULT_LOCALE-ból (en-US) indul, és a tárolt hu-HU beállítás csak az oldal kirajzolása után érvényesül.
- Bizonyosság: Igazolt — `pnpm tsx -e "import { getLocaleInitScript } from './packages/core/src/localization/server'; console.log(getLocaleInitScript())"` → `…"locale":"en-US","preference":"system"…`

## Javítás módja
1. templates/plan/app/root.tsx — a getLocaleInitScript hívása a tárolt beállítással.
2. packages/core/src/localization/server.ts — ha nem kap nyelvet, a DEFAULT_LOCALE előtt a tárolt beállítást használja.

## Regressziós teszt
- Teszt: packages/core/src/localization/server.spec.ts › uses the stored hu-HU preference over an en-GB browser
- Ellenőrzi: tárolt hu-HU és en-GB böngészőnyelv mellett az init script hu-HU nyelvet ad
- Elbukik ezen: 23aefe88

## Elfogadási feltételek
- [ ] hu-HU felületi nyelv és en-GB böngésző mellett az eszköztár az első képkockától a teljes betöltésig egyetlen angol feliratot sem mutat — Igazolja: az Igazolás videója
- [ ] Tárolt hu-HU beállítás és en-GB böngésző mellett az init script hu-HU nyelvet ad — Igazolja: teszt packages/core/src/localization/server.spec.ts › uses the stored hu-HU preference over an en-GB browser

## Igazolás
- Videó (a változtatás után): a Reprodukálás lépései háromszor, az első képkockától magyar feliratokkal
- Tesztek:
  - packages/core/src/localization/server.spec.ts › uses the stored hu-HU preference over an en-GB browser
- CI-ellenőrzések: Lint & format, Typecheck, Fast tests, Plan E2E tests, Build

## Feltételezések
- F1: A tárolt nyelvi beállítás erősebb a böngésző nyelvénél — Miért: a felhasználó a beállításokban ezt választotta — Bizonyíték: packages/core/src/client/i18n.tsx:232 @ 23aefe88 `resolveLocaleFromPreference(preference, browserLanguageCandidates())`

## Nyitott kérdések
Nincs

## Eredeti kérés
> Plan toolbar flashes English
>
> plan app: magyar nyelvnél a toolbar gombjai angolul villannak fel betöltéskor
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

Kitöltött példa (Research):
```markdown
# Porta: Pixi Codexen, Claude Code-on, futásonkénti váltással vagy pixi2-vel?

## Összefoglaló
Pixi a Codex harness-en fut, amelynek kimenetvágása és nehezen felülírható beépített promptjai időt és ismételt fájlolvasást visznek el, Claude Code-on pedig Pixit még soha nem tesztelték. Greg és Gábor egy élő beszélgetésben dönt arról, hogy Pixi a Codexen marad, átáll Claude Code-ra, futásonként választ, vagy kap egy második botot (pixi2) Claude Code-on. Ez a kutatás minden lehetőség mért költségét, töréspontjait és munkáját viszi el erre a beszélgetésre.

## Háttér
- Repó: mimukodik/porta
- Kód olvasva: 8db84db5
- Terület: Porta › Linear bot › harness-választás
- Tervdokumentum: https://plan.mimukodik.hu/plans/plan-example-ber-951
- Kapcsolódó issue-k:
  - BER-287 — kapcsolódik
  - BER-711 — kapcsolódik
  - BER-827 — kapcsolódik
  - BER-295 — kapcsolódik
  - BER-214 — kapcsolódik
  - BER-716 — kapcsolódik
  - MIM-538 — kapcsolódik
  - MIM-514 — kapcsolódik

## Hatókör
- Benne van:
  - Ugyanaz a Pixi-feladat Codexen és Claude Code-on futtatva, összevetve a falióra-idő, az eszközhívások, az újraolvasások és a költség alapján
  - Mi törik el ma Claude Code-on: MCP-szerverek, a beszélgetés folytatása sandbox-szünet után, hitelesítés és kvóta
  - A Codexre szabott megfogalmazások Pixi rendszerpromptjában és az overlay skillekben, és a munka, amellyel mindkét harness-hez illenek
  - A négy lehetőség egymás mellett: Codexen marad, átáll, futásonkénti váltás, pixi2
- Nincs benne:
  - Maga az átállás vagy a pixi2 telepítése
  - A rendszerprompt vagy a skillek átírása (BER-827)
  - A Codex kimeneti korlátjának emelése

## Elfogadási feltételek
- [ ] Hogyan aránylik egymáshoz a falióra-idő, az eszközhívások, az újraolvasások és a költség, ha ugyanaz a Pixi-feladat egyszer Codexen, egyszer Claude Code-on fut? — Igazolja: a kutatás eredménye
- [ ] Működnek-e ma berek-en egy Claude Code-futásnál az MCP-szerverek (BER-287), a folytatás sandbox-szünet után (BER-711), a hitelesítés és a kvóta: mindegyikre működik, eltörik vagy nem mért? — Igazolja: a kutatás eredménye
- [ ] Pixi rendszerpromptjának és overlay skilljeinek mely sorai feltételeznek Codexet, és mennyi munkával működnek mindkét harness-en? — Igazolja: a kutatás eredménye
- [ ] A maradás, az átállás, a futásonkénti váltás és a pixi2 közül mibe kerül mindegyik munkában, futási költségben és kockázatban, és mit kell jóváhagynia az üzleti oldalnak? — Igazolja: a kutatás eredménye

## Igazolás
- Videó (a változtatás után): Nem szükséges: kutatás, a termékben semmi nem változik
- Tesztek: Nincs
- CI-ellenőrzések: Nincs

## Feltételezések
- F1: A futásonkénti váltás Linearen már létezik: egy üzenetben a `--claude` Claude Code-on indítja a munkamenetét — Miért: a linearbot a munkamenet létrehozásakor a jelzőt a claudecode harness-re képezi le — Bizonyíték: services/linearbot/src/overrides.ts:38 @ 8db84db5 `claude: "claudecode",`
- F2: Minden összehasonlító futás saját Linear-szálat kap — Miért: a szál ahhoz a harness-hez kötött, amellyel létrejött, és a váltás a korábbi állapot nélkül indítja újra a munkát — Bizonyíték: services/linearbot/src/session-api.ts:833 @ 8db84db5 `// A thread is pinned to the harness it was created with; the API rejects a`
- F3: A pixi2-höz nem kell új harness-kód: egy második linearbot-telepítés alapból Claude Code-ot használhat — Miért: az alapértelmezett harness környezeti beállítás — Bizonyíték: services/linearbot/src/server.ts:54 @ 8db84db5 `defaultHarnessType: optionalEnv("LINEARBOT_DEFAULT_HARNESS"),`
- F4: Claude Code-on Pixi összeállított promptja a Claude Code saját rendszerpromptja után kerül, nem helyette — Miért: ettől függ, hogy a „nehezen felülírható beépített promptok” gondja az átállással együtt költözik-e — Bizonyíték: crates/harness-server/src/claude.rs:247 @ 8db84db5 `command.args(["--append-system-prompt-file", "AGENTS.md"]);`
- F5: A Claude Code-futás a `--opus` jelzőt használja — Miért: a porta ezt a Claude Opus 5.5-re képezi le — Bizonyíték: services/linearbot/src/overrides.ts:56 @ 8db84db5 `opus: "claude-opus-5-5",`
- F6: A Claude Opus 5.5 elérhető Claude Code-ban — Miért: az összevetéshez mindkét oldalon a jelenlegi csúcsmodell kell — Bizonyíték: Megerősítetlen: https://technews.tw/2026/09/23/anthropic-upgrades-claude-with-new-opus-5-5-model/ (2026-09-23)
- F7: A Codex-futás a GPT-6.1 Solt használja — Miért: a Codex kínálja, és Pixi rögzített futásai gpt-6.1-sol modellt mutatnak — Bizonyíték: https://www.unite.ai/openai-unveils-gpt-6.1-sol-at-devday-with-new-codex-and-chatgpt-tools/ (2026-09-29), megerősítik: https://techcrunch.com/?p=3171292 (2026-09-29), https://sessionwatcher.com/news/codex-cli-0-161-0-gpt-6-1-sol-default-model (2026-10-16)
- F8: A berek alapból Codexet futtat, és a Claude Code-ot előfizetéses hozzáférési tokennel hitelesíti (az issue az apps/berek/values.yaml-ra hivatkozik) — Miért: ez a kiindulópont és a veszélyben lévő kvóta — Bizonyíték: Nem igazolt
- F9: Pixi rendszerpromptja egyedül az overlay services/sandbox/SYSTEM_PROMPT.md fájlja, és a Codexre szabott sorai között van a 39. sor lekérdezési szabálya — Miért: ez határolja be az ellenőrzendő megfogalmazásokat — Bizonyíték: Nem igazolt
- F10: A Codex egy teljes exec cella kimenetét 10 000 tokennél vágja, és egy beágyazott `max_output_tokens` ezt nem emeli meg — Miért: ezt a vágást kerülné el az átállás — Bizonyíték: Nem igazolt

## Nyitott kérdések
- K1: Melyik Pixi-feladat fut mindkét harness-en? — Szabály: látható viselkedés vagy üzleti következmény
  - Lehetőségek: A) a BER-807 tervezési kérése, egy eldobható másolaton újrajátszva · B) egy új, kis backlog-issue
  - Javasolt: A — Miért: a Codex-futásai már mérve vannak (2 657 075 token két próbálkozásban), és van egy átnézett terv, amelyhez mindkét eredmény mérhető
- K2: Melyik hitelesítő adat fizeti a Claude Code-futásokat? — Szabály: biztonság, személyes adat, hitelesítés, fizetés vagy visszafordíthatatlan éles adat
  - Lehetőségek: A) az előfizetéses hozzáférési token, amelyet a berek állítólag használ (F8) · B) egy külön, tokenenként számlázott API-kulcs
  - Javasolt: B — Miért: a tokenenkénti számlázás a Codex API-áras használatával összevethető költséget ad, és nem fogyasztja a csapat előfizetéses kvótáját
- K3: A mimukodik/berek és a mimukodik/mimukodik-overlay ebben a munkamenetben nem olvasható, ezért az F8 és az F9 ellenőrizetlen marad — Szabály: nincs hozzáférés
  - Lehetőségek: A) olvasási hozzáférés mindkettőhöz a kutatás idejére · B) kutatás csak a porta alapján, az F8 és az F9 Nem igazolt marad
  - Javasolt: A — Miért: a harmadik kérdés az overlay nélkül nem válaszolható meg

## Eredeti kérés
> Talk it through (Greg and me, live): Claude Code instead of Codex behind Pixi, a per-run switch, or a second Pixi
>
> We need to sit down (a real conversation, not a thread) and decide whether Pixi keeps running on Codex, moves to the Claude Code harness, lets a run choose the harness by a parameter, or gets a second bot ("pixi2") on Claude Code beside the Codex one. Before that conversation we should know what each option costs and how it would be done.
```
