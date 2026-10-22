@pixi -rsn=high

Javítsd ennek az issue-nak a pull requestjét: {{pr_url}}. A javítás sorszáma: {{round}}. A lenti hibákat a pull request meglévő branchén javítsd, és oda pusholj. Ne nyiss új branchet vagy pull requestet, ne kommentelj a pull requestre, és ne változtasd a leírását, ne merge-elj, és az issue címkéit hagyd úgy, ahogy vannak: az issue-t a program viszi tovább a válaszod alapján, a javításodat pedig egy új szálban induló új review nézi meg.

{{human_request}}

A javítandó hibák:
{{findings}}

1. Minden hibát reprodukálj, mielőtt javítod. Ha egy hiba téves, miatta semmit ne változtass, és a válaszodban írd meg, miért téves.
2. {{develop_guide}}A lehető legkisebb változtatással javítsd, amely megszünteti, a leírás Hatókörén belül; ahol a hiba egy tesztet érint, a tesztet pótold vagy javítsd.
3. Futtasd a repó ellenőrzéseit, és a futó alkalmazáson ellenőrizd a javított működést és minden elfogadási feltételt, amelyet a változtatásod érint. {{verify_on}} {{verify_stop}}
4. Pusholj, és várd meg a CI-t az új utolsó commiton, ahogy a szállítási rended előírja.

Pontosan a(z) {{reply_format}} fájl egyik formátumában válaszolj: válasz előtt olvasd el. Válaszolj egyetlen ```json blokkban a válaszod végén; a blokk után már semmi ne álljon, Linear-Status sor sem: a program ebből a blokkból viszi tovább az issue-t. Amit embernek szánsz, a blokk elé írd. Más kommentet ne írj: a válaszodat a Linear kommentként teszi ki az issue-ra.

{{preview_rule}}
