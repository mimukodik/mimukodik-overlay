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
