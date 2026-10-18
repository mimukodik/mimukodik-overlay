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
