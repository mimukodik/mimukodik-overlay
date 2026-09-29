A szabályok az angol megfelelőjében vannak: `skeleton-register.md`.

````mdx
---
title: "📒 <tárgy>"
brief: "<A kérdés, amelyre a tények válaszolnak, és ami rájuk épül.>"
---

## 🏷️ Jelmagyarázat

<Table id="legend" columns={["Jel", "Jelentés"]} rows={[
  ["🟢 IGAZOLT", "<Mi áll mögötte: egy elsődleges forrás és független megerősítések>"],
  ["🟡 RÉSZBEN", "<Kevesebb megerősítés vagy egy sem, egymásnak ellentmondó források, vagy nem dokumentált kulcs>"],
  ["🔴 MÉRENDŐ", "<Nem igazolt; mérni kell>"],
]} />

---

## 🟧 A. <Tárgy>

<Table id="a-facts" columns={["#", "Tény", "Elsődleges forrás", "Megerősítés", "Állapot"]} rows={[
  ["<L>1", "<Tény, a kulcsszava félkövéren>", "[<forrás>](<link>), vagy 🧪 <saját mérés: mi futott, melyik verzión>", "[<forrás>](<link>) („<idézett sor>”)", "🟢 IGAZOLT"],
  ["<L>2", "<Tény, amelynek csak az elsődleges forrása van meg>", "[<forrás>](<link>)", "–", "🟡 RÉSZBEN"],
  ["<L>3", "➡️ **<Következmény>:** <ami a fenti sorokból következik>", "<L>1 + <L>…", "🧪 <a mögötte álló ellenőrzés>", "<állapotcímke>"],
]} />

---

## 🟩 B. <Második tárgy, ugyanilyen táblázattal>

---

## ⚖️ C. Összevetés

<Table id="c-comparison" columns={["<Beállítás>", "🟧 <A. tárgy>", "🟩 <B. tárgy>"]} rows={[
  ["**<Összevetett szempont>**", "✅ <hogyan>", "⚠️ <a korlát, az azonosítójával>"],
]} />

---

## <témaglyph> D. <Mire valók a tények>

<Callout id="d-request" tone="success">

🎯 **<A kérés>:** <Amit a kérés arról mond, mire valók a tények, és amit arról, mit nem tesz a jegyzék.>

</Callout>

### D1. <A tényekből levont elvek>

<Table id="d1-principles" columns={["#", "<Elv>", "Források", "<Miért számít a munkában>"]} rows={[
  ["P1", "<glyph> **<Az elv egy sorban.>** <A mércéje>", "[<forrás>](<link>) · [<forrás>](<link>)", "<Mit változtat>"],
]} />

### D2. <Olvasmánylista>

<Table id="d2-reading" columns={["Forrás", "Dátum", "<Mit ad>"]} rows={[
  ["[<cím>](<link>)", "<dátum>", "<Egy sor>"],
]} />

<Callout id="d2-caveat" tone="warning">

⚠️ **<Fenntartás a forrásokkal kapcsolatban>:** <például dátumot nem adó források>

</Callout>
````
