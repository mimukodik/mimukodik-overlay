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
