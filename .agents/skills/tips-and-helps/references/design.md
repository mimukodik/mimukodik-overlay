# Halloween shop design

Read this whole specification before planning or implementing. The entrypoint's
silence and concurrency rules apply here too. Reproduce this one design, with
the existing shop's layout, typography, content and interactions intact.

## Every storefront page; admin unchanged

Apply this single look throughout every existing customer-facing storefront
page: home, catalogue and its filtered state, product detail, cart, every
checkout step/summary and all other shop pages. Inventory actual routes and
layouts first, including any existing sign-in, confirmation, information,
payment/status and error/empty states. This is complete storefront coverage;
do not stop at the home page or catalogue. The admin interface keeps its
exact existing appearance, layout and behavior.

Use only the supplied pieces, wherever their corresponding elements exist:

| Surface / element | Treatment to carry through |
| --- | --- |
| Header and notice on every storefront page | Spider at the logo, ghost beside the cart, pumpkin cart-count badge on the existing header hosts; preserve or reproduce the notice as specified below |
| Each existing promo bar, on any page | Complete purple/orange bar, exact ornaments and phone rules, all loops, promo pop/light wave and load swarm |
| Each existing hero, on any page | Complete night-sky scenery, moon, stars, mist, bats, hill/pumpkins and their loops/reveal behind unchanged content |
| Every sale product card | Complete frame/glow, badge, media ornaments, ticket, existing swatch treatment and glowing sale price |
| Sale product detail | Same sale badge and price treatment; matching frame/media/swatch pieces on their existing card, gallery or panel hosts |
| Sale cart line and checkout-summary item | Same sale badge and glowing item price; matching card/media pieces wherever those hosts exist, with original quantity, variant and controls intact |
| Any other customer-facing page | Header/notice and every applicable hero, promo or sale-product piece above |

Treatments follow elements, not a particular route or component class name.
Map the exact SVGs, palette, frame/glow, badge, price/glints and keyframes to
their real equivalents. Apply full card artwork wherever a product card is
used. For detail panels and compact cart/checkout rows, map existing card,
media, badge, swatch and price elements separately; never turn a row into a
new card or add absent hero/promo/media sections to fit decorations. Keep
each page's fonts, line heights, dimensions, total insets and spacing. Use
the same absolute decoration/clearance rules on desktop and phone: every
price, currency, name, message, form and control remains unobscured. Preserve
real offer membership, discounts, quantities, totals and commerce behavior.

Scope theme tokens, styles, SVGs and animation hooks to storefront-owned
components/imports. If a component is shared with admin, apply the treatment
only at its storefront caller or within an explicit storefront scope. Do not
alter admin files, its theme or its rendered output through a shared dependency.

## Palette B: purple and orange

The main purple is `#8b5cf6`; the orange accent is `#ff7a1a`. Orange is an
accent, not the price-text colour. The promotion has no green decoration.
The existing lime header, brand marks and CTA accents remain unchanged.

| Purpose | CSS token | Value |
| --- | --- | --- |
| Promo bar background | `--pm-bar-bg` | `#2e1065` |
| Promo bar text | `--pm-bar-fg` | `#ffffff` |
| Promo bar border | `--pm-bar-border` | `#8b5cf6` |
| Promo bar hover/focus background | `--pm-bar-hover` | `#3b1a80` |
| Leading pumpkin | `--pm-bar-icon` | `#ff7a1a` |
| Pumpkin cut-out face | `--pm-bar-face` | `#2e1065` |
| Leading pumpkin stem | `--pm-bar-stem` | `#a78bfa` |
| Sale card frame | `--pm-frame` | `#8b5cf6` |
| Sale card outer glow | `--pm-glow` | `rgba(139,92,246,.28)` |
| Sale price and currency | `--pm-price` | `#7c3aed` |
| Sale badge background | `--pm-badge-bg` | `#ff7a1a` |
| Sale badge text and pumpkin silhouette | `--pm-badge-fg` | `#2e1065` |
| Arrow, pumpkins, ticket and underline | `--pm-accent` | `#ff7a1a` |

Retain the shop's brand tokens: navy `#002340` (hover `#01385e`), lime
`#b4ff00` (hover `#c5ff64`), sky `#c4dfe9`, white `#ffffff`, section
`#f2f4f5`, line `#e5e9ec`, card line `#f3f3f3`, muted `#80919f`, light
`#9194a0`, and card text `#232841`. Bind `--sm-font`, `--sm-font-bold` and
`--sm-font-light` to the shop's existing regular, bold and light font families;
do not introduce font files or font-face declarations.

### Contrast table

These are the B-column values, rounded to two decimals. Include all ten rows
in a plan; distinguish normal-text AA's 4.5:1 threshold from the 3:1 threshold
for graphical boundaries/icons. These pairs pass their stated thresholds.

