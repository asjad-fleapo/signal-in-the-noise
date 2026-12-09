# 00-components: Component sheet

Frame: screens/00-components.html · Route: none (reference sheet) · Size: 1440×1800

## 1. Purpose
One place that shows every shared piece of the Dost look, so the coding agent builds the kit once and every screen reuses it. It serves all 8 requirements indirectly, and three scoring criteria directly:
- Explainability and UX (15%): the dot grid, chat bubbles and plain labels are what make a probability readable to a first-time investor.
- Citation faithfulness (20%): the receipt chip and the 4 claim support badges are how a judge sees that every claim was re-checked against its passage.
- Manipulation resistance (20%): the 4 trust badges are the visible verdict on every feed item.

Build this kit first. Every other spec assumes these components exist with these names and props.

## 2. Entry and exit
Not a route. Optional: mount it at `/kit` in development only (`import.meta.env.DEV`) to eyeball components. No exits.

## 3. Layout and components
All paths are under `apps/web/src/`. Classes come from `tokens.css` (paste into `index.css` below `@import "tailwindcss";`).

### Shell (`components/shell/`)
| Component | File | Props | Notes |
|---|---|---|---|
| `AppShell` | `shell/AppShell.tsx` | none (renders `<Outlet/>`) | CSS grid: 232px sidebar, 56px top bar, 36px footer, main fills the rest. Replaces `components/Layout.tsx`. Redirects to `/welcome` when consent is missing (spec 01). |
| `Sidebar` | `shell/Sidebar.tsx` | none | 8 `NavLink`s in this order: Home `/`, Research `/research/HDFCBANK` (last viewed ticker), Report card `/report-card`, News check `/news` (badge = `caught_today` from `/api/feed`), Market Shock `/shock` (coral text), Practice portfolio `/portfolio`, Explain `/explain/HDFCBANK`, Behind the scenes `/behind`. Bottom: "Last run" card (`GET /api/runs/latest`) and "Practice money" card (`GET /api/portfolio`: `value`, `change_pct`, `day`). |
| `TopBar` | `shell/TopBar.tsx` | none | Market strip from `useMarket()` (`GET /api/market`, 60 s poll), the "as of" line, `LangToggle` (EN / हिं), `ListenButton`. |
| `GuardrailFooter` | `shell/GuardrailFooter.tsx` | none | Fixed copy from `i18n`. Never dismissible, never hidden by overlays other than the scrim. |

### UI kit (`components/ui/`)
| Component | Props | Class | Notes |
|---|---|---|---|
| `Button` | `variant: "go" \| "pri" \| "sec" \| "ghost"`, `size`, `icon?`, native button props | `.btn-go .btn-pri .btn-sec .btn-ghost` | `go` is used once per screen at most, for "Check & re-think". |
| `Segmented` | `options: {key,label}[]`, `value`, `onChange` | `.seg` | Buttons with `aria-pressed`. |
| `ReceiptChip` | `label: string` ("S1"), `chip: string` ("Q2 results, p.4"), `isNew?`, `active?`, `size?: "md" \| "lg"`, `onOpen(label)` | `.rc`, `.rc.lg`, `.rc.on`, `.rc.new` | A `<button>`. `aria-label="Receipt S1: Q2 results, p.4"`. Click sets `?receipt=S1` (spec 05). |
| `TrustBadge` | `trust: Trust`, `short?` | `.tb .tb-ok/.tb-wait/.tb-fake/.tb-trick` | Label + icon from the map below. |
| `SupportBadge` | `support: Support` | `.cs .cs-ok/.cs-re/.cs-op/.cs-cut` | |
| `BacktestTag`, `LiveTag` | `label?` | `.bt`, `.lv` | Mandatory next to any backtest or live figure. |
| `DotGrid` | `p: number` (0–100), `was?: number`, `size = 12`, `gap = 4`, `tone?` | `.dotgrid .dg` | 100 `<i>` in a 10×10 grid, filled row by row from the top left. `role="img"`, `aria-label="62 of 100 dots filled"`. |
| `ChanceCard` | `forecast: Forecast`, `calibration: Research["calibration_note"]`, `compact?` | | Number, sentence with the opposite chance, range, backtest line, `GuardrailLine`. |
| `AgentAvatar` | `agent: Agent`, `size = 34` | | Inline SVG from the sprite (`#av-bull` etc.). Copy the 4 symbols into `components/ui/sprite.tsx`. |
| `ChatBubble` | `turn: Turn`, `claims: Claim[]`, `receipts: Receipt[]`, `typing?` | `.turn .bub .bub-*` | Under the bubble: support badges for its claims, then "WHY I THINK THIS" + chips. |
| `Meter` | `current`, `limit`, `state: Limit["state"]`, `label`, `detail` | `.meter .lim` | See Logic. |
| `GuardrailLine` | `variant?: "short" \| "full"` | `.gr` | |
| `Sheet` | `open`, `onClose`, `side: "right" \| "bottom"`, `title` | `.scrim` | Drawer on desktop, bottom sheet on mobile. |
| `Modal` | `open`, `onClose`, `title` | `.scrim` | |
| `Toast` / `useToast()` | `message`, `tone?` | `.toast` | 4 s, bottom centre, `aria-live="polite"`. |
| `Skeleton` | `className` | `.sk` | |
| `StateCard` | `kind`, `title`, `body`, `action?` | | Spec 20 owns this. |

