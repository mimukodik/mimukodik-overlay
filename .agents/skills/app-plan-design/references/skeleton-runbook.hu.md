A szabályok az angol megfelelőjében vannak: `skeleton-runbook.md`.

````mdx
---
title: "<témaglyph> <ISSUE-KULCS> · <tárgy>: <a kérdés, amelyre a dokumentum válaszol>"
brief: "<A kérdés, amelyre válaszol, egy mondatban.>"
---

<Callout id="opening" tone="info">

🔗 **Issue:** [<ISSUE-KULCS> · <az issue címe>](<az issue linkje>)

</Callout>

## ⚡ 0. Röviden

<Callout id="in-short" tone="success">

- <témaglyph> **<Önmagában megálló állítás.>** <Egy-két mondat> (<a sor azonosítója, amelyre épül, ha van>).

</Callout>

---

## <témaglyph> 1. <Hogyan működik, kérdésként vagy állításként>

<Diagram id="s1-how">

```html
<div class="diagram-panel" data-rough><div class="diagram-node"><glyph> <összetevő><br><span class="diagram-muted"><a mögötte álló fájl></span></div><span class="diagram-pill"><mi halad át> →</span><div class="diagram-node"><glyph> <összetevő><br><span class="diagram-muted"><a mögötte álló fájl></span></div></div>
```

```css
.diagram-panel { display: flex; gap: 12px; align-items: center; }
```

</Diagram>

- 🔧 **<Mechanizmus>:** <mit csinál, a fájllal együtt, amely megvalósítja>
- ⚠️ **<Határeset>:** <mi romlik el ott, és mit nem ront el>

---

## <témaglyph> 2. <Az utak összevetése>

<Table id="s2-ways" columns={["Út", "<Mit fed le>", "Ki csinálja", "Állapot"]} rows={[
  ["<glyph> A) <út>", "<…>", "<ki>", "❌ <miért nem működik most>"],
  ["<glyph> B) <út>", "<…>", "<ki>", "✅ <működik; mire képes csak ez az út>"],
]} />

<Callout id="s2-choice" tone="decision">

🧭 **Ajánlás:** <Melyik út melyik esetre, és miért.>

</Callout>

---

## <témaglyph> 3. <Mit kell előbb összegyűjteni>

<Table id="s3-inputs" columns={["Bemenet", "Formátum", "Honnan", "<Az érték ebben az esetben>"]} rows={[
  ["<név>", "<az alak, amelyet egy értelmező elfogad>", "<egy parancs vagy egy kattintási útvonal>", "`<érték>`"],
]} />

<Callout id="s3-trap" tone="warning">

❗ **<A csapda>:** <Mi romlik el egy későbbi lépésben, ha kimarad.>

</Callout>

---

## 🛠️ 4. Lépésről lépésre: <mit csinálunk>

1. <glyph> **<Lépés>:** <egy mondat, a példaértékkel>.
2. <glyph> **<Lépés>:** <egy mondat>:

```yaml
<a pontos kódrészlet>
```

3. 🧪 **<Helyi ellenőrzés>:** (<az előfeltétele>)

```bash
<a pontos parancs>
```

4. ✅ **<Végső ellenőrzés>:**

```bash
<a pontos parancs>
```

<A várt kimenet, és amit az olvasó lát, ha teljesül.>

---

## 🆘 5. Eszkaláció: <ki veszi át, és mikor>

- ⏱️ **Mikor:** <A pont, amelyet a kérés megnevez: egy időkorlát, egy ellenőrzés, amely még mindig elbukik>
- 👤 **Kihez:** <A személy vagy szerepkör, akit a kérés megnevez, és hogy hogyan érhető el, ha a kérés ezt megmondja>

---

## <témaglyph> 6. <Egy korlát, amelybe csak néhány olvasó ütközik>

<Egy-két mondat arról, ki ütközik bele, és miért.>

<Table id="s6-constraint" columns={["<Tétel>", "<Jellemző>", "<Jellemző>"]} rows={[
  ["`<érték>`", "<…>", "<…>"],
]} />

<Callout id="s6-limit" tone="warning">

⚠️ **<Korlát>:** <Mit akadályoz, és ki oldhatja fel.>

</Callout>

---

## ⚠️ 7. Ismert hiányok

<Table id="s7-gaps" columns={["#", "Hiány", "Teendő"]} rows={[
  ["H1", "❌ <Mi nem működik, és hol van beállítva>", "<Ki mit csinál>, <ISSUE-KULCS>"],
  ["H2", "🧷 <Egy hiány, amely egy másik issue-hoz tartozik>", "<ISSUE-KULCS>; <a kerülőút addig>"],
]} />
````
