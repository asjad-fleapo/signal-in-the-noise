# 21-m-home: Home on a phone (later pass)

Frame: screens/21-m-home.html · Route: `/` at widths under 768px · Size: 390×844

## 1. Purpose
The phone version of Home. Same job as 02-home: in one glance, how the market feels, which of the 40 stocks have the best chance, what fakes were caught, and how the practice money is doing.

- Requirements shown: 1 research, 3 forecast, 5 manipulation rejection, 6 risk, 8 guardrails.
- Scoring: explainability and UX (15%). The target user lives on a phone.
- Status: later pass. The desktop layout is the build target for judging. Build this only after frames 02 to 19 work.

## 2. Entry and exit
- Arrive: app open, or the Home tab.
- A row in the ranked list → 22-m-research for that ticker.
- "+35 more" → the full ranked list (same screen, list expanded, scrolls).
- "We caught 2 fakes today" → News tab (08-news-check, phone layout not drawn).
- Practice money card → Portfolio tab (15-portfolio, phone layout not drawn).
- Language toggle switches EN and HI in place.

## 3. Layout and components
Logic owner: `specs/02-home.md`. This spec only lists what changes on a phone.

No sidebar, no top bar, no footer. `shell/AppShell.tsx` switches on `useMediaQuery("(max-width: 767px)")` and renders `shell/MobileShell.tsx` (new): a 52px status area, the page, a 30px guardrail strip and a 64px `shell/TabBar.tsx` (new).

| Region | Height | Component | Change from desktop |
|---|---|---|---|
| Status area | 52 | `MobileShell` header | Logo, date and market status, EN/हिं toggle. The index strip is gone: NIFTY moves into the mood card. |
| Mood card | 82 | `home/MoodCard.tsx` | One row: mood word left, NIFTY 50 close right. Sensex, Bank Nifty and USD/INR are dropped. |
| Ranked list | 34 + 272 | `home/RankedList.tsx` with `compact` | Top 5 only, then "+35 more". Bottom 3 are behind the expand. Rows are 46px, the whole row is the tap target. |
| Guardrail line | 32 | `ui/GuardrailLine` | Same text, 11px. |
| Fakes card | 80 | `home/FakesCard.tsx` with `compact` | Title and the two trust badges only. Reasons are on the News tab. |
| Practice money | 81 | `home/PracticeSummary.tsx` with `compact` | Value, day change, one "3 safety limits OK" chip. Meters are on the Portfolio tab. |
| Guardrail strip | 30 | `shell/GuardrailFooter.tsx` with `short` | One line. Tap opens the full disclosure in a bottom sheet. |
| Tab bar | 64 | `shell/TabBar.tsx` | Home, Research, News, Portfolio, Explain. |

Tabs map to routes: Home `/`, Research `/research/:ticker` (last opened, default HDFCBANK), News `/news`, Portfolio `/portfolio`, Explain `/explain/:ticker`. Report card, Market Shock and Behind the scenes are reached from links inside these screens, not from the tab bar.

## 4. Data
Same calls as 02-home, see `api-contract.md`: GET `/api/market` (mood, NIFTY), GET `/api/forecasts?run=latest&sort=p_desc` (rows: `name`, `price`, `change_pct`, `sector`, `p_yes`), GET `/api/feed?limit=50` (`caught_today`, the trust values of the two newest caught items), GET `/api/portfolio` (`value`, `change_pct`, `day`, `limits[].state`). No new endpoints.

## 5. Logic
All ranking, mood and limit rules are in `specs/02-home.md` and `logic/forecast-and-calibration.md`. Phone-only rules:
1. Show `forecasts.slice(0, 5)`. The more row reads "+{total − 5} more, down to {last.name} at {last.p_yes}".
2. "3 safety limits OK" when every `limits[].state === "ok"`. Otherwise show the first non-ok limit by name with the amber or red chip.
3. The first viewport must hold all four blocks without scrolling at 390×844. On shorter phones the page scrolls. The tab bar and guardrail strip stay fixed.

## 6. States
Same six states as `specs/20-states.md`, row "02 Home". On a phone the `StateCard` uses `size="panel"` at full width in place of the ranked list. Stale and closed show in the status area text ("market closed", "prices 47 min old") and not as a separate banner, to save height.

## 7. Interactions and copy
| Control | EN | HI |
|---|---|---|
| List title | "Today’s 40 chances, ranked" | "आज के 40 अनुमान, क्रम से" |
| List caption | "chance to beat NIFTY 50 in 4 weeks" | "4 हफ़्तों में NIFTY 50 से बेहतर करने की संभावना" |
| More row | "+35 more, down to Asian Paints at 41" | "+35 और, Asian Paints (41) तक" |
| Mood | "Today’s mood" · "Calm day" | "आज का मिज़ाज" · "शांत दिन" |
| Fakes card | "We caught 2 fakes today" | "आज हमने 2 फ़र्ज़ी ख़बरें पकड़ीं" |
| Practice card | "Practice money" · "not real money" · "3 safety limits OK" | "अभ्यास का पैसा" · "असली पैसा नहीं" · "3 सुरक्षा सीमाएँ ठीक" |
| Tabs | Home · Research · News · Portfolio · Explain | होम · रिसर्च · ख़बर · पोर्टफ़ोलियो · आसान भाषा |

Receipts and other detail open as a bottom sheet (`ui/Sheet.tsx`, 28px top radius, drag handle), not as the desktop side drawer.

## 8. Guardrails
- `GuardrailLine` under the ranked list: "Chances, not promises. Education, not investment advice. Not a SEBI-registered adviser."
- Fixed strip above the tab bar on every phone screen: "We teach, we don’t tip. Education, not advice. Paper trades only."
- The practice card carries the PAPER tag and "not real money".
- No arrows or colours that read as an instruction to act. The number is always "62 /100", never a rating word.

## 9. Accessibility and projector
- Not shown on the projector. Sizes follow phone norms: row names 14.5px, chances 20px, captions 11 to 12.5px.
- Tap targets are at least 44px high (rows 46px, tabs 64px, toggle 36px with 44px hit area).
- Tab bar: `<nav aria-label="Main">`, the current tab has `aria-current="page"`, and it is marked by a filled pill plus bold text, not colour alone.
- The News tab badge has `aria-label="2 fakes caught today"`.
- Respect the bottom safe area: add `env(safe-area-inset-bottom)` under the tab bar.

## 10. Build notes
- New files: `src/components/shell/MobileShell.tsx`, `src/components/shell/TabBar.tsx`, `src/hooks/useMediaQuery.ts`. Add a `compact` prop to the three home components instead of writing phone copies.
- Build order: after all desktop frames. Start with the shell and tab bar, then this screen.
- Shortcut allowed: one breakpoint at 768px, no tablet layout.
- API: nothing new.

## 11. Done when
- [ ] At 390×844 in device mode the four blocks, the strip and the tab bar are visible with no scroll.
- [ ] The top 5 match the first five rows of 02-home at desktop width.
- [ ] Tapping HDFC Bank opens the phone research screen. Tapping each tab changes the route and the active pill.
- [ ] The guardrail strip is visible on every tab and opens the full disclosure.
- [ ] Hindi toggle changes all labels, including the tabs.

## 12. Demo line
"This is the same desk on a phone. The projector view is what we built for today. The phone is the next pass."
