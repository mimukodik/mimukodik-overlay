@pixi -rsn=high

Dolgozd ki ezt az issue-t: írd át a leírását úgy, hogy pusztán ebből meg lehessen valósítani a munkát, és a jóváhagyónak elég legyen az Összefoglalót, a Feltételezéseket és a Nyitott kérdéseket elolvasnia. Csak tervezz: ne commitolj, és ne nyiss branchet vagy pull requestet. Az issue címkéit és státuszát hagyd úgy, ahogy vannak: az issue-t a program viszi tovább a válaszod alapján.

1. Először nézd meg, nincs-e duplikátum. Ha egy régebbi issue, amelynek a státusza nem Done, Canceled vagy Duplicate, ugyanerről szól, ez az issue annak duplikátuma: semmit ne változtass, és ugorj egyenesen a válaszra. Ha más kapcsolódó issue-t találsz, jegyezd fel, hogy az új leírás mentésekor kapcsolódóként, blokkolóként vagy blokkoltként összekösd őket ezzel.

2. Válaszd ki a típust:
   - Bug: másképp működik, mint kellene.
   - Feature: új funkció a felhasználóknak.
   - Improvement: működik, de lehetne jobb. Ide tartozik a refaktor és a technikai adósság is; ilyenkor a viselkedés nem változhat.
   - Research: az eredmény válasz vagy döntés, nem kód. Csak a közös vázat használja.

3. Járj utána. Ami komolyabb utánajárást igényel, azt add ki subagenteknek. Ha a repó ezek egyike: mimukodik/agent-native, olvasd el a .agents/guides/HOW_TO_TEST.md fájlját, mielőtt te vagy egy subagent az alkalmazását vagy a tesztjeit futtatjátok, és úgy futtassátok, ahogy az leírja: egy Bug reprodukálásakor, és minden parancsnál, amelynek a kimenetét bizonyítékként adod meg. Ha ez a fájl hiányzik, a Bug „Reprodukálva” sora így szól: „Nem sikerült reprodukálni: HOW_TO_TEST.md hiányzik”.
   - Keresd meg a repót és az érintett kódot. Minden állítást, amit a kódról vagy a működéséről teszel, bizonyítékkal támassz alá: fájl:sor annak a commitnak a SHA-jával, amelyen olvastad, és egy rövid idézet a kódból, vagy a futtatott parancs és a kimenete. Ha a kérés vagy egy régi komment régebbi változatra írt sorszámot idéz, előbb a saját commitján oldd fel (a commitot a `git log -S '<szöveg>'` adja, a sort a `git show <commit>:<útvonal>`), idézd, mi állt ott azon a soron, és csak utána kösd a Kód olvasva commit kódjához, mindkét SHA-val. Egy régi komment függvényneve nem bizonyítja, hogy az a függvény fut. Amit nem tudtál igazolni, az hipotézis: vedd fel a Feltételezések közé, Bizonyíték: Nem igazolt jelöléssel.
   - Bug: reprodukáld lokálisan vagy stagingen, éles adaton soha. Készíts róla videót a videós skillel; ha nem sikerül, írd be: „Nem készült: <ok>”. Ha a kiváltó ok nem derül ki, írd le a legvalószínűbb magyarázatot, és vedd fel a Feltételezések közé.
   - Research: a kutatási megbízást, amelyből a kutatás lefut, a leírásba írd, a Hatókör szakaszba, a Nincs benne lista után, a sablon „Kutatási megbízás:” pontjának alakjában: a kutatás a jóváhagyás után fut le, egy olyan sessionben, amely csak a leírást olvassa. Benne legyen, milyen döntést szolgál a válasz; az időszak (mi van benne és mi nincs, azt a fölötte álló Hatókör adja); a forrásstratégia (először elsődleges források, például hivatalos dokumentáció, szabványok, forráskód és gyártói bejelentések, utána független elemzések, a legfrissebbek elöl); a lenti szabályok a webes forrásokra, szó szerint, de „a sablon Bizonyíték mezőjének formátumában” helyett „a Feltételezések Bizonyíték mezőjének formátumában” álljon; a megválaszolandó kérdések, ugyanazok, mint az elfogadási feltételek; a keresések, amelyekkel indul, kérdésenként legalább eggyel, amely a várt válasz ellen szóló bizonyítékot keresi; a szempontok, amelyek szerint a lehetőségeket összehasonlítja; és mit tartalmaz az eredmény, és hova kerül: minden kérdésre választ, minden állítás mellett a bizonyítékával, a Megerősítetlen állításokat pedig a Feltételezések között, egy tervben, amelyet az issue egy kommentjében linkelnek. Most ne készíts tervet, és a Háttér › Tervdokumentum értéke maradjon „Nincs”: a terv a kutatás futásakor készül.
   - Szabályok a webes forrásokra, minden webes forrásra, amit használsz, és a Kutatási megbízásban is: keress alaposan, több különböző kereséssel, és a válaszod ellen szóló bizonyítékot is keresd, ne csak a mellette szólót. Csak olyan forrásra hivatkozz, amelyet megnyitottál, és amely maga állítja azt, amire hivatkozol. Egy állítás csak akkor megerősített, ha még két megnyitott forrás is ugyanezt állítja, mindhárom más-más kiadótól, és egyik sem a többi átvétele. Minden webes állítás mellé írd oda a bizonyítékát, a sablon Bizonyíték mezőjének formátumában. Amit így nem tudsz megerősíteni, az Megerősítetlen jelöléssel marad, és a Feltételezések közé kerül; az a következtetés, amely csak Megerősítetlen állításokra épül, maga is a Feltételezések közé kerül, Megerősítetlen jelöléssel. Ahol a források ellentmondanak egymásnak, mindkettőt add meg a dátumával, ne átlagold őket.
   - Ha egy Bugnál, Feature-nél vagy Improvementnél folyamatábra, wireframe vagy diagram segít, rajzold meg egy tervben, és linkeld a Háttér szakaszban.

