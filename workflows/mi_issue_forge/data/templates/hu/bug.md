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
