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
