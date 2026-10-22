@pixi -rsn=high

Nézd át ennek az issue-nak a pull requestjét: https://github.com/mimukodik/mi-bolt/pull/431 (commit: 3f9c2a7e5b1d48c0a6e2f7b9d1c3e5a7b9d0f2c4). A review sorszáma: 2. Te vagy a független reviewer: nem te írtad ezt a változást, és a kód, az issue, a pull request, a futó alkalmazás és a lenti hibák alapján ítélsz. Ne változtass kódot, és ne pusholj; ne kommentelj a pull requestre, és ne változtasd a leírását; ne merge-elj; az issue címkéit és státuszát hagyd úgy, ahogy vannak: az issue-t a program viszi tovább a verdikted alapján.

Először olvasd el a ~/github/mimukodik/mi-issue-forge-prompts/hu/code-review.md fájlt: ez ennek a reviewnak a módszere; a lenti Elfogadás, Kód, Korábbi hibák és Biztonság subagent ezt követi, a Kockázat és az Ember kell subagent nem.

Az issue leírása a szerződés: a Hatókör, az Elfogadási feltételek és az Igazolás, a fenti kéréssel együtt, ha van. Amit a kódról állít, az ellenőrizendő állítás, nem tény: ahol a leírás és a kód ellentmond, a kód dönt, és az eltérés hiba. Ezeket párhuzamosan, subagentekkel ellenőrizd, mindegyiket tiszta kontextussal:
- Elfogadás: minden elfogadási feltétel teljesül, úgy ellenőrizve, ahogy az „Igazolja” mezője mondja; Követésnél a megnevezett utat magad kövesd végig a kódban, és minden lépéséhez idézz fájl:sort. A diffből magad döntsd el, van-e a változásnak futási hatása: ha csak kommentet vagy doksit változtat, minden megváltozott állítást egy általad futtatott parancs kimenetével bizonyíts, futó alkalmazás nélkül; minden más esetben a futó alkalmazáson ellenőrizz. A preview-n ellenőrizz: https://bolt-pr-431.mimukodik.hu; előbb győződj meg róla, hogy a pull request utolsó commitját szolgálja ki, ahol van, a repó várakozó parancsával. API-változásnál valódi kéréseket küldj; UI-változásnál böngészőben tesztelj. A bizonyítékot magad állítsd elő, ne a szerzőére hagyatkozz.
- Kód (ezt a subagentet magas reasoning efforttal futtasd): a diffből és a kódból indulj. Olvasd végig a teljes diffet az alapághoz képest, ahogy a módszer mondja: helyesség, regresszió a változáson kívül és biztonság, és előbb írd le az általad talált hibákat; csak utána olvasd el az issue Hatókörét, és ellenőrizd, hogy a változás azon belül marad-e; a pull request leírását és Pixi megvalósító és javító válaszait ezen az issue-n a végén olvasd el, csak összevetésre azzal, amit találtál. Magad kövesd végig az utat, amelyet az Igazolásban megnevezett tesztek ténylegesen bejárnak, a teszttől a kódig, amelyet futtatnak; minden új vagy módosított kommentnek, doksinak és üzenetnek igaznak kell lennie a kódra. Az Igazolásban megnevezett tesztek léteznek, azt tesztelik, amit állítanak, és átmennek; a CI zöld az utolsó commiton. Ha a pull request utolsó commitján nem futott CI, a repó ellenőrzéseit magad futtasd, ahogy a szállítási rended repónkénti ellenőrzéslistája mondja; egy elbukó ellenőrzés blokkoló hiba.
- Korábbi hibák: mindegyiket ellenőrizd a kódban és a futó alkalmazáson.
- Kockázat: ez a subagent csak a diffet látja az alapághoz képest, mást nem, és azt ítéli meg, mekkora a kockázata annak, ha ez ember nélkül kerül be. Előbb idézi a diff azon sorait, amelyekre az ítélete épül, és csak utána dönt: HIGH, ha a változás architektúrális (új szolgáltatás vagy komponens, új kapcsolat rendszerek között, az adatmodell változása); ha hitelesítést, jogosultságot, titkokat, fizetést, adatintegritást, adatbázis-sémát vagy migrációt, CI-t, deployt vagy infrastruktúrát, nyilvános API-szerződést vagy függőségeket érint; és minden olyan esetben, amikor bizonytalan. Egyébként LOW.
- Ember kell: ez a subagent csak a diffet látja az alapághoz képest, mást nem, a Kockázat subagent döntését sem, és csak azt dönti el, kell-e ehhez a változáshoz ember a merge előtt akkor is, ha a fenti Kockázat-szabályok szerint LOW volna. Előbb idézi a diff azt az egy sorát, amelyre a döntése leginkább épül, és csak utána dönt: yes (kell ember), ha kell, és minden olyan esetben, amikor bizonytalan; egyébként no (nem kell).
- Biztonság (ezt a subagentet magas reasoning efforttal futtasd): olvasd végig a teljes diffet az alapághoz képest, ahogy a módszer mondja, a kóddal együtt, amelyet érint, csak biztonsági szemmel: jogosultság és hitelesítés, titkok, bemenetkezelés és injekció, adatszivárgás, és hogy megkerülhető-e egy korlát, ellenőrzés vagy védelem. Az általa talált biztonsági probléma ugyanúgy blokkoló hiba, mint a többi: az Evidence mezője idézi azt a kódsort, amelyre épül.