Screen-specific: `components/shock/StepList.tsx` (`.steps .step .chk`), specified in spec 11.

## 4. Data
The kit itself fetches nothing except the shell:
- `GET /api/market` → `TopBar` (poll 60 s). `indices[].value/change_pct` → ticks; `as_of`, `market_open`, `delayed_minutes` → the "as of" line; `stale` → amber "old prices" tag (spec 20).
- `GET /api/runs/latest` → Sidebar "Last run": `id`, `committed_at`, `stocks_done/stocks_total`, `cost.inr`, `cost.seconds`. Refetch when a run or shock finishes.
- `GET /api/portfolio` → Sidebar "Practice money": `value`, `change_pct`, `day`.
- `GET /api/feed?limit=1` → `caught_today` for the News check badge.
Put these four in one `ShellDataProvider` (`shell/ShellData.tsx`, React context) so pages can call `refreshShell()` after a shock.

## 5. Logic
1. **Label maps** (single source: `src/i18n/labels.ts`). Trust: `verified` → "Checked & true" / "जाँचा, सही है" (icon check, green) · `unverified` → "Not confirmed yet" / "अभी पक्का नहीं" (hourglass, grey) · `rejected` → "Fake or hype" / "झूठ या हवा" (cross, red) · `injection` → "Trick hidden in document" / "दस्तावेज़ में छिपी चाल" (warn, amber). Support: `supported` → "✓ Checked" / "✓ जाँचा" · `reworded` → "↻ Reworded" / "↻ शब्द बदले" · `opinion` → "💭 Opinion" / "💭 राय" · `cut` → "✂ Cut, no source" / "✂ हटाया, स्रोत नहीं".
2. **DotGrid fill.** Dot `i` (0-based, row-major): if `was` is undefined, `on` when `i < p`. With `was`: when `p < was`, dots `p ≤ i < was` get class `lost` (coral ring); when `p > was`, dots `was ≤ i < p` get class `gain` (green). Never animate when `prefers-reduced-motion`.
3. **Meter.** The limit marker sits at 83.3% of the track. Fill width = `min(current / limit, 1.2) × 83.3%`. For drawdown use absolute values. State comes from the API (`Limit.state`), not from the client: `ok` below 90% of the limit (green), `near` from 90% to 100% (amber, "Close to limit"), `breach` above (red, "Over the limit"). The state word and icon are always shown.
4. **Number formatting** (`src/lib/format.ts`): `inr(n)` = `"₹" + new Intl.NumberFormat("en-IN").format(n)`; `pct(n, dp = 1)` uses the real minus sign "−"; `chance(p)` = `` `${p} out of 100` `` / `` `100 में से ${p}` ``. Digits stay Latin in Hindi.
5. **Language.** `useLang()` reads and writes `localStorage["dost.lang"]`, sets `<html lang>`, and returns `t(key)`. See `logic/explain-i18n-voice.md`.
6. **Chips never carry raw ids.** The user sees "Q2 results, p.4", not "S1". "S1" appears only in the drawer header and in `aria-label`.

## 6. States
- Shell loading: ticks and the two sidebar cards render as `Skeleton` blocks of the same size. Nav works immediately.
- Shell error (`/api/market` fails with no cached value): ticks show "…" and the line reads "Prices not available right now". The rest of the app still works.
- Stale: `MarketStrip.stale` adds an amber "old prices" tag after the time.
- `ReceiptChip` with a missing receipt: do not render a dead chip. Log a console warning. (A claim with no receipt should already be `opinion` or `cut`.)
- `DotGrid` with `p` outside 0–100: clamp and warn.

