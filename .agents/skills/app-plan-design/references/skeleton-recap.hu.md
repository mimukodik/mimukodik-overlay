A szabályok az angol megfelelőjében vannak: `skeleton-recap.md`.

````mdx
---
title: "<témaglyph> <mit csinál a változás>"
brief: "<Egy mondat a változásról, amelyet az összefoglaló lefed.>"
---

<Callout id="opening" tone="info">

🔗 **<Pull request, commit vagy branch>:** [<a címe>](<a linkje>)

</Callout>

## ⚡ 0. Röviden

<Callout id="in-short" tone="success">

- <témaglyph> **<Mi változott, önmagában megálló állításként.>** <Egy-két mondat; az ok csak ott, ahol a pull request vagy egy commitüzenet megadja> (<a szakasz száma>).

</Callout>

---

## 👀 1. <Mi változik abban, amit a felhasználó lát>

### 1.1 🟧 Előtte

<WireframeBlock id="s1-before">
  <Screen surface="<felület>" html={"<A képernyő a változás előtt, szemantikus HTML-töredékként, a termék saját szavaival>"} css={"<A képernyő saját stílusai>"} />
</WireframeBlock>

### 1.2 🟩 Utána

<WireframeBlock id="s1-after">
  <Screen surface="<felület>" html={"<Ugyanaz a képernyő a változás után, ugyanebben a formában>"} css={"<A képernyő saját stílusai>"} />
</WireframeBlock>

---

## 🧩 2. <Hogyan változott a szerkezet>

<Diagram id="s2-structure">

```html
<div class="diagram-panel" data-rough><div class="diagram-card">🟧 Előtte<div class="diagram-node"><glyph> <rész><br><span class="diagram-muted"><útvonal></span></div></div><div class="diagram-card">🟩 Utána<div class="diagram-node"><glyph> <rész><br><span class="diagram-muted"><útvonal></span></div></div></div>
```

```css
.diagram-panel { display: flex; gap: 12px; }
```

</Diagram>

---

## 📐 3. <Mit mondanak most a séma és a szerződések>

### 3.1 <Az entitások, amelyeket a változás érint>

<DataModel id="s3-model" entities={[
  { "id": "<entitás>", "name": "<entitás>", "change": "modified", "fields": [
    { "name": "<mező>", "type": "<típus utána>", "change": "modified", "was": "<típus előtte>" },
    { "name": "<mező>", "type": "<típus>", "change": "added" }
  ] }
]} />

### 3.2 🟧 Előtte: `<METÓDUS> <útvonal>`

<Endpoint id="s3-before" method="<METÓDUS>" path="<útvonal>" params={[
  { "name": "<paraméter>", "in": "<hely>", "type": "<típus előtte>" }
]} responses={[
  { "status": "<státusz>", "description": "<mit adott vissza>" }
]} />

### 3.3 🟩 Utána: `<METÓDUS> <útvonal>`

<Endpoint id="s3-after" method="<METÓDUS>" path="<útvonal>" change="modified" params={[
  { "name": "<paraméter>", "in": "<hely>", "type": "<típus utána>", "change": "modified", "was": "<típus előtte>" }
]} responses={[
  { "status": "<státusz>", "description": "<mit ad vissza>", "example": "<egy JSON-érték, ahogy a diffben áll>" }
]} />

- ⚠️ **<Mi romlik el a meglévő hívóknál>:** <a mező vagy a végpont, és hogy ki hívja, ahogy a diff mutatja>

---

## 🗂️ 4. Érintett fájlok

<FileTree id="s4-files" entries={[
  { "path": "<útvonal, ahogy a diffben áll>", "change": "modified", "note": "🔧 <Mi változott benne>" },
  { "path": "<útvonal, ahogy a diffben áll>", "change": "added", "note": "<glyph> <Mit tartalmaz>" }
]} />

---

## 🔍 5. Fő változások

### 5.1 <Mit csinál a változás ebben a fájlban>

<Diff id="s5-<fájl>" filename="<útvonal>" language="<nyelv>" mode="split" before={"<a sorok a változás előtt, pontosan ahogy a diffben állnak>"} after={"<a sorok a változás után, pontosan ahogy a diffben állnak>"} annotations={[
  { "side": "after", "lines": "<n-m>", "note": "🔧 **<Mit csinálnak ezek a sorok.>** <Mit ellenőriz bennük, aki a kódot átnézi.>" }
]} />

### 5.2 <Mit csinál az új fájl>

<AnnotatedCode id="s5-<fájl>" filename="<útvonal>" language="<nyelv>" code={"<az új fájl sorai, pontosan ahogy a diffben állnak>"} annotations={[
  { "lines": "<n-m>", "note": "🔧 **<Mit csinálnak ezek a sorok.>**" }
]} />
````