| Check | Foreground / background | Threshold | Ratio |
| --- | --- | --- | --- |
| Card frame on grey section | `#8b5cf6` / `#f2f4f5` | 3:1 | 3.84:1 |
| Card frame on white list | `#8b5cf6` / `#ffffff` | 3:1 | 4.23:1 |
| Sale price and “Ft” on white card | `#7c3aed` / `#ffffff` | 4.5:1 | 5.70:1 |
| Sale price on grey, fallback | `#7c3aed` / `#f2f4f5` | 4.5:1 | 5.17:1 |
| Promo bar text | `#ffffff` / `#2e1065` | 4.5:1 | 15.24:1 |
| Promo bar border against its background | `#8b5cf6` / `#2e1065` | 3:1 | 3.60:1 |
| Pumpkin icon on bar | `#ff7a1a` / `#2e1065` | 3:1 | 5.84:1 |
| Sale badge text | `#2e1065` / `#ff7a1a` | 4.5:1 | 5.84:1 |
| Orange arrow/pumpkins/ornaments on bar | `#ff7a1a` / `#2e1065` | 3:1 | 5.84:1 |
| Ticket text | `#2e1065` / `#ff7a1a` | 4.5:1 | 5.84:1 |

Hover/focus text `#ffffff` on `#3b1a80` has a calculated contrast of 12.76:1
(normal-text AA threshold 4.5:1). Include this additional state in the plan.
Use 12.76:1 rather than 9.68:1, which does not follow these hex values; the
ten B-column values above remain exact.

Do not claim this table establishes whole-page AA: existing muted original
prices remain `#80919f`, whose white-background ratio is 3.25:1. Preserve their
existing styling. The cart number uses the same purple/orange nominal pair;
its pumpkin background also has a gradient. Check actual rendered readability.

## Assets and class mapping

All SVG geometry is supplied as exact inline markup. Paste it into templates;
do not load it through external image URLs, redraw paths, replace it with an
icon library or add an SVG title that would expose a decorative accessible name.
Empty trailing spaces in SVG class attributes are intentional extraction output.

| File under `assets/` | Original class / use |
| --- | --- |
| [bat.svg](assets/bat.svg) | `.sm-bat`, two `.sm-bat__wing` groups and orange eyes; 40×20 viewBox |
| [spider.svg](assets/spider.svg) | `.sm-spider`, thread/legs/body/mark; 26×64 viewBox |
| [moon.svg](assets/moon.svg) | `.sm-moon`, crescent and three crater circles; 40×40 viewBox |
| [ghost.svg](assets/ghost.svg) | `.sm-ghost`, scalloped body and three facial ellipses; 32×36 viewBox |
| [sparkle.svg](assets/sparkle.svg) | `.sm-spark`, four-point glint; 16×16 viewBox |
| [cobweb.svg](assets/cobweb.svg) | `.sm-web`; five rays at 0°, 22.5°, 45°, 67.5°, 90° and curved rings at radii 15, 28, 41, 54; 64×64 viewBox |
| [pumpkin.svg](assets/pumpkin.svg) | `.sm-pumpkin`, stem/body/cut-out face; leading bar icon, two bar pumpkins and sale badge; 32×32 viewBox |
| [pumpkin-face-0.svg](assets/pumpkin-face-0.svg) | `.bd-pk` SVG; triangular eyes and jagged grin |
| [pumpkin-face-1.svg](assets/pumpkin-face-1.svg) | `.bd-pk` SVG; round eyes and broad smile |
| [pumpkin-face-2.svg](assets/pumpkin-face-2.svg) | `.bd-pk` SVG; slanted eyes and one orange tooth |
| [hill.svg](assets/hill.svg) | `.bd-ground`; two exact paths, 1000×26 viewBox, `preserveAspectRatio="none"` |
| [stars.html](assets/stars.html) | `.bd-stars--a`, `.bd-stars--b`; exact flattened gradient layers |
| [mist.html](assets/mist.html) | `.bd-fog--1`, `--2`, `--3`; three CSS-gradient elements |
| [ticket.html](assets/ticket.html) | `.sm-deco--ticket`; CSS ticket shape with two text lines, not an SVG |
| [bar-decorations.html](assets/bar-decorations.html) | Exact bar ornament assembly, including desktop and phone visibility classes |
| [card-decorations.html](assets/card-decorations.html) | Exact sale-card image ornament assembly |
| [hero-decorations.html](assets/hero-decorations.html) | Exact complete `.bd.bd-layer` assembly; do not also insert its separate stars/mist/hill pieces |
| [decorations.css](assets/decorations.css) | Promotional styles, shared `.sm-*` ornaments, `.bd-*` scenery, `.bd-wait` pre-states, `.sm-batfx` and all their keyframes |
| [notice.html](assets/notice.html) | `.sm-notice`: exact notice markup/text when the shop has no existing notice |
| [notice.css](assets/notice.css) | `.sm-notice`, `__badge`, `__text`: notice fallback paint and desktop/phone geometry |
| [page-motion.js](assets/page-motion.js) | `loadHalloween`, `batSwarm`: real-time Halloween promo pop/light wave, delayed reveal and 18 curving flights |
| [interactions.css](assets/interactions.css) | Genuine hover/focus selectors replacing `.bolt-hover` and `.bolt-hl`; exact colours, card lift, shadow and transitions |
| [motion-preferences.css](assets/motion-preferences.css) | System/user reduced-motion overrides; load this last |

