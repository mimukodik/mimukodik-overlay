A szabályok az angol megfelelőjében vannak: `skeleton-plan.md`.

````mdx
---
title: "<témaglyph> <tárgy>"
brief: "<Egy mondat arról, mire való a terv.>"
---

<Callout id="opening" tone="info">

📌 **Státusz:** <állapotcímke> <Egy mondat: hol tart a terv.>

🔗 **Tényalap:** [📒 <tárgy>](<a jegyzék linkje>)

</Callout>

## ⚡ 0. Röviden

<Callout id="in-short" tone="success">

- <témaglyph> **<Önmagában megálló állítás.>** <Egy-két mondat> (<a sor azonosítója, amelyre épül, ha van>).

</Callout>

---

## 🗺️ 1. Hatókör és szándékos kihagyások

<Table id="s1-scope" columns={["A kérésben", "Hol van a tervben"]} rows={[
  ["<A kérés egy tétele>", "<A szakasz vagy azonosító, amely lefedi>"],
]} />

<Callout id="s1-left-out" tone="info">

✋ **Szándékosan kihagyva:**

- <témaglyph> **<Tétel>:** <miért, és hová kerül helyette>

</Callout>

---

## 🧭 2. Döntésnapló

<Table id="s2-decisions" columns={["#", "Döntés", "Ki döntött"]} rows={[
  ["D1", "<Döntés, amelyet a terv nyitva tartott, amíg a felhasználó meg nem hozta, az ő szavaival, ahol azok számítanak>", "🟢 FELHASZNÁLÓ"],
  ["G1", "<Amit a kérés rögzít, az általa kimondott választást is beleértve: egy korlát, egy határidő, egy felelős, egy megközelítés>", "🟢 ADOTT"],
  ["P1", "<A döntésekből és az adottságokból levont javaslat>", "🔵 JAVASLAT <az azonosítók, amelyekből következik>"],
]} />

---

## 🔬 3. <A tények, amelyek a tervet alakítják>

<Egy mondat, amely azonosítóval megnevezi azt a néhány tényt, amely a legtöbb döntést meghatározza.>

### 3.1 <Mind az N tény, forrással és következménnyel>

<Table id="s3-facts" columns={["#", "Tény", "Forrás", "Mi következik belőle"]} rows={[
  ["F1", "<Tény>", "[<forrás>](<link>)", "➡️ <Következmény, a döntés azonosítójával>"],
]} />

---

## <témaglyph> 4. <A terv egy területe; területenként egy szakasz>

<A terület diagramja, mátrixa vagy katalógustáblázata, vagy két párhuzamos tétel, mindegyik a saját ### címsora alatt.>

<Callout id="s4-draft" tone="warning">

❗ **Vázlat:** <Minek kell megtörténnie, mielőtt ez a rész végleges lesz.>

</Callout>

### 4.1 User storyk: US1–US<n>

<Table id="s4-stories" columns={["#", "Mint…", "szeretném, hogy…", "mert…", "✅ Elfogadás"]} rows={[
  ["US1", "<glyph> <szerepkör>", "<mit szeretne>", "<miért>", "<Bárki által elvégezhető ellenőrzés>"],
]} />

---

## 🛣️ 5. <A munka sorrendje>

<Diagram id="s5-phases">

```html
<div class="diagram-panel" data-rough><div class="diagram-node">🧪 0. <mérések></div><div class="diagram-node"><glyph> 1. <fázis></div><div class="diagram-node"><glyph> 2. <fázis></div></div>
```

```css
.diagram-panel { display: flex; gap: 12px; }
```

</Diagram>

<Table id="s5-measurements" columns={["#", "Mit mérünk", "Miért", "Eredmény", "Állapot"]} rows={[
  ["S1", "<Mit mérünk, és hogyan, ahol a kérés megmondja>", "<A döntés vagy szakasz, amelyet eldönt>", "–", "🔴 MÉRENDŐ"],
]} />

---

## ⚠️ 6. Kockázatok és nyitott döntések

<Table id="s6-risks" columns={["#", "Téma", "Javaslat"]} rows={[
  ["K1", "<Kockázat, vagy nyitott döntés, amelyet egy mérés vagy a munka dönt el>", "<Javasolt kezelés, vagy a mérés, amely eldönti>"],
]} />

### ❓ Nyitott kérdések

<QuestionForm id="open-questions" questions={[
  { "id": "<a kérdés azonosítója>", "title": "<Nyitott döntés, amelyet az olvasó hoz meg, kérdésként>", "mode": "single", "options": [
    { "id": "<a lehetőség azonosítója>", "label": "<A lehetőség, amelyet a terv javasol>", "detail": "<Mit változtat, ha ezt választják>", "recommended": true },
    { "id": "<a másik lehetőség azonosítója>", "label": "<Egy másik lehetőség>", "detail": "<Mit változtat, ha ezt választják>" }
  ] }
]} />
````
