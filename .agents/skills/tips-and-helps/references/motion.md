# Exact Halloween motion

Use this together with [design.md](design.md). Preserve every Halloween
loop, decoration reveal, promo pop/light wave, bat flight and hover highlight.
All JS times below are milliseconds at real-time pace; `--bd-t:1100ms`.
Continuous loops keep the durations and offsets in `design.md`.

The existing notice, header, hero content, shortcuts, product cards,
“three steps” section and footer are visible immediately. No loading bar,
blank hold, scroll lock or staggered section/card entrance is part of this
work. No automatic scrolling, scripted pointer or playback controls.
The filtered catalogue renders directly into its static final state.

## Halloween effects on initial load

Assets: [page-motion.js](assets/page-motion.js),
[decorations.css](assets/decorations.css). Apply this on every storefront
route where the corresponding hosts exist. Time 0 is their initial DOM
mount on that page. The retained Halloween sequence starts there: the removed generic
loading phases add no offset. Mount `.bd-wait` on the page root before the
first visible paint. Start the normal decorative loops at mount, including
behind the hidden ornaments, so they keep their phases through reveal.
Skip pop/wave/swarm if no promo bar exists; the header/cart and any hero
still receive the reveal and loops. Do not create a promo bar to run motion.
Persistent header/cart hosts keep their visible state through route changes;
scope a newly mounted page's reveal to its new decoration hosts.

| Time from load | Required action |
| --- | --- |
| 0 | Keep page content visible; hide only `.bd` ornaments and pumpkin count body/stem via `.bd-wait`; schedule the promo-host pop |
| 640–1260 | Promo host opacity 0 → 1 and `translateY(18px) scale(.97)` → `none`; duration 620, delay 640, `cubic-bezier(.2,.8,.2,1)`, fill both |
| 1000 | Remove `.bd-wait`; hero/header/cart ornaments and pumpkin count paint begin their 1100ms `ease` transition |
| 1650 | Promo light wave: `0 0 0 0 #8b5cf699` → `0 0 0 16px #8b5cf600`, duration 900, `ease-out`; start the 18-bat swarm simultaneously |
| 2100 | Decoration reveal transition finishes |
| 2550 | Promo light wave finishes; the normal looping aura continues |
| 2600 | Cancel the completed promo-pop effect; the swarm retains its separate cleanup deadline |

Only the promo host has the retained pop; no other section or product card
gets an entrance effect. The exact 1000ms decoration delay and subsequent
650ms wait precede the wave/swarm. Preserve the overlap between the pop,
reveal, loops and flights. The host's transient opacity and transform leave
its layout box in place; keep all unrelated content visible and usable.

## Hidden ornaments and pumpkin-count pre-state

`.bd-wait .bd { opacity:0 }` hides the hero layer, header spider beside the
logo and cart ghost while their loop phases advance. Before the 1000ms
reveal, the count badge has navy `var(--sm-navy)` background and white text;
its pumpkin body/stem pseudo-elements are at opacity 0. The real number
remains readable.

Removing `.bd-wait` restores the supplied transparent ground, purple count,
orange-gradient body and purple stem. `.bd` opacity, count colour/background
and both pseudo-elements' opacity transition over 1100ms with `ease`.
The 1000ms wait belongs to the load routine, with no additional CSS delay.

## Eighteen bats bursting from the bar

The `batSwarm(n = 18)` body in [page-motion.js](assets/page-motion.js) keeps
the exact random sampling, six keyframes, path formula, size, duration,
stagger and cleanup. Supply the unmodified markup from [bat.svg](assets/bat.svg)
through the `bat()` callback. Do not substitute sprite or image assets.

At 1650 sample the promo bar's current viewport rectangle `r`. Create one
body-level `.sm-batlayer`, fixed inset at 0, width/height 100%, overflow hidden,
pointer-events none, z-index 2147481400 and `aria-hidden`. Each `.sm-batfx`
is fixed at left/top 0 with z-index 2147481500; it uses the shared near-black
bat, lavender outline and orange eyes. Its wings use `sm-flap` at .2s,
`ease-in-out`, infinite alternate, view-box origin 20px 8px. Each wrapper
uses `will-change:transform,opacity`.