The CSS retains declaration blocks and keyframes. Nonessential comments are
omitted; `.bolt-hover` / `.bolt-hl` selectors become real hover/focus states.
Every Halloween decoration, colour and animation is required, including
`.bd-wait`, the promo pop/light wave, swarm, hover highlight and all loops.
Read [motion.md](motion.md) for their exact schedule and integration adapter.
Set `--bd-t` explicitly to `1100ms`; all timing is real-time with no runtime
speed parameter. Page content is immediately visible. Add no loading bar,
staggered section/card entrances, automatic scrolling, scripted pointer,
playback controls, screen fades or animated catalogue/phone swaps. The
filtered list itself stays static. Omit synthetic browser/URL bars, URL
switches, messages to another window and final blackout. Keep the notice below.

Resolve these paths from the installed skill's directory in the current
sandbox before briefing a child. Never assume a workstation path exists.

## Notice bar

Keep the shop's existing notice bar unchanged if it has one: retain its
text, component, colours, sizing, spacing, placement and responsive behavior.
Do not replace it or add a second notice. Otherwise reproduce
[notice.html](assets/notice.html) with [notice.css](assets/notice.css) exactly,
before the existing header on every storefront page. Use these literal visible strings:

- Badge: “DEMÓ”.
- Body: “Fiktív termékek és árak. A vásárlás szimulált; nem történik valódi fizetés.”

Keep both approved visible strings verbatim, including the badge wording.
Use them as notice text only, never as identifiers, comments or file names.
The notice is normal flow content, visible immediately, with
no entrance animation or Halloween decoration. Keep the body accessible;
only the supplied badge has `aria-hidden`.

Fallback geometry: flex row, centred items, 8px gap, min-height 28px,
padding 0 48px desktop / 0 16px phone. Navy `#002340`, white text,
existing font family at 12px/16px. Text flexes 1 1 0 with min-width 0;
desktop overflow is hidden. The lime `#b4ff00` badge has navy text,
padding 0 8px, radius 24px, 10px/16px type, weight 700 and tracking .06em.
Phone text wraps naturally and may increase height. If absent previously,
this required notice adds its own normal-flow height; the 0px layout target
applies to Halloween decorations against the same notice-enabled baseline.

## Shared shapes and stacking

Free-standing ornament wrappers use `position:absolute`, `pointer-events:none`,
`aria-hidden="true"` and no keyboard focus. SVGs already have `aria-hidden`;
keep `focusable="false"` where supplied. CSS pseudo-elements are decorative.
The promo link, card links, cart control, count and readable sale badge text
retain their actual semantics and accessible names. Do not hide their parents.

Default bat: near-black `#0d0420`, pale outline
`rgba(221,210,255,.9)` at 0.7px and orange `#ff7a1a` eyes. Default spider:
purple `#8b5cf6` thread at 1.2px, dark-purple `#2e1065` legs at 1.25px and
body, orange mark. Moon: `#ffe2b8`, crater tint `rgba(196,140,84,.38)` and
6px cream glow at alpha .5. Ghost: `#f5f3ff` body, `#2e1065` face and 5px
lavender glow at alpha .55. Sparkles: `#ff9d4d` unless the price's orange
data-SVG uses `#ff7a1a`.

Unless an area specifies a z-index, keep the supplied DOM paint order and
`z-index:auto`; do not raise ornaments above foreground copy. Hero scenery is
at 0 and hero content at 1. The header keeps its existing sticky stacking
layer (20 in the supplied classes). The bar uses `isolation:isolate` and its
star background at −1. The sale badge is at 2. Cart badge pseudo-elements are
at −1 within the count's isolated stacking context.

## Hero: navy Halloween night

Apply this scenery wherever a storefront hero exists, using that hero's
unchanged geometry. The home dimensions below describe the supplied home
hero; they do not replace another page's existing hero sizes or spacing.

