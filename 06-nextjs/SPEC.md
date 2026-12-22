# FPL Gaffer — Frontend Spec

Stack: Next.js 15 · React · TypeScript · DM Sans + DM Mono · inline styles · Wax Room theme
API: FastAPI at `NEXT_PUBLIC_API_URL` (see `.env.local`)
Runtime: bun

---

## What's built

A two-phase squad optimiser — **Setup → Results** — desktop only.

### Setup phase

**Pitch (left 70%)**
Displays 15 player slots in 4 rows: 2 GKP · 5 DEF · 5 MID · 3 FWD.
Empty slots are dashed circles with a + icon. Filled slots show the club's SVG kit.
- Clicking an empty slot opens the player picker, filtered to that position
- Hovering a filled player shows two hover buttons: lock (amber) and remove (✕)
- A locked player has an amber badge bottom-left and is excluded from transfers by the optimiser
- Each filled slot shows a fixture pip below the price: difficulty dot + opponent + H/A
- Slots with a club at > 3 players show an amber `!` badge (FPL 3-per-club rule)
- While the optimiser is running, a blur overlay covers the pitch to block double-submit

**Sidebar (right 30%)**
- **Optimising For** — shows the current gameweek name and a live countdown to the deadline
- **Planning Horizon** — 1 / 2 / 3 GW selector; sub-label shows actual GW range (e.g. GW35–36)
- **Budget** — two read-only cards: Squad Value (sum of player prices) and In The Bank; editable ITB input below
- **Free Transfers** — stepper 0–5; transfers beyond this cost −4 pts each
- **Chip** — one active chip at a time: Wildcard · Free Hit · Bench Boost · Triple Captain
- **Squad** — player count progress bar (0–15)
- **Optimise Squad** button — sends the squad + settings to the API and moves to Results phase

**localStorage persistence** — squad + locked flags are serialised to `fplg_squad` in localStorage on every change and rehydrated on mount.

### Results phase

**Pitch (left 70%)**
Shows the optimised starting XI in auto-formation (from optimizer `is_starter` flag) + bench of 4 below.
- Transfer-in players: green glow ring around their shirt
- Transfer-out players: faded (opacity 0.45)
- Captain: purple **C** badge top-right of shirt
- Availability badges bottom-right: amber `?` doubtful · red `✕` injured · orange `S` suspended
- Below each player: one column per GW in the horizon showing xP value + fixture pip + opponent

**Sidebar (right 30%)**
- **Back to Setup** button — returns to setup, preserving the squad state
- **Expected Points** — xP cards per GW + total
- **Captain** — one card per GW showing recommended captain, fixture, and doubled xP
- **Transfers** — OUT → IN pairs with prices and net spend
- **Cost Analysis** — sold / bought / net spend totals

---

## Player Picker

Full-screen modal that opens when clicking an empty slot.
- Filtered to the clicked position
- Excludes players already in the squad and injured/suspended/unavailable players
- Players from clubs already at the 3-per-club cap are greyed out and unclickable
- Sort by: xP GW+1 · xP GW+2 · xP GW+3 · Price
- Each row: position · name (status dot if doubtful) · club · next fixture + difficulty · xP · price
- Click a row to add the player and close the picker

---

## Header

`fpl-gaffer` logo · divider · gameweek name · deadline countdown (pulses red if < 3h) · about button (opens About modal)

## About Modal

Triggered by the "about" button in the header. Closes on backdrop click or ✕.
- `fpl-gaffer` logo + close button
- Short description of what the tool is
- Three info rows: Solver · Data · Stack

### Future: live accuracy metric
Once the evaluation pipeline is built, surface a key stat here — e.g. "X pts above average manager this season" or "X% of transfers were net positive." One number, no explanation needed. The modal becomes proof the tool works, not just a description of it.

---

## Feature requests

### Later

- **Player name truncation** — truncate long names on the pitch slot; show full name on hover tooltip.
- **First-open welcome popup** — shows once (localStorage flag), 3-step explainer, slide-in card style.
- **About modal enrichment** — real description, one-liner on LP optimizer, "suggest a feature" GitHub link, built-by credit.
- **Points history in picker** — show last 5 GW actual scores per player alongside xP. Needs extra data from API.
- **Compare mode** — side-by-side current vs optimised squad. High effort, revisit when core UX is stable.
- **Mobile layout** — desktop-only by design for now.