For every bat keep these expressions exactly, with `u = Math.random()` at
each original call site, `W = innerWidth` and size `sz`:

| Quantity | Exact expression |
| --- | --- |
| Width / height | `sz = 32 + u * 30`; height `sz / 2` |
| Start x | `r.left + r.width * (0.12 + u * 0.76) - sz / 2` |
| Start y | `r.top + r.height * (0.2 + u * 0.5)` |
| End x | `sx + (u - 0.5) * W * 0.95` |
| End y | `-90 - u * 80` |
| Phase / amplitude | `ph = u * 6.28`; `amp = 28 + u * 46` |
| Flip | `u < 0.5 ? -1 : 1` |
| Keyframe offsets | `[0, 0.14, 0.3, 0.5, 0.72, 1]` |
| Duration | `2300 + u * 1500` |
| Delay for bat i | `i * 75 + u * 200` |

At each offset `t`, x is `sx + (ex-sx)*t + sin(t*9+ph)*amp`;
y is `sy + (ey-sy)*t^.85 + cos(t*11+ph)*amp*.45`. Round both coordinates
with `.toFixed(1)`. Horizontal scale is
`(sin(t*9+ph)>0 ? 1 : -1)*flip*(1+t*.5)`; vertical scale is `1+t*.5`.
Opacity is 0 at offset 0, 1 through .72, and 0 at 1 (the exact predicate
is `t === 0 ? 0 : t > 0.88 ? 0.0 : 1`). Animate with `ease-in`, fill both.
This makes the paths curl and flip as bats grow towards 1.5×, leave above
the screen and fade out. Do not normalize randomness into a single fixed
flight: the distribution and formula are the prescribed behavior.

Track `end = max(duration + delay)` across all 18. Remove the entire layer
with `setTimeout(..., end + 600)`, independently of the promo pop's cleanup. The
last possible cleanup is 5875ms after burst, 7525ms after load. Keep the
same numbers on phones; their viewport and bar rectangles drive the paths.

## Genuine hover, keyboard focus and highlight

Use [interactions.css](assets/interactions.css). Only selectors are adapted
from the synthetic states to actual `:hover` / `:focus-visible`; declaration
values stay exact. The article also uses `:focus-within` so its real links
can trigger the same highlight without adding an article tab stop.

| Target | Hover/focus state |
| --- | --- |
| Promo bar | `--pm-bar-hover` background, underline; white text remains |
| Card button | Navy background, white text; existing background/colour transition .12s ease |
| Cart | Lime-hover background |
| “All phones” | Sky background |
| Primary CTA | Lime-hover background; existing CTA background/colour transition .12s ease |
| Card highlight | `translateY(-6px) scale(1.015)`, z-index 3; `0 18px 36px -14px rgba(0,20,40,.4)` plus `0 0 0 4px var(--pm-glow)`; transform .3s `cubic-bezier(.2,.8,.2,1)`, shadow .3s ease |
| Outline CTA | Lime background, navy text |
| Shortcut link | Lime text |
| Product-name link | Underline |
| Header navigation | 3px current-colour bottom underline, radius 8px 8px 0 0; keep existing active underline |

Keep these states tied to real pointer and keyboard actions. Do not
simulate a pointer, automatically highlight cards, scroll the page or move
focus to stage a visual state. Preserve existing control semantics.

## Static filtered catalogue

On a promo click use the verified actual offer/filter mapping from
`design.md` and render its final filtered state directly. Keep “Halloween
ajánlatok”, its removal control and clear action, the actual result count,
sort/page-size controls, sidebar state, phone “Szűrők (1)” label and every
sale card with its complete decorations. Clearing filters restores the
ordinary full list directly. Header/cart ornaments persist through
all storefront navigation; each existing hero keeps its scenery and loops.