Keep the navy hero, existing copy, lime accent/CTA, fonts and padding. The
supplied dimensions are 80px 48px desktop padding and 52px/1.15 title;
48px 16px phone padding and 34px/1.15 title. Content remains a column with
24px gaps and a wrapping CTA row with 12px gaps. These describe existing
geometry to preserve, not a reason to rewrite a matching component.

Make the hero a relative, overflow-hidden host. Insert
`hero-decorations.html` as its first child. Make the existing inner content
relative at z-index 1. The layer fills the hero (`inset:0`) at z-index 0;
every direct child is absolute. Preserve this exact order: sky, stars A,
stars B, fog 1–3, moon with two sparkles, bats 1–3, hill, pumpkins 1–15.
Pumpkin `nth-child` animation offsets depend on this order.

| Piece | Position and size | Colour / appearance |
| --- | --- | --- |
| `.bd-sky` | Full inset | Purple ellipse 46%×62% at 88%/105%, `rgba(109,40,217,.42)` → transparent 72%; ellipse 34%×58% at 14%/108%, `rgba(91,33,182,.30)` → transparent 72%; 250px moonlight circle at 79%/24%, `rgba(255,226,184,.17)` → transparent 72% |
| Stars A/B | Full inset, 26 + 22 stars | Exact gradients in `stars.html`; seeds 7/31, x 4–96%, y 3–73%, reject x<42% with y>8%; radii 1.3–2.8px, white alpha .55–1 |
| `.bd-moon` | Left 78%, top 26px, margin-left −20px, 132×132px | Crescent rotated −12°; 14px cream glow alpha .55 plus 40px warm glow alpha .28 |
| Moon glint A/B | Moon-relative left −30px/top 12px, 15×15px; left −10px/top 78px, 9×9px | Orange glints |
| `.bd-bat--1` | Left 66%, top 66px, 58×29px | Default bat, hero outline alpha .85 |
| `.bd-bat--2` | Left 72.5%, top 150px, 40×20px | Same |
| `.bd-bat--3` | Left 86%, top 38px, 48×24px | Same |
| `.bd-fog--1` | Left −10%, bottom 20px, width 62%, height 120px | Ellipse lavender `rgba(196,181,253,.21)` → transparent 70% |
| `.bd-fog--2` | Left 34%, bottom 44px, width 70%, height 130px | Ellipse pale lavender `rgba(221,210,255,.16)` → transparent 68% |
| `.bd-fog--3` | Left 52%, bottom 8px, width 60%, height 90px | Ellipse warm orange `rgba(255,140,60,.14)` → transparent 70% |
| `.bd-ground` | Left/right/bottom 0, width 100%, height 26px | Fill `#16062f`; second path no fill, stroke `rgba(139,92,246,.55)` 1.4px, non-scaling |

All mist strips have 50% border radius and 10px blur. Stars never sit behind
text. Preserve the specified empty star region on desktop; on phones or with
longer existing copy, additionally clip stars out of actual text/control
bounds rather than changing text or sprinkling stars through the copy.

### Fifteen jack-o'-lanterns on the hill

Each `.bd-pk` is a square, anchored from the hero's left/bottom. Use the full
corresponding face SVG verbatim. Body ellipses are `#ff7a1a`, outlined
`#b3400a` at .7px; stem is `#7c3aed`, outlined `#2e1065` at .5px. Faces
are candle-yellow `#ffd98a` with 1.2px `#ffb347` glow; the tooth is orange.
Each whole pumpkin has 7px orange glow at alpha .5 and bottom-centre transform
origin. Keep the deliberate gap between 8.4% and 43% under the desktop copy.

| Order | Left | Width = height | Face | Bottom |
| --- | --- | --- | --- | --- |
| 1 | 1.6% | 30px | 2 | 6px |
| 2 | 4.6% | 50px | 1 | 5px |
| 3 | 8.4% | 34px | 0 | 7px |
| 4 | 43% | 30px | 1 | 7px |
| 5 | 47% | 42px | 2 | 5px |
| 6 | 51.6% | 58px | 0 | 4px |
| 7 | 56.4% | 36px | 1 | 7px |
| 8 | 61.6% | 30px | 2 | 7px |
| 9 | 68% | 40px | 0 | 6px |
| 10 | 73.6% | 34px | 1 | 7px |
| 11 | 79% | 60px | 2 | 4px |
| 12 | 84.4% | 38px | 0 | 6px |
| 13 | 88.6% | 52px | 1 | 5px |
| 14 | 93.4% | 34px | 2 | 7px |
| 15 | 96.4% | 42px | 0 | 6px |

## Header, cart and cart-count pumpkin

Use these decorations on the existing header hosts across every storefront
page and layout, including product, cart and checkout. Shared header/cart
decorations persist during navigation; the admin header receives no treatment.

