A szabályok az angol megfelelőjében vannak: `skeleton-plan.md`.

`title`: `<témaglyph> <tárgy>`

````markdown
:::info
📌 **Státusz:** <span data-type="status" data-color="blue">TERV</span> <Egy mondat: hol tart a terv.>

🔗 **Tényalap:** [<glyph> <az oldal címe>](<Docmost alap-URL>/s/<tér>/p/<slugId>)
:::

## ⚡ 0. Röviden

:::success
- <témaglyph> **<Önmagában megálló állítás, ponttal a végén, nem kettősponttal záruló címke.>** <Egy-két mondat.>
:::

---

## 🗺️ 1. Hatókör és szándékos kihagyások

| A kérésben | Hol van a tervben |
| --- | --- |
| **<A kérés egy tétele>** | <A szakasz vagy azonosító, amely lefedi> |

<div data-type="callout" data-callout-type="note">

✋ **Szándékosan kihagyva:**

- <témaglyph> **<Tétel>:** <miért, és hová kerül helyette, ha a kérés megmondja>

</div>

---

## 🧭 2. Döntésnapló

| # | Döntés | Ki döntött |
| --- | --- | --- |
| D1 | <A felhasználó döntése, az ő szavaival, ahol azok számítanak> | <span data-type="status" data-color="green">FELHASZNÁLÓ</span> |
| G1 | <Amit a kérés rögzítettként ad, nem a felhasználó választásaként: egy korlát, egy határidő, egy felelős; soha nem olyan döntés, amelyet nyitva hagy> | <span data-type="status" data-color="green">ADOTT</span> |
| P1 | <A döntésekből és az adottságokból levont javaslat> | <span data-type="status" data-color="blue">JAVASLAT</span> <az azonosítók, amelyekből következik> |

---

## 🔬 3. <A tények, amelyek a tervet alakítják>

<Egy mondat, amely azonosítóval megnevezi azt a néhány tényt, amely a legtöbb döntést meghatározza.>

<details>
<summary>🔬 <Mind az N tény, forrással és következménnyel> (kinyitható)</summary>
<div data-type="detailsContent">

| # | Tény | Forrás | Mi következik belőle |
| --- | --- | --- | --- |
| F1 | <Tény> | [<glyph> <forrás>](<URL>) | ➡️ <Következmény, a döntés azonosítójával> |
| F2 | <Tény> | **Kérés** | ➡️ <Következmény, a döntés azonosítójával> |

</div>
</details>

---

## <témaglyph> 4. <A terv egy területe; területenként egy szakasz>

<details>
<summary>👤 User storyk: US1–US<n> (kinyitható)</summary>
<div data-type="detailsContent">

| # | Mint… | szeretném, hogy… | mert… | ✅ Elfogadás |
| --- | --- | --- | --- | --- |
| US1 | 👤 <szerepkör> | <mit szeretne> | <miért> | <Bárki által elvégezhető ellenőrzés, és az eredmény, amellyel teljesül> |

</div>
</details>

<A terület diagramja, mátrixa, katalógustáblázata vagy két oszlopa.>

:::warning
❗ **Vázlat:** <Minek kell megtörténnie, mielőtt ez a rész végleges lesz.>
:::

---

## 🛣️ 5. <A munka sorrendje>

```mermaid
flowchart LR
  S["🧪 0. <mérések>"] --> A["<glyph> 1. <fázis>"]
  A --> B["<glyph> 2. <fázis>"]
```

| # | Mit mérünk | Miért | Állapot |
| --- | --- | --- | --- |
| S1 | <Mit mérünk, és hogyan, ahol a kérés megmondja> | <A döntés vagy szakasz, amelyet eldönt> | <span data-type="status" data-color="red">MÉRENDŐ</span> |

---

## ⚠️ 6. Kockázatok és nyitott döntések

| # | Téma | Javaslat |
| --- | --- | --- |
| K1 | <Kockázat vagy nyitott döntés> | <Javasolt kezelés, vagy a mérés, amely eldönti> |

### 📎 Aloldalak

<div data-type="subpages"></div>
````
