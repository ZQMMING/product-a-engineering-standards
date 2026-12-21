# Changelog

## 0.10.0 — Front-end integration & UX pass

- Zi Wei: the twelve palaces are now placed by their returned earthly branch on the fixed 4×4 grid (centre stays 2×2), instead of a hard-coded cell order; the engine name 仆役 is mapped to the 交友 cell so no cell falls back to placeholder stars.
- Zi Wei detail: guarded missing minor stars, English parentheses for brightness, aria-labels on palace cells.
- BaZi: Da Yun chips render the full series with start/end year and start age from the engine; the chip covering the selected year is highlighted, clicks work after every re-render (delegated handler, aria-pressed), and pillar detail titles are localised.
- Heluo: line order fixed to the I Ching convention (line 1 at bottom, line 6 at top); added Yuan Tang and Heaven/Earth numbers fact rows from the API; localised upper/lower phrasing in ZH.
- Reliability: invalid form submissions no longer trigger a calculation request; “Prefer not to specify” sex is caught inline before calling the engine; stale responses cannot overwrite newer ones; partial availability is surfaced instead of a false “calculated” badge; language switches keep live charts and details intact; year switches re-fetch the annual hexagram, report errors instead of swallowing them, and re-sync the cycle highlight.
- A11y & UX: skip link, polite live status chip, busy state on the chart area, 44px-friendly controls, consistent focus outlines, better contrast/legibility scale across all pages (body 16px, no 7–8px functional copy on desktop), mobile overrides preserved.
- Branding text in the demo bar/footer no longer says “Product A”; `?lang=<locale>` and `?sample=1` QA entry points documented.

## 0.9.0 — Calculation failure states

- Failed calculations now surface a persistent inline alert at the top of the chart column with a Retry button that re-submits the same birth data; a transient toast alone was too easy to miss and left stale values unexplained.
- Gateway outages are reported separately from validation errors: a network-level failure reads “engine gateway unreachable”, a rejected request echoes the backend message plus the reminder that the page still shows the previous result.
- Submitting disables the submit button and marks the form `aria-busy` while the engine runs, restoring the original label afterwards.
- Retry, busy-restore and the sample-chart path all go through one `runCalculation` wrapper, so the sample button, the form and `?sample=1` share identical loading and failure behaviour.

## 0.8.0 — Workspace UI polish

- Replaced the decorative aside quote with a live provenance strip: local civil time, true solar time, time zone, resolved place label and resolver/policy versions, plus engine warnings when present.
- Added a true-solar-time row to “At a glance”; fixed the row indexing so Day Master and year element stay correct after the new row.
- BaZi pillar cards now show the engine ten-god at the foot of each card, with English ten-god names and localized five-element labels (`Wood/木`).
- Zi Wei palace cells now show stellar brightness (`旺/庙/陷/利`) beneath the major stars; detail copy includes brightness, decade stem/branch and growth phase; detail chips use a compact two-column grid.
- Heluo detail now exposes upper/lower trigram and line state as factual rows, with the active line described from engine output instead of placeholder copy.
- Reduced duplicated status pills, raised small-label sizes, and normalized `BASIC_VALIDATED` into readable “BASIC VALIDATED”.
- Switching language re-renders live values instead of falling back to static placeholders; the top date and place also localize from the canonical civil time.
- Updated misleading “illustrative placeholder” microcopy now that the workspace is engine-backed; the sample-chart button runs the real calculation instead of opening static data.

## 0.7.0 — Live engine wiring

- Frontend no longer shows calculated placeholders: `live.js` posts the birth form to the A backend and renders only API-returned values (four pillars, ten gods, hidden stems, Na Yin, element shares, Da Yun, twelve palaces/stars/decades, pre-heaven/post-heaven/annual hexagrams and lines).
- Added `server/a_backend.py` implementing `POST /v1/chart-sessions` and `GET /v1/chart-sessions/{id}/{bazi|ziwei|heluo}`; sessions are in-memory, 30-minute TTL, never logged or persisted.
- Birth location resolves through the engine registry (793 cities, country suffix tolerated) or explicit coordinates; unknown places return `unknown_location` instead of a guess.
- "Calculation & source status" panel now shows true solar time, timezone, corrections, resolver/policy versions and warnings (including the noon-assumption warning when birth time is unknown).
- Year switches refetch the annual hexagram from the engine instead of reusing a stale chart.
- Static validation now syntax-checks `live.js` as well; all original SVG masters remain byte-identical.

## 0.6.0 — Polish, full i18n & interaction fixes

- Completed EN / Simplified / Traditional coverage for dynamic content: pillar details, palace descriptions, hexagram and line text, five-element labels, cycle labels, at-a-glance values and report cover copy. Fixed mixed simplified/traditional strings in the zh locales.
- Year selection now stays in sync between the chart workspace, report preview and order summary; the report-language selector updates the order summary immediately.
- Added hash-based view routing: browser back/forward moves between journey steps, deep links such as `#workspace` open directly, and focus moves to the active view heading.
- Fixed the Ji Ji annual hexagram line rendering (lines are stored bottom-to-top) and made the annual hexagram code follow the selected year.
- Custom IANA time-zone input is validated via `Intl`; the sex field is enforced in submit validation; birth-form prefill logic deduplicated.
- Accessibility: `aria-pressed` / `aria-selected` / `aria-expanded` states on chart selectors and toggles, `role="alert"` on the checkout error, larger touch targets for year/icon/motion controls, and a consent-checkbox fallback for browsers without `:has()`.
- Performance & typography: web fonts load through preconnect + `<link>` instead of a render-blocking CSS `@import`; added CJK font fallbacks and Chinese-specific heading/eyebrow metrics; added an SVG favicon.
- Original Hetu and logo SVG masters remain byte-identical; the static validation suite passes (214 UI keys checked in three locales).
- Hero Hetu artwork is now text-free: removed the center 河圖/HETU label and the bottom caption line; the motion control is a compact icon-only circular button with a localized screen-reader label.
- UI polish: scroll-in reveal for landing sections, view/panel fade transitions, detail-panel refresh animation on selection; richer card hover states (tradition cards lift with symbol zoom, pillar cards gain a gold top rule when active, selected palaces gain a gold corner dot), plus micro-interactions on buttons, cycle chips, scope rows and summary cards. All motion respects `prefers-reduced-motion` and content remains visible without JavaScript.

## 0.5.0 — Product A web direction

- Replaced the Product B NFC / daily-use flow with Product A's independent website journey.
- Added editorial landing page, tradition overview and methodology page.
- Added birth-data form with date, local birth time, time accuracy, sex for traditional rules, birthplace and IANA time zone handling.
- Added free chart workspace with BaZi, Zi Wei twelve-palace and Heluo Pre-Heaven / Later-Heaven / annual views.
- Added interactive pillar, palace, hexagram-line and year selection controls.
- Added selected-year annual report preview around five stable life dimensions.
- Added email and order review flow with no live payment, no configured price and no email delivery.
- Added EN / Simplified Chinese / Traditional Chinese interface strings.
- Added slow, controllable Hetu rotation. Motion is applied only to the original SVG image element and respects reduced-motion preferences.
- Preserved the original Hetu and LIORIN logo SVG files byte-for-byte.