Keep the existing header, logo, navigation, search, cart layout and fonts.
The header remains lime. Do not recolour the whole shop purple. Keep header
overflow visible so the spider thread can extend into the hero's empty top
band. Where no hero exists, use existing clear space beside the logo or
below the header; adjust only the spider's absolute anchor if needed to
avoid page text and controls, retaining its artwork, size and motion.
The supplied common header is 72px desktop / 64px phone with a 68px phone
search row where present. Each existing layout keeps its own actual header,
cart and count-badge geometry if those dimensions differ.

| Piece | Host-relative geometry | Styling and stacking |
| --- | --- | --- |
| `.bd.bd-spider` | Header: left 21.5%, top 100%, margin-top −1px, 19×46px | z-index 1; top-centre origin; thread `#a78bfa` 1.3px, legs `#8b5cf6` 1.6px, body `#7c3aed` with `#2e1065` .6px outline, orange mark |
| `.bd.bd-ghost` | Cart: left 100%, top 50%, margin −19px 0 0 6px, 26×29px | Cart becomes relative; body has `#4c1d95` 1.1px outline, 4px purple glow alpha .7; no added width or hit target |
| `.bd-pk-badge` | Existing 16×16px count badge, unchanged text alignment and 10px/16px type | Relative/isolated; transparent background, bold `#2e1065` count, keep the count accessible |
| Count `::before` | Inset 0, z-index −1, radius 50% / 47% | Gradient circle at 38%/32%: `#ffb865` → `#ff7a1a` at 52% → `#d85a08`; outer 7px/1px orange glow alpha .6, inset 1px dark-orange edge alpha .35 |
| Count `::after` stem | Left 50%, top −4px, margin-left −1px, 4×5px | z-index −1; `#4c1d95`, radius 2px 2px 0 1px, rotate 16° |

The cart-count pumpkin uses the actual number as its visual centre; do not
add a face that covers that number. Preserve normal zero/nonzero count
visibility and the cart's existing accessible name.

## Promo bar: desktop and phone

Apply the complete bar treatment and its retained load effects to every
existing storefront promo-bar instance, whichever page owns it. Do not add
a bar to a page that has none. Its load lifecycle follows [motion.md](motion.md).

Use the existing promo-bar component with a white host. Supplied host padding
is 20px 16px 0 desktop / 20px 12px 0 phone. Bar max-width 1200px, min-height
64px, border 2px, radius 8px, gap 12px. Desktop: padding 12px 20px,
20px/1.5 bold-family text, centred. Phone: padding 12px, 16px/1.5 text,
left aligned. The 28×28px leading pumpkin retains the existing icon slot;
paint it within that slot without adding another flow item. Arrow is 24px/1.5
and orange. Link text: “Válassz ijesztően jó halloweeni ajánlataink közül!”.
Hover/focus uses `#3b1a80` and underlined white text. Initial load includes
only the Halloween promo-host pop, light wave, 18-bat burst and decoration
reveal from [motion.md](motion.md). Clicking the link renders the static
filtered catalogue directly. Keep focus and link behavior. Insert the exact
`bar-decorations.html` assembly first inside the promo link, before its leading
pumpkin, text and arrow, preserving the supplied DOM paint order. Do not add
extra copies of its individual SVGs. Leave overflow sufficient for the hanging spider.

| Ornament | Geometry | Appearance |
| --- | --- | --- |
| `.sm-deco--stars` | Inset 0, radius 6px, z-index −1 | Eight stars at 5%/32%, 9%/78%, 14%/20%, 22%/66%, 78%/24%, 83%/80%, 90%/42%, 96%/18%; radii 1–1.4px; purple-left/orange-right linear glow with clear central 26–74% |
| `.sm-deco--web-l` | Left/top 0, 62×62px, clipped at top-left radius 6px | White alpha .5 cobweb |
| `.sm-deco--bats` | Left 10%, top 0, width 126px, full height | Three absolute bats: A left 0/top 8px 36×18px; B left 50px/top 33px 26×13px; C left 92px/top 9px 32×16px |
| `.sm-deco--spider` | Left 27%, top 100%, margin-top −1px, 22×54px | Shared purple/dark-purple spider, top-centre origin |
| `.sm-deco--moon` | Right 3%, top 50%, margin-top −19px, 38×38px | Shared cream crescent |
| Moon glints `--m1/--m2` | Moon-relative left −20px/top 1px 11×11px; left −11px/top 27px 7×7px | Orange |
| `.sm-deco--ghost` | Right 9%, top 50%, margin-top −14px, 26×29px | Shared pale ghost |
| `.sm-deco--pk1` | Right 13.6%, bottom 2px, 34×34px | Orange pumpkin, dark-purple cut-outs, lavender stem, 4px orange glow alpha .5 |
| `.sm-deco--pk2` | Right 19.4%, bottom 2px, 24×24px | Same |
| `.sm-deco--perch` | Right 52px, top −14px, 26×13px | One small bat; phone only |

