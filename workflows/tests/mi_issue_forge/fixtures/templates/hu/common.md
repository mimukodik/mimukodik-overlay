# <Terület>: <mi a hiba vagy mi változik, ahogy a felhasználó látja; a „# ” utáni teljes sor legfeljebb 80 karakter, a Terület pedig a Háttér › Terület sorban megnevezett alkalmazás>

## Összefoglaló
<Pontosan 3 mondat: (1) mi történik, vagy mire van szükség; (2) kit érint és hogyan; (3) mi lesz más, ha ez elkészül.>

## Háttér
- Repó: <tulajdonos/repó>
- Kód olvasva: <8 karakteres commit SHA; az issue-ban minden „@ <SHA>” ezt használja, kivéve a régebbi változatra írt sort, amely így áll: <útvonal>:<sor> @ <régebbi SHA> `<idézet>` -> <útvonal>:<sor> @ <ez a SHA> `<idézet>`>
- Terület: <alkalmazás> › <oldal> › <komponens>
- Tervdokumentum: <link> | Nincs
- Kapcsolódó issue-k:
  - <azonosító> — <ez az issue blokkolja | blokkolja ezt az issue-t | kapcsolódik>, soronként egy; ha nincs ilyen, ezt írd: „- Kapcsolódó issue-k: Nincs”

## Hatókör
- Benne van:
  - <soronként egy változás>
- Nincs benne:
  - <soronként egy tétel>, vagy egyetlen sor: „  - Nincs”
- Kutatási megbízás (csak Research; más típusnál ezt a pontot hagyd ki):
  - Döntés: <a döntés, amelyet a válasz szolgál>
  - Időszak: <az időszak, amelyet a források, a kód és a kiadások lefednek>
  - Források: <először elsődleges források, utána független elemzések, a legfrissebbek elöl>
  - Szabályok a webes forrásokra: <a webes forrásokra vonatkozó szabályok szó szerint, a Feltételezések Bizonyíték mezőjével mint formátummal>
  - Kérdések: <az elfogadási feltételek, sorrendben>
  - Keresések:
    - <n>. kérdés: „<kiinduló keresés>”; ellene: „<keresés, amely a várt válasz ellen szóló bizonyítékot keresi>”
  - Összehasonlítás szempontjai: <a szempontok, amelyek szerint a lehetőségeket összehasonlítja>
  - Eredmény: <egy terv, az issue egy kommentjében linkelve, minden kérdésre válasszal, minden állítás mellett a bizonyítékával, a Megerősítetlen állításokkal a Feltételezések között>

<típusonkénti szakaszok>

## Elfogadási feltételek
- [ ] <egy megfigyelhető eredmény; Researchnél egy kérdés, amelyre az eredmény válaszol> — Igazolja: <teszt <útvonal> › <teszt neve> | Követés: <teszt vagy belépési pont> -> <kód> | az Igazolás videója | Reprodukálás lépései, <n>. lépés | Elvárt működés, <n>. lépés | a Cél mérése, csak ha a mérés egymagában eldönti a feltételt | a kutatás eredménye>; a helyességről szóló feltétel olyan ellenőrzést nevez meg, amely elbukik, ha a változás rossz (teszt vagy Követés)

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
