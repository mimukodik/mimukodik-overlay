# Christmas shop design

Contents:

- [Every storefront page; admin unchanged](#every-storefront-page-admin-unchanged)
- [Assets](#assets)
- [Typeface and colours](#typeface-and-colours)
- [Page shell](#page-shell)
- [Page-to-markup mapping](#page-to-markup-mapping)
- [Offers](#offers)
- [Notice bar and promotion strip](#notice-bar-and-promotion-strip)
- [Decorations and accessibility](#decorations-and-accessibility)
- [Widths](#widths)

The entrypoint's silence rule applies here too. Reproduce this one design:
its layout, header, footer, type scale, colours, decorations and motion. The
shop keeps its own data, prices, routing, cart, checkout logic and product
photos.

## Every storefront page; admin unchanged

Apply this single look throughout every existing customer-facing storefront
page: home, catalogue and its filtered state, product detail, cart, every
checkout step, the order confirmation, sign-in, the not-found page and any
other shop page, including empty and error states. This is complete
storefront coverage; do not stop at the home page or catalogue. The admin
interface keeps its exact existing appearance, layout and behaviour.

Scope the stylesheet, the SVG definitions and the motion control to
storefront-owned components and imports. If a component is shared with
admin, apply the look only at its storefront caller or within an explicit
storefront scope. Do not alter admin files, its theme or its rendered output
through a shared dependency.

## Assets

| File in `references/assets/` | Content and use |
| --- | --- |
| [korzo.css](assets/korzo.css) | The complete stylesheet of the look: tokens, shell, every page, phone and tablet rules, keyframes, reduced motion and the paused state. Keep every declaration value and the rule order, because later rules override earlier ones. |
| [scenery.js](assets/scenery.js) | Generators that return the inline SVG markup as strings: the shared definitions (`theatreDefinitions`), the market wings (`square`, `marketWing`), garlands (`canopy`, `pineRope`, `garland`), the hero street (`streetScene`, `starLantern`, `heroCorner`), the display windows (`roomArt`), the emblem (`mark`), the counter and step art (`counterArt`, `door`), the form ribbon (`paperTie`), the shop sign (`shopSign`), the home divider (`aisleCrest`) and the empty state (`emptyDisplay`). Nothing in it is random; keep its output unchanged. |
| [mibolt-400.woff2](assets/mibolt-400.woff2), [mibolt-700.woff2](assets/mibolt-700.woff2) | The `MiBolt` typeface, regular and bold. |
| [page-markup.js](assets/page-markup.js) | The element structure, class names and Hungarian copy of every page: header, footer, breadcrumb, product card, home, catalogue, filters, product page, cart, receipt, checkout steps and forms, confirmation and sign-in. It is a reference for markup and text, not code to ship: the shop's own data and logic fill it. |

`prop(name, x, y, scale, rotate)` places a shared definition with
`<use href="#korzo-<name>">`, so the hidden definitions from
`theatreDefinitions()` must be in the document once, before any decoration
that uses them. Each `roomArt` and `streetScene` call numbers its own
gradient id, so several of them on one page do not collide.

## Typeface and colours

The typeface is `MiBolt` at weights 400 and 700, from the two supplied font
files. Copy them into the storefront's own static font files and declare one
`@font-face` for each: `font-family: MiBolt`, `font-style: normal`,
`font-weight: 400` or `700`, `font-display: swap`, `format("woff2")`. Add no
other font files. The stylesheet sets two other families on purpose: the shop
sign in italic `Georgia, serif`, and the cart count and the arrows in Arial.

Colours, spacing, sizes and radii are the values in [korzo.css](assets/korzo.css). The second
`:root` block is the one in force: forest `#193e35`, wine `#792d3f`, paper
`#fcf2df`, ink `#233b32`, muted `#576456`, night `#1d4037`, green `#27604c`,
line `#d2bea0` and gold `#ffe0a2`. Use these values, not the shop's current
palette.

## Page shell

Every storefront page has the same shell, top to bottom:

1. The hidden SVG definitions and the fixed `.square` with the two market
   wings, as the first children of the body. The square sits behind
   everything (`z-index: -1`), and each wing fills the space beside the
   content column (`--wing`). On phones the wings are hidden.
2. The skip link ("Ugrás a tartalomhoz").
3. The header: logo with the emblem, the main navigation ("Telefonok",
   "Karácsonyi ajánlatok"), search, "Belépés", the cart with its count, and
   on phones the menu button with its drop-down navigation and search.
4. The main area. On every page except home it starts with the shop sign
   (`shopSign`): a garland band with the "Karácsonyi korzó" sign linking to
   home. Inside, `main > .wrap` is the paper column with its double gold edge.
5. The footer: logo, "Demóáruház · A rendelés és a fizetés szimulált." and the
   motion control ([motion.md](motion.md)).
6. The status toast (`.notify`) and the dialog, styled by the stylesheet. The
   shop's own dialogs keep their content and behaviour and take this look.

Sign-in and the order confirmation are the alcove stage:
`body[data-stage=alcove]` narrows the column to 800px. Sign-in also hides the
header. The product page sets `has-buy-rail` on the body for the phone buy
rail.

## Page-to-markup mapping

Each page uses the function of the same role in [page-markup.js](assets/page-markup.js), with the
scenery pieces named below.

| Page | Markup and scenery |
| --- | --- |
| Home | `home()`: the hero (`heroCorner`, `streetScene`, `starLantern`, `canopy`, the copy and the "Megnézem az ajánlatokat" button), the ruler, "Karácsonyi kirakatok" with the offer cards, `aisleCrest`, "Kiemelt telefonok" and the "Hogyan működik a demó?" guide |
| Catalogue and filtered list | `catalog()`: breadcrumb, title, the "Karácsonyi kirakat" window sign, the bar with filters, result count, chips, sort and page size, the filter form, the card gallery, the empty state and the pager |
| Product detail | `productPage()`: breadcrumb, the display window as the zoom button, price, offer label, highlights, colour and storage choices, stock, quantity and add to cart, the phone buy rail, description, specification groups and similar devices |
| Product card, everywhere | `productCard()` with `displayWindow()`: the framed window with `roomArt`, the shop's product photo and the glass, the plaque, name, price, colour swatches and "Részletek" |
| Cart | `cartPage()`: cart lines and the receipt with `counterArt(1)`; empty cart with `emptyDisplay` |
| Checkout steps | `checkout()`: the stepper with the four `door` pictures, the form sheet with `paperTie`, and the receipt with `counterArt(2)` |
| Order confirmation | `checkout(3)` on the alcove stage with `counterArt(4)` |
| Sign-in | `signin()` on the alcove stage, without the header, with `counterArt(3)` |
| Not found | The empty state with "Az oldal nem található" and a "Főoldal" button |

Use the visible text in [page-markup.js](assets/page-markup.js) verbatim, except the offer numbers
that [Offers](#offers) names.

## Offers

An offer variant shows the price as in `price()`: the sale amount in bold
and the former price struck through, plus the `.sale-note` label. The
markup's numbers are sample data. In these three strings the numbers come
from the shop's actual offer data, and the rest of the wording stays:

- the hero sentence "Húszezer forint kedvezmény a kivilágított kirakatok
  három ajánlatára." (the discount and the number of offers);
- the home subtitle "Három készülék, egyenként 20 000 Ft kedvezménnyel."
  (the number of offers and the discount);
- the card's offer label "−20 000 Ft" (that variant's discount).

Do not impose one discount on every product, and do not change prices,
backend rules, product data or filter contracts. The offer filter is labelled "Karácsonyi ajánlatok", in the
header, in the filter form and on its chip.

## Notice bar and promotion strip

Keep the shop's existing notice bar unchanged: its text, component, colours,
sizing, spacing, placement and responsive behaviour. Do not replace it or add
a second notice.

The shop's existing promotion strip gives way to the garland band: on home
the hero carries the `canopy`, on every other page the shop sign. The offers
are reached through the header's "Karácsonyi ajánlatok" link, the hero's
"Megnézem az ajánlatokat" button and the catalogue's "Karácsonyi kirakat"
window sign, each leading to the shop's offer-filtered catalogue.

## Decorations and accessibility

All decoration is the supplied inline SVG and CSS: no external image URLs,
redrawn paths, icon library or SVG title that would give a decoration an
accessible name. Decorative wrappers carry `aria-hidden="true"` and
`pointer-events: none`; keep `focusable="false"` where supplied. Real links,
buttons, fields, prices and counts keep their semantics and accessible names
as in [page-markup.js](assets/page-markup.js). Decorations never cover prices, text or controls, and
cause no horizontal page overflow.

## Widths

The phone, tablet and wide rules are the media queries in [korzo.css](assets/korzo.css)
(365px, 700px, 930px, 1100px and 1650px). Check every page at 320, 390, 1440
and 2000 pixels wide: the market wings fill the sides on wide screens, the
paper column stays centred, and on phones the content runs full width without
the wings.