Desktop hides the perch. Phone hides every `--wide` element (web, three-bat
cluster, hanging spider, moon/glints, ghost, two ornamental pumpkins); it
keeps only the star layer at base opacity .55 and the perch, plus the normal
leading pumpkin, readable text and arrow. Do not cram desktop ornaments
around wrapped phone text.

## Sale card, sale badge and price

Carry these pieces to every sale-product appearance, including product
details, cart lines and checkout summaries, using the element mapping above.
Card-specific geometry below applies to existing cards; other hosts keep
their own geometry while reusing the exact matching artwork, palette and loops.

Preserve the card's 8px radius, 4:3 media, text, swatch sizes, spacing and CTA.
The 3px purple frame pairs with 15px padding instead of the normal 2px/16px:
the content's total inset stays 18px. Add a 4px outer glow using `--pm-glow`;
it does not occupy layout space. Clip at the card's rounded boundary. Media
becomes relative; insert `card-decorations.html` after the existing product
image. Keep the product image, not a newly drawn phone illustration.

| Piece | Geometry | Styling / stacking |
| --- | --- | --- |
| `.sm-deco--cweb` | Media top/right −15px, 64×64px | `#a78bfa`, opacity .8, horizontal mirror |
| `.sm-deco--cspider` | Media top −15px/right 22px, 20×49px | Shared spider; top-centre origin |
| `.sm-deco--cbat` | Media top 3px/left 42%, 28×14px | Shared bat |
| `.sm-deco--ticket` | Media right 3px/bottom 6px, min-width 82px, padding 4px 12px | Orange, dark-purple text; bold family 10px/11px, uppercase, tracking .07em, two lines “Trükk vagy” / “csemege”; rotate −6°, radius 3px; inset dashed 1px outline alpha .55 and 4.5px side-notch CSS masks |
| `.sm-badge` | Card top/left 12px, z-index 2 | Orange ground, dark-purple text; padding 4px 10px 4px 7px, gap 6px, radius 8px, bold family 12px/16px, tracking .02em, nowrap |
| Badge pumpkin | 16×16px inside badge | Dark-purple silhouette and stem; orange face cut-outs |
| Original-price label underline | At bottom of its unchanged text box | Orange 3px-high background line, full label width |
| Selected swatch stem | Left 50%, top −7px, margin-left −2px, 5×7px | Purple `#7c3aed`, radius 2px 2px 0 1px, rotate 14° |
| Selected swatch ring | Inset −4px around the unchanged 24px swatch | Orange 2px circular border; do not replace the actual product colour |
| Sale amount glow | Existing amount text | 9px orange text-shadow alpha .3; amount and “Ft” both `#7c3aed` |
| Price glint 1 | Relative to price row: top −6px/right −19px, 14×14px | Orange data-SVG glint, pointer-events none |
| Price glint 2 | Top 12px/right −30px, 8×8px | Same at opacity .8 |

Badge example: “Halloween −20%”, with the true discount from existing product
data. Do not impose 20% pricing on every product. Preserve “Egyszeri
készülékár”, the struck-through original amount, “Kedvezményes ár”, the sale
amount/currency and “Megnézem”. The visual treatment does not grant authority
to change prices, backend rules, product data or filter contracts.

Badge, ticket, web and spider remain in the media area; no decoration may
cover the name, features, original/sale amounts or CTA. Keep both price glints
visible in empty space outside price/currency glyphs; if actual content needs
clearance, adjust only their absolute anchor within that empty space. Do not
omit them or change the price. Phone cards retain this complete treatment.

## Filtered catalogue

The intended promo-link destination is the catalogue filtered to Halloween
offers. First inspect the actual catalogue's supported promotion state; this
specification does not establish that such a filter already exists. If it
exists, keep its URL codec and filter semantics. If it is absent, describe
that missing mapping as an implementation dependency in the plan, show the
intended filtered visual state, and resolve the real supported offer data and
filter contract before wiring the link. Do not invent a query parameter or
new pricing rule as part of a visual change. Use
“Halloween ajánlatok” as the visible active-filter chip label. The chip keeps
the shop's normal grey border, removal control and “Összes szűrő törlése”.