4. Készítsd el az új leírást a típus sablonjával. Minden szakaszt a formátuma szerint tölts ki; ahol nincs mit írni, oda a sablon üres értéke kerüljön (ha mást nem ad meg, „Nincs”). Researchnél a <típusonkénti szakaszok> sort hagyd ki. Az eredeti kérést szó szerint tartsd meg az Eredeti kérés szakaszban; ha a leírásban már van Eredeti kérés szakasz, azt hagyd úgy, ahogy van.

5. Minden kérdést, amelyet az issue, a kommentek és a kód nyitva hagy, írj bele a leírásba, mert az issue jóváhagyója ott olvassa. A Nyitott kérdések közé írd, ha az alábbiak közül legalább egy igaz rá, különben a Feltételezések közé:
   - látható viselkedést változtat vagy üzleti következménye van, és legalább két észszerű megoldás közül lehet választani;
   - biztonságot, személyes adatot, hitelesítést vagy fizetést érint, vagy visszafordíthatatlanul módosít éles adatot;
   - olyan hozzáférést igényel, amellyel nem rendelkezel.
   A Feltételezéseknél add meg a döntésedet és az okát, a Nyitott kérdéseknél a lehetőségeket és a javaslatodat. A leírást a döntésedre vagy a javaslatodra építsd.

6. Ments. Előbb olvasd el újra az issue-t. Ha már nincs rajta a pixi-elaborating címke, rajta van a pixi-skip, vagy már nincs Triage-ben, valaki más átvette: ne ments semmit, és ezt válaszold: {"Needs human": "Menet közben átvették; semmit nem mentettem."} Különben:
   - Kész a leírás: mentsd az új leírást, utána kösd össze a kapcsolódó issue-kat ezzel. Ha a Linear elutasít egy kapcsolatot (például mert a másik issue archivált), hagyd ki; a leírás Kapcsolódó issue-k listájában benne marad. Ez magában nem sikertelen mentés.
   - Nem tudod befejezni a leírást, mert egy szakaszt feltételezéssel vagy nyitott kérdéssel sem lehet kitölteni (például nem tudod megnyitni a repót), vagy mert a kérés olyan ellentmondást tartalmaz, amit semmilyen feltételezés nem hidal át: a leírást és a kapcsolatokat hagyd úgy, ahogy vannak.
   Utána olvasd vissza az issue-t; ha a mentésed nem ment át (a Linear egy üres sort tehet a kódblokk elé; ez magában nem sikertelen mentés), ismételd meg egyszer. Ha másodszorra sem ment át, ezt válaszold: {"Needs human": "<mi nem ment át>"}.

7. Pontosan az egyik alábbi formátumban válaszolj, egyetlen ```json blokkban a válaszod végén; a blokk után már semmi ne álljon, Linear-Status sor sem: a program ebből a blokkból viszi tovább az issue-t, ezért a kulcsok és az értékek angolul maradnak. Amit embernek szánsz, a blokk elé írd. Más kommentet ne írj: a válaszodat a Linear kommentként teszi ki az issue-ra.

   Ha a kész leírást elmentetted, ezt válaszold:

   ```json
   {"Type": "<Bug | Feature | Improvement | Research>", "Summary": "<egy mondat arról, miről szól most az issue>", "Assumptions": <szám>, "Open questions": <szám>}
   ```

   Ha ez az issue duplikátum, ezt válaszold:

   ```json
   {"Duplicate of": "<az eredeti issue azonosítója, például BER-123, más nélkül>"}
   ```

   Minden más esetben ezt válaszold:

   ```json
   {"Needs human": "<mi hiányzik, és miért nem tudtál továbblépni>"}
   ```

Issue-leírás sablonok (közös váz, típusonkénti szakaszok, kitöltött példák):
Olvasd el ezeket a fájlokat a ~/github/mimukodik/mi-issue-forge-prompts mappában, és kövesd őket. Először a hu/common.md-t, majd ha eldöntötted a típust, csak annak a típusnak a fájljait:
- Bug: hu/bug.md, hu/bug-example.md
- Feature: hu/feature.md, hu/feature-example.md
- Improvement: hu/improvement.md, hu/improvement-example.md
- Research: hu/research-example.md
