# DESIGN_UI: dashboard and website design system

Identity: "technical magazine meets instrument panel". Same DNA as the deck (docs/design/DECK_DESIGN.md): hairlines, big numerals, mono labels, one accent. Orange means "risk / two-wheeler". Everything else is neutral, so the risk always reads first.

## 1. Colour tokens (CSS variables; implement both themes)
Light (default, "paper")
--bg:#F3EFE6  --surface:#EDE8DC (panels, no card shadows)  --text:#151515  --text-2:#5E5A51 (secondary, passes AA on --bg)  --muted:#7A756B (non-essential labels, large text only)  --rule:#C9C3B6 (0.75px hairlines)  --rule-strong:#151515
--accent:#E8572A (graphics, large type, key marks)  --accent-text:#B8421A (orange for SMALL text; verify >= 4.5:1 on --bg)
Dark ("instrument")
--bg:#151515  --surface:#1D1C1A  --text:#F3EFE6  --text-2:#A9A398  --muted:#8A857B  --rule:#3A3935  --rule-strong:#F3EFE6
--accent:#F26A3C (a touch lighter for dark backgrounds)  --accent-text:#F58A62
Rules: orange appears at most 2-3 times per view and always means risk or the two-wheeler. Contrast: body text >= 4.5:1, large text and graphics >= 3:1; write a small script (tests/contrast) that checks every token pair and fails the build below those ratios. Respect prefers-color-scheme with a visible toggle that stores the choice.

## 2. Data-visualisation palette (must stay colour-blind safe and monochrome-printable)
Severity (ordered, single hue family): minor = #D9B8A8, moderate = #E8572A at 70% mix = #EE8A64, serious = #C23A0F? -> choose three steps of orange that are distinguishable by lightness alone (L* spread >= 15) and verify with a colour-blindness simulation. Always pair colour with a second cue (label, pattern or marker shape).
Vehicle types: two_wheeler = accent orange; all other classes = neutral greys/charcoal with different markers or lightness (car #151515, bus/heavy #5E5A51, three_wheeler #8A857B outline, bicycle/pedestrian = hollow marks). No rainbow, no purple/blue.
Heatmap (hotspots): sequential ramp from --bg through #EBC9B8 and #E8572A to #7A2208, linear in lightness; transparent below a minimum value so the road stays visible. Show a legend with units.
Confidence intervals: horizontal bar with a hairline whisker; tied sites share a drawn bracket.
Never encode meaning in colour alone; add direct labels instead of legends where possible.

## 3. Typography (self-host via npm @fontsource packages; no external CDN; font-display: swap)
1. Display: Inter Tight, weights 600/700 (headlines, big numerals; close to the deck's Arial/Helvetica Bold)
2. Body: Inter, weights 400/500/600, 15-16px base, line-height 1.55
3. Mono labels: JetBrains Mono 400/500, 11-12px, UPPERCASE, letter-spacing 0.08em (section labels like "02 / SITE COMPARISON", "FIG. 03")
4. Editorial numerals/quotes: Instrument Serif 400 italic, used SPARINGLY (one pull statistic or quote per page)
5. Tabular numbers: enable `font-variant-numeric: tabular-nums` for every table and metric.
Scale (fluid with clamp): display 56-120px, h1 40-56, h2 28-36, h3 20-24, body 15-16, caption 12-13, mono 11-12. Left-aligned text, measure 60-72ch, strong size contrast between levels.

## 4. Layout and components
12-column grid, max width 1320px, outer margin 24-48px, 8px base spacing. Asymmetric compositions (5/7, 7/5, 3/9). Hairlines instead of cards; panels use --surface with 0 radius or 2px radius at most; no shadows, no gradients, no glows, no emoji or icon clutter (a small set of plain SVG glyphs for UI controls is fine).
Header strip on every page: mono label left (section), project label right, 1px hairline under; sticky, 56px.
Key components: Stat (giant number + unit + one-line caption + source label), RuledTable (value | description | source, hairline rows), SiteRankStrip (sites on a horizontal axis with CI whiskers and tie brackets), HotspotMap (canvas/SVG site plan with ramp), RoadProfile (risk along the road, area chart), ReplayPanel (canvas animation of the two vehicles with footprints, trail, live TTC/PET/DRAC readout, scrubber, speed 0.25x-4x, keyboard control), ConflictTable (sortable, filterable, virtualised, URL-synced filters), RobustnessMatrix (assumption x site grid with tau values and a pass/fail mark), LimitationsPanel (always visible link, never hidden), DataCoverageBadge ("63 min recording, daytime/evening unknown"), EmptyState/Loading/Error with plain messages.
Honesty UI: any value derived from class-default boxes carries a small "?" marker linking to the limitations page; DEL2 carries a visible inflation notice; tied sites are drawn as tied.

## 5. Motion (restrained; every animation explains something)
Durations 120-240ms for UI, 400-700ms for first-load reveals; easing cubic-bezier(0.2, 0.7, 0.2, 1). Allowed: hairlines drawing in left to right on first view; numbers counting up once to their real value (final value must be exact; disabled for reduced motion); hotspot map fading in cell by cell by rank; replay animation (the product's core motion); smooth theme crossfade; hover underline on links. Forbidden: parallax, bounce, spinning, scroll-jacking, decorative loops. Honour prefers-reduced-motion (instantly show final state). Keep the main thread free: animate transform/opacity only, requestAnimationFrame for canvas, cap at 60 fps.

## 6. Pages (information architecture)
1 Overview (the story in one screen: problem number, site ranking strip with ties, top-3 hotspot claim, how robust), 2 Sites (compare six recordings with CIs and data coverage), 3 Site detail (hotspot map, road profile, close-pass profile, conflict table, replay), 4 Robustness (sensitivity matrix, reliability curves), 5 Interventions (rules with evidence and "recommendation, not model-proven"), 6 Counterfactual (clearly labelled model-based), 7 Method and limitations (pipeline diagram, definitions, failure-case gallery, sources and credits, licences).

## 7. Quality bars
Lighthouse performance >= 90 and accessibility >= 95 on the built site; keyboard operable, visible focus ring (2px accent), ARIA for charts (text alternative with the key figures), responsive from 360px; first load under 300 kB JS gzipped excluding data (lazy-load data per site; large conflict files must be chunked or pre-aggregated at build time).