Show the actual filtered result count, sort/page-size controls and sale cards.
Desktop keeps its existing filter sidebar (280px in the supplied layout) and
three-column grid; phone keeps its existing filter button, active count and
one-column grid. Keep all other filters and non-sale card styling. The list
has no added hero or second promo bar. Decorate any hero/promo already present
without adding new sections. Header/cart ornaments persist through all
storefront navigation; the hero scene accompanies each existing hero. Use normal component
lifecycle rendering, without an imperative page-rebuilding controller.
Render the filtered state directly: chips, actual count/sidebar state and
decorated sale cards appear in their final positions. Clearing filters and
returning home also use ordinary static rendering. Add no screen fades,
intermediate full-list hold, animated chip/count, card exits/entrances or
FLIP repositioning. Do not swap phones while scrolling.

## Phone clearance rules

Use the shop's actual responsive breakpoint, not a device query parameter.
Verify at 390×844 and at its smallest supported phone width; desktop at
1720×1267. The promo bar's explicit phone substitutions above are fixed.
The supplied hero/header/cart geometry has no separate phone breakpoint.
For those areas retain the same artwork, palette, layer order, source sizes
and percentage anchors, with these collision rules rather than a second look:

- Clip the scenic hero layer to the hero; natural overlap between pumpkins
  and clipping at the outer edge are allowed. Do not scale the whole scene
  down to tiny icons, add height, narrow copy or change padding to fit it.
- Keep all text and controls in their foreground layer. Exclude their actual
  bounds from stars. Where moon, bats or pumpkin silhouettes would sit beneath
  readable copy or controls, clip those affected decorative portions out of
  the protected bounds. Keep the large moon, night sky, mist and pumpkin hill
  visibly present in remaining free areas. Recheck when text wraps.
- The header spider uses the existing empty band below the header; it must
  not cross search text, navigation or hero copy. Clip any collision without
  moving those controls.
- Keep the cart ghost visible at 26×29px beside the cart in existing empty
  padding. If the phone's right gutter cannot fit it, adjust only its absolute
  anchor into an existing clear pocket beside the cart; keep the pumpkin count.
  Do not drop the ghost, create horizontal overflow or move header controls.
- Sale-card corners/ticket stay inside media. Keep both price glints visible
  in clear space; adjust only their decorative anchors if actual text needs
  clearance. Keep the price size and full amount/currency unchanged.

This is a clearance adaptation of the single composition. Do not present it
as another design option or claim phone geometry was separately measured.

## Continuous loops and reduced motion

The Halloween promo pop/light wave, reveal, swarm and hover interactions are
specified in [motion.md](motion.md).
Use the exact loop keyframes in `decorations.css`; all durations below are seconds and
all listed animations use `ease-in-out` and infinite repetition. Enable the
`sm--motion` state only when neither the user nor system requests reduced
motion. Static decorations remain visible when motion is disabled. Retain
the media-query overrides as a second guard, including the leading icon.

| Area / element | Keyframe, duration and offsets | Effect |
| --- | --- | --- |
| Shared bat wings | `sm-flap` .46, alternate; bar B/card bat .38, delay −.2; bar C .52, delay −.3 | Scale Y 1 ↔ .4, SVG view-box origin 20px 8px |
| Bar bats A/B/C | `sm-drift` 4.2 / 3.6 delay −1.2 reverse / 4.8 delay −2.4 | Translate (0,0) ↔ (6px,−4px) |
| Card bat / phone perch | `sm-drift` 3.8 / 3.4 | Same drift |
| Bar / card spider | `sm-swing` 3.4 / 2.8 delay −.9 | Rotate −6° ↔ 6°, scale Y 1 ↔ 1.07 |
| Bar ghost | `sm-float` 3.6 | Translate Y 0 ↔ −5px |
| Bar stars | `sm-twinkle` 3 | Opacity .55 ↔ 1 |
| Bar moon glints | `sm-sparkle` 2.2; second delay −1.1 | Scale .55 ↔ 1.1, rotate 0° ↔ 25°, opacity .5 ↔ 1 |
| Bar pumpkins 1/2 | `sm-glow` 2.9 / 3.3 delay −1.4 | Orange glow: 3px alpha .45 → 9px .95 at 38% → 5px .6 at 70% |
| Leading pumpkin icon | `sm-flicker` 3.2 | Glow 2/6/3/8/4px at 0/22/41/63/80%, using orange icon colour |
| Bar aura | `sm-aura` 4.6 | Zero glow ↔ orange 20px/2px alpha .26 plus purple 34px/6px alpha .24 |
| Sale price amount | `sm-candle` 3.1 | Orange text-shadow 9px/.3 → 13px/.55 at 27% → 8px/.22 at 52% → 12px/.46 at 78% |
| Price glints | `sm-sparkle` 2.4; second delay −1.2 | Same scale/rotation/opacity pattern |
| Hero stars A/B | `bd-twinkle` 3.4 / 4.6 delay −1.7 | Opacity .45 ↔ 1 |
| Hero crescent | `bd-moonglow` 7 | Cream glow 12px/.45 ↔ 18px/.7; warm glow 34px/.22 ↔ 48px/.34 |
| Hero moon glints | `sm-sparkle` 2.4; second delay −1.2 | Shared glint pattern |
| Hero bats 1/2/3 | `bd-fly` 6.5 / 5.4 delay −2 reverse / 7.6 delay −3.5 | (0,0) → (−26px,10px) at 33% → (14px,−8px) at 66% → (0,0); shared wing flap also applies |
| Mist 1/2/3 | `bd-fog` 34 alternate / 42 delay −12 alternate-reverse / 29 delay −6 alternate | Translate X −7% ↔ 9% |
| Hero pumpkin faces | `bd-candle` 2.8; wrapper `nth-child(3n)` 3.4 delay −1.1; `nth-child(3n+1)` 2.3 delay −1.9 | Face opacity 1 → .78 at 22% → .96 at 47% → .82 at 71% → 1 |
| Header spider | `bd-swing` 3.6 | Rotate −5° ↔ 5°, scale Y 1 ↔ 1.08 |
| Cart ghost | `bd-bob` 3.6 | Translate (0,0) ↔ (2px,−5px) |
| Cart pumpkin | `bd-badge` 2.6 | Glow 5px/1px alpha .45 → 10px/2px warm orange alpha .85 at 40% |

