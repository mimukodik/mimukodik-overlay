A szabályok az angol megfelelőjében vannak: `skeleton-runbook.md`.

`title`: `<témaglyph> <tárgy>: <a kérdés, amelyre az oldal válaszol>`, vagy `<témaglyph> <ISSUE-KULCS> · <tárgy>: <a kérdés, amelyre az oldal válaszol>`

````markdown
:::info
📌 **Mire jó ez az oldal?** <A kérdés, amelyre válaszol, egy mondatban.>

🔗 **Issue:** [<ISSUE-KULCS> · <az issue címe>](<az issue URL-je>)
:::

## ⚡ 0. Röviden

:::success
- <témaglyph> **<Önmagában megálló állítás, ponttal a végén, nem kettősponttal záruló címke.>** <Egy-két mondat.>
:::

---

## <a cím témaglyphje> 1. <Hogyan működik a rendszer, kérdésként vagy állításként a részeiről, nem a tüneteiről>

```mermaid
flowchart LR
  A["<glyph> <összetevő>"] -->|"<mi halad át>"| B["<glyph> <összetevő>"]
```

- 🔧 **<Egy rész, amelyet a kérés megnevez, például egy végpont>:** <mit csinál a rendszerben, és ha a kérés megnevezi, a fájl, amely megvalósítja>
- 🔧 **<A következő rész, például egy szolgáltatás vagy egy titkos kulcs>:** <mit csinál a rendszerben>
- ⚠️ **<Egy hibaok vagy korlát, amelyet a kérés megnevez>:** <mi romlik el ott>

---

## <témaglyph> 2. <Az utak összevetése>

| Út | <Mit fed le> | Ki csinálja | Állapot |
| --- | --- | --- | --- |
| **<glyph> A) <út>** | <…> | <ki> | ❌ <miért nem működik most> |
| **<glyph> B) <út>** | <…> | <ki> | ✅ <működik; mire képes csak ez az út> |

:::info
🧭 **Ajánlás:** <Melyik út melyik esetre, és miért.>
:::

---

## <témaglyph> 3. <Mit kell előbb összegyűjteni>

| Bemenet | Formátum | Honnan | <Az érték ebben az esetben> |
| --- | --- | --- | --- |
| **<név>** | <az alak, amelyet egy értelmező elfogad> | <egy parancs vagy egy kattintási útvonal> | `<érték>` |

:::warning
❗ **<A csapda>:** <Mit veszít el a kért lépés, vagy melyik későbbi kért lépést rontja el.>
:::

---

## 🛠️ 4. Lépésről lépésre: <mit csinálunk>

1. <glyph> **<Lépés>:** <egy mondat, a példaértékkel>.
2. <glyph> **<Lépés>:** <egy mondat>:

```yaml
<a pontos kódrészlet>
```

3. 🧪 **<Egy ellenőrzés, amelyet a kérés megnevez>:** <egy mondat, az előfeltételével, ha a kérés megadja>

```bash
<a pontos parancs>
```

✅ **Ellenőrzés:** <Az ellenőrzés várt kimenete, ahogy a kérés megnevezi.>

4. ✅ **<Végső ellenőrzés>:** <egy mondat>

```bash
<a pontos parancs>
```

✅ **Ellenőrzés:** <A várt kimenet, ahogy a kérés megnevezi.>

---

## 🆘 5. Eszkaláció: <ki veszi át, és mikor>

- ⏱️ **Mikor:** <A pont, amelyet a kérés megnevez: egy időkorlát, egy ellenőrzés, amely még mindig elbukik>
- 👤 **Kihez:** <A személy vagy szerepkör, akit a kérés megnevez, és hogy hogyan érhető el, ha a kérés ezt megmondja>

---

## <témaglyph> 6. <Egy korlát, amelybe csak néhány olvasó ütközik>

<Egy-két mondat arról, ki ütközik bele, és miért.>

| <Tétel> | <Jellemző> | <Jellemző> |
| --- | --- | --- |
| `<érték>` | <…> | <…> |

:::warning
⚠️ **<Korlát>:** <Mit akadályoz, és ki oldhatja fel, ha a kérés megmondja.>
:::

---

## ⚠️ 7. Ismert hiányok

| # | Hiány | Teendő |
| --- | --- | --- |
| H1 | ❌ <Mi nem működik, és hol van beállítva> | <Ki mit csinál>, <ISSUE-KULCS> |
| H2 | 🧷 <Egy hiány, amely egy másik issue-hoz tartozik> | <ISSUE-KULCS>; <a kerülőút addig> |
````
