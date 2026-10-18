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