Hill, webs, ticket, swatch ornaments and sale badge do not animate. In reduced
motion remove the motion-enabling class, disable all ornament animations and
transitions, and retain the resting paint positions, glow and colours. Do the
same for an explicit user request even if the media query says no preference.
Include all Halloween load effects at the exact timings in
[motion.md](motion.md). Reduced motion reveals all decorations immediately,
skips the promo pop/wave and swarm, and stops loops and moving hover highlights.
Filtering remains static in every mode. Add no general section/card entrance,
scripted pointer, automatic scrolling or timed offer switching. Colours,
artwork and readable final states remain visible.

## Mapping, plan coverage and proof

Follow `mibolt-shop-frontend` for component ownership and
`mibolt-frontend-code-standards` for templates/styles. Start the card mapping
at `frontend/projects/storefront/src/app/features/catalog/product-card.ts`,
prices at `frontend/projects/storefront/src/app/shared/ui/price-block/price-block.ts`,
and catalogue state at `frontend/projects/storefront/src/app/features/catalog/catalog-query.ts`.
Follow `app.routes.ts`, feature routes, all storefront layouts and their
components to enumerate the actual pages and header/hero/promo/product/cart/
checkout-summary hosts instead of inventing file paths. Reuse the supplied
pieces at those hosts; keep imports and styles scoped away from admin.
Retain the shop's design authority
for existing typography, sizes, radii and spacing; these promotional colours
and shapes supply the Halloween treatment.

For a plan, show desktop and phone visuals for every inventoried storefront
page: home, catalogue and filtered list, product detail, cart, every checkout
step/summary and all other existing customer-facing pages. Each view shows
its header/notice and every applicable hero, promo and sale-product treatment.
Include sale and non-sale states so the promotion's boundary is clear.
State that admin is unchanged. Include the palette/contrast table, layer positions,
static/moving behavior, the exact Halloween promo/swarm/reveal timeline from
[motion.md](motion.md), hover/focus states, phone clearance and recommendation.
Explain that the purple frame
and orange badge identify offers, the accessible purple price stays readable,
and the night scene creates a bold Halloween look without rearranging the shop.

For implementation proof, use `mibolt-verification` to choose the actual
checks. Visit every inventoried storefront page and checkout step on desktop
and phone, both through direct loads and normal navigation. Check each page's
applicable pieces, including sale-product detail, cart-line and checkout-summary
prices/badges. Compare rectangles of header, logo/nav/search/cart/count, hero copy
and CTAs, shortcuts, bar, card/media/name/price/CTA, catalogue controls, footer
and page scroll height with decorations on/off; target 0px difference.
Inspect screenshots, not just a successful build. Exercise home → filtered
list → product → cart → each checkout step and summary, plus clear-filter and
home-return paths, real cart counts and wrapped/long prices. Inspect every
remaining storefront route and its applicable states. Verify
decorations intercept no clicks, cause no horizontal overflow, add no focus
stops or accessible names, and never obscure copy. Check the notice rule,
Halloween promo/reveal milestones, complete 18-bat flight/cleanup and static
filter states using the proof schedule in [motion.md](motion.md).
Under reduced motion the
decorative animation set is empty. Confirm admin remains unchanged using the
diff/import/style scopes and before/after rendered evidence for its existing
pages; no storefront decoration or token may reach it. Record coverage and
evidence per storefront page/viewport and the admin comparison. Record only
checks actually run; source
geometry and contrast ratios alone do not prove the implemented page.