Add no screen fade, intermediate full-list hold, chip/count pop, exiting
or entering phone cards, FLIP repositioning or phone swaps while scrolling.
Do not attach `is-new` to chips/counts or animate this filter transition.
Run a promo's pop, light wave and swarm once per newly mounted promo instance,
including direct loads of subpages where it exists. Pointer actions, filter
updates and rerenders of the same instance do not replay them. Navigation
that creates a new promo host uses that host's load sequence; persistent hosts
keep their current state.

## Integration and reduced motion

The JS asset supplies reusable Halloween motion bodies, not a replacement
application. Map its adapters to the shop's real components and lifecycle
under `mibolt-shop-frontend` / `mibolt-frontend-code-standards`:

- `createPageMotion`: `root` is the page host; `ctl.root` is its themed root,
  `ctl.screen` is the existing section container and `ctl.q('bar')` returns
  the actual bar. `bat()` returns the supplied inline SVG. Map the
  `.sm-bar-host` lookup to the real promo host if component nesting differs.
- Invoke `loadHalloween()` once after the relevant storefront hosts mount on
  any page, before their first visible paint; scope each adapter to its actual
  promo and newly mounted decoration hosts. Never reset a persistent shell's
  reveal merely for a route change. Root wrappers/selectors may be
  mapped; Halloween keyframes, ordering, numbers, colours and easing may not.
  Keep the 1000/650ms waits, 620ms pop, 900ms wave and exact swarm body.
- Fixed pace replaces controller timing access; the `bat` callback supplies
  SVG markup. Ordinary component state owns real products, filters and
  routes. No page-wide motion controller or synthetic browser/URL frame
  is needed. Preserve the notice as specified in `design.md`.

Load [notice.css](assets/notice.css) only for the notice fallback, then
`decorations.css`, `interactions.css` and
[motion-preferences.css](assets/motion-preferences.css) last. Supply
`motionAllowed()` as the conjunction of the user's motion choice and
`!matchMedia('(prefers-reduced-motion: reduce)').matches`.
With motion disabled call `showImmediately()`, clear `.bd-wait`, omit
`sm--motion` and keep `.bolt-motion-off` on the page host. All content and
static ornaments are visible immediately: no promo pop/wave, swarm,
decoration reveal, loop or moving card highlight. Keep static hover/focus
colour/shadow states and actual counts. Filtering is static in every mode.
Missing WAAPI support must also leave all content and artwork visible.

Map root selectors in every CSS asset to the actual storefront shell and
nested page hosts, including the final `#shop.bolt-motion-off` hover/focus
guards. A motion-off flag on either the shell or a nested route host must
override that host's corresponding card lift; disabling transitions alone
does not suppress the hover transform. Keep declaration values unchanged
and the overrides last; never widen these selectors into admin.

If motion preference changes or the page is disposed while effects run,
the integrating component must cancel its WAAPI effects and scheduled waits,
remove its swarm layer and wait class, and reveal the final state. Prevent
stale asynchronous continuations from creating another wave/swarm. Use the
application's teardown mechanism without changing normal-mode timing.

## Verification milestones

Capture each storefront page's applicable load effects at 0, 640, 1000,
1260, 1650, 2100 and 2550ms, then
after the actual swarm removal deadline. Check immediately visible notice,
header/content/cards/footer, with only the retained promo pop and ornaments
in their scheduled states. Check 18 wrappers, six offsets per flight, .2s
wing loops and whole-layer cleanup. Compare all real hover/focus states.

Exercise home → static filtered list → product → cart → all checkout steps,
plus clear-filter, home-return and every other customer-facing route. Verify the
chip/count/sale cards directly reach their final state, with no filter-driven
card or screen animation and no replay on persistent hosts. Check new hosts
use their own retained load sequence and absent hosts introduce no effects.
Repeat every storefront page on desktop and
phone with explicit user motion-off and system reduced motion: no JS motion,
swarm or decorative loops, and immediately readable content and artwork.

Compare layout rectangles after transient promo/hover transforms finish;
the steady-state layout target remains 0px difference. Keep prices, text,
controls and accessible names unobscured throughout every phase.
