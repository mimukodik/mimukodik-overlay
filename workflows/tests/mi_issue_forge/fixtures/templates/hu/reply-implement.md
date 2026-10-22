# Megvalósítás válasza

A kulcsok és az értékek angolul maradnak.

A Translation-only értékébe yes csak akkor kerül, ha a pull request minden megváltozott fájljában csak fordított szöveg változott, utána a projekt saját ellenőrzésének parancsa (minden kulcs minden nyelven megvan, a helyőrzők egyeznek) és a kimenete; ha bármi más is változott, vagy a projektnek nincs ilyen ellenőrzése, no.

Ha a pull request reviewra kész, és minden elfogadási feltétel teljesült, a prompt 4. lépése szerint ellenőrizve, ezt válaszold:

```json
{
  "PR": "<a pull request URL-je>",
  "Preview": "<ahogy a prompt mondja>",
  "Translation-only": "<yes: <az ellenőrzés parancsa> → <a kimenete> | no>"
}
```

Minden más esetben, akkor is, ha a pull request draft maradt, ezt válaszold:

```json
{"Needs human": "<mi akadályoz, a pull request URL-jével, ha van>"}
```
