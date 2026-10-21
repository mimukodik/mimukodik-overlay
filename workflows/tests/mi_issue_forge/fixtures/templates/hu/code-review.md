# Code review módszer

Ezt a módszert kövesd, valahányszor egy változást nézel át: a mi-issue-forge review-promptjában és a szállítási rended független review lépésében. Azt mondja meg, hogyan nézz át. Hogy mit kell ellenőrizni, mi számít blokkolónak, mi a verdikt és a válasz formátuma, azt az a prompt vagy szállítási rend mondja meg, amely a reviewt kérte; ahol eltér ettől a fájltól, az az irányadó.

## Olvasás

- Olvasd végig a teljes diffet az alapághoz képest, minden fájlját.
- Minden megváltozott hunknál olvasd el a teljes függvényt, metódust vagy tesztet, amelyben áll, ne csak a megváltozott sorokat.
- Kövesd minden megváltozott függvény hívóit, és azt a kódot, amelyet egy megváltozott hívás most elér, ameddig a változás hathat rájuk.
- Minden bizonyítékként megnevezett tesztnél kövesd végig az utat, amelyet ténylegesen bejár, a teszttől a kódig, amelyet futtat. Az a teszt, amely el sem éri a megváltozott kódot, semmit nem bizonyít róla.
- Minden új vagy módosított kommentet, doksit és üzenetet vess össze azzal a kóddal, amelyet leír.

## Keresés

- Jelölt az a hely, amelyhez konkrét hibát tudsz megnevezni: ez a bemenet vagy állapot ezt a rossz eredményt adja. A hibát írd le, mielőtt megítéled.
- Minden jelöltet ellenőrizz a kódban: futtasd, vagy kövesd addig, amíg látod, hogy a hiba bekövetkezik-e.
- A megnevezhető hibájú jelölt bekerül a hibák közé, blokkolóként vagy nem blokkolóként; szó nélkül soha ne dobd el. Amit nem tudtál megerősíteni, nem blokkolóként jelezd, azzal, amit ellenőriztél.

## Bizonyíték

- Minden blokkoló hiba idézi azt a kódsort, amelyre épül, fájl:sor `kód` alakban; piros ellenőrzésnél vagy elbukó tesztnél a parancsot és a kimenetét.
- A bizonyítékot magad állítsd elő; a szerző összefoglalója nem bizonyíték.

## Besorolás

- Az a komment, doksi vagy üzenet, amely nem igazat állít a kódról, blokkoló, ha rossz helyre vagy rossz működéshez vezeti az olvasót: rossz függvény, alapérték vagy út.
- A laza, de senkit félre nem vezető megfogalmazás nem blokkoló.

## Amit nem teszel

- Ne változtass kódot, ne pusholj, és magad ne javíts semmit: te jelzed a hibát, a kódot egy külön javító lépés változtatja meg.
- Ne kommentelj a pull requestre, ne változtasd a leírását, és ne merge-eld.