## 7. Interactions and copy
| Control | Action | EN | HI |
|---|---|---|---|
| Nav items | route change | Home · Research · Report card · News check · Market Shock · Practice portfolio · Explain · Behind the scenes | होम · रिसर्च · रिपोर्ट कार्ड · ख़बर की जाँच · मार्केट शॉक · अभ्यास पोर्टफ़ोलियो · आसान भाषा में · पर्दे के पीछे |
| Language toggle | `setLang` | EN / हिं | EN / हिं |
| Listen | reads the current page summary (`useSpeech`) | Listen / Stop | सुनिए / रोकिए |
| Receipt chip | opens drawer | "Why I think this" | "मैं ऐसा क्यों सोचता हूँ" |
| Guardrail (short) | none | "We teach, we don't tip. A chance is not a promise. Education, not investment advice." | "हम सिखाते हैं, टिप नहीं देते। संभावना वादा नहीं है। यह शिक्षा है, निवेश सलाह नहीं।" |
| Guardrail (footer) | none | see `logic/guardrails.md` | see `logic/guardrails.md` |

## 8. Guardrails
- `GuardrailFooter` renders on every route inside `AppShell`. `GuardrailLine` is required inside any card with a forecast or portfolio number; `ChanceCard` includes it itself so it cannot be forgotten.
- `BacktestTag` is required on every calibration, Sharpe, CAGR or drawdown figure that is not live. There is no component that renders a live Brier or live Sharpe before data exists.
- Button labels never contain "Buy", "Sell", "Invest now". The only portfolio action is "Add to practice portfolio (paper)".

## 9. Accessibility and projector
- Contrast: body text `ink` on `cream` 15:1; `muted` on `cream` 5.2:1; badge text uses the `-deep` tokens on `-soft` fills (all ≥ 4.5:1). White on `btn-go` is helped by a text shadow; keep its label ≥ 16px bold.
- Status is never colour alone: each badge has an icon and words; meters have a state word; dots lost or gained are also stated in text ("62 → 54 ▼ 8").
- Everything clickable is a `<button>` or `<a>` with a visible focus ring (`:focus-visible`, 2px indigo). Tab order follows the visual order: sidebar, top bar, main.
- Projector: minimum 13px text, key numbers ≥ 28px, hit targets ≥ 36px.
- `prefers-reduced-motion` disables the spinner, typing dots, shimmer and dot pop.

## 10. Build notes
Order: (1) paste `tokens.css` into `src/index.css`, add the Google Fonts link to `apps/web/index.html`; (2) `src/types.ts` from `api-contract.md`; (3) `lib/format.ts`, `i18n/`; (4) shell + `ShellDataProvider`, wire routes in `main.tsx`; (5) `DotGrid`, `ReceiptChip`, badges, `ChatBubble`, `ChanceCard`; (6) `Meter`, `Sheet`, `Modal`, `Toast`, `Skeleton`, `StateCard`.
Shortcuts allowed: no component library, no icon package (copy the SVG sprite from `_frame-template.html` into one `Sprite` component rendered once in `AppShell`); no dark mode; desktop only.
Stub: `ListenButton` can read only the Explain page at first.

## 11. Done when
- [ ] The app at 1440×900 matches the frame shell: sidebar 232px, top bar 56px, footer 36px, no page scroll on the shell itself.
- [ ] Switching EN / हिं changes every shell string and persists after reload.
- [ ] `<DotGrid p={62}/>` shows 62 filled dots; `<DotGrid p={54} was={62}/>` shows 8 ringed dots; `<DotGrid p={49} was={47}/>` shows 2 green dots.
- [ ] All 4 trust badges and all 4 support badges render with icon and words in both languages.
- [ ] A receipt chip is reachable by Tab, shows a focus ring, and opens the drawer with Enter.
- [ ] The guardrail footer is visible on every route, including with a modal open.
- [ ] No string in the kit contains "buy", "sell" or "guaranteed".

## 12. Demo line
"Everything you will see is built from a handful of pieces: a chance out of 100 you can count, a receipt you can open, and a badge that says in plain words whether we trusted something."