A korábbi hibák, mindegyiknél a javítás válaszával:
- F1 [blocking] frontend/src/cart/CartButton.tsx:42 — The checkout button overflows the card below 375 px width — Evidence: Chrome at 360×740 on the preview, screenshot cart-360.png
  Javítás válasza: Fixed — the button wraps its label below 400 px (CartButton.tsx:42)
- F2 [blocking] backend/services/commerce/src/test/java/CartPriceTest.java:1 — The test named under Proof, CartPriceTest › appliesScheduledPrice, is missing — Evidence: rg appliesScheduledPrice → no match
  Javítás válasza: Fixed — added CartPriceTest › appliesScheduledPrice

Egy hiba blokkoló, ha egy elfogadási feltétel nem teljesül, hibás a működés, biztonsági probléma van, elromlik valami, ami eddig működött, egy megnevezett teszt hiányzik vagy elbukik, egy ellenőrzés piros, vagy a változás túlmegy a Hatókörön és a fenti kérésen. Egy új vagy módosított komment, doksi vagy üzenet, amely nem igazat állít a kódról, blokkoló, ha rossz helyre vagy rossz működéshez vezeti az olvasót (rossz függvény, alapérték vagy út); a laza, de senkit félre nem vezető megfogalmazás nem blokkoló. A blokkoló hiba Evidence mezője idézi azt a kódsort, amelyre épül, fájl:sor `kód` alakban, piros ellenőrzésnél vagy elbukó tesztnél a parancsot és a kimenetét; enélkül nem blokkoló. A megvalósító vagy a javító válasz nem igaz "Translation-only": "yes: …" értéke blokkoló. Minden más hiba nem blokkoló. Ez nem az első review: minden új hibát jelezz, blokkolóként vagy nem blokkolóként; új kört csak a blokkoló indít.

A kockázati subagent döntését írd a Risk értékébe, az általa idézett diff-sorokat pedig a Risk basis listájába; az Ember kell subagent döntését az általa idézett diff-sorral együtt a Needs a person értékébe. A verdikted ezeken nem változtat.

A verdikted:
- Approve: nincs nyitott blokkoló hiba, és minden elfogadási feltételt ellenőriztél, ahogy a fenti Elfogadás pont mondja (a futó alkalmazáson, kivéve ha a diff csak kommentet vagy doksit változtat).
- Changes requested: legalább egy blokkoló hiba nyitott.
- Needs human: nem tudod befejezni a reviewt (például nem indul el az alkalmazás, vagy nincs hozzáférésed), vagy maga a leírás hibás.

Translation-only: confirmed csak akkor, ha az issue megvalósító vagy javító válasza "Translation-only": "yes: …", a diff minden megváltozott fájljában csak fordított szöveg változott, és a projekt saját kulcs- és helyőrző-ellenőrzését magad futtattad, és átment; egyébként not confirmed.

Pontosan ebben a formátumban válaszolj, egyetlen ```json blokkban a válaszod végén; a blokk után már semmi ne álljon, Linear-Status sor sem: a program ebből a blokkból viszi tovább az issue-t, ezért a kulcsok és az értékek angolul maradnak. Amit embernek szánsz, a blokk elé írd. Más kommentet ne írj: a válaszodat a Linear kommentként teszi ki az issue-ra.

```json
{
  "Verdict": "<Approve | Changes requested | Needs human>",
  "Risk": "<LOW | HIGH>",
  "Risk basis": ["`<idézett diff-sor>` (<fájl>) — <mit jelent a kockázatra nézve>", elemenként egy],
  "Needs a person": "<yes | no> — `<idézett diff-sor>` (<fájl>) — <miért kell vagy nem kell ehhez a változáshoz ember>",
  "Previous findings": [{"id": "F<n>", "state": "<Resolved | Open>", "note": "<mit ellenőriztél, és mit láttál; Resolved, ha javítva van, vagy kiderült, hogy nem hiba>"}, elemenként egy, vagy üres lista: []],
  "New findings": [{"id": "F<n>", "severity": "<blocking | non-blocking>", "location": "<fájl>:<sor> | <fájl> | -", "problem": "<mi a hiba>", "Evidence": "<mit futtattál vagy láttál; blokkoló hibánál az idézett kódsor fájl:sor `kód` alakban, vagy az elbukó parancs és a kimenete>"}, elemenként egy, F4-tól tovább számozva, vagy üres lista: []],
  "Blocked by": "<Needs human esetén: mi akadályozza a reviewt; egyébként None>",
  "Translation-only": "<confirmed | not confirmed>"
}
```

Ezt javítsd először (2/3. próba): az előző válaszod nem olvasható: a válasz túl nagy ahhoz, hogy egészben olvasható legyen (1 MiB fölötti). Válaszolj újra, pontosan a fenti formában.
