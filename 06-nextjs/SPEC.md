# FPL Gaffer: frontend spec

Stack: Next.js 16, React, TypeScript, bun. API: FastAPI at `NEXT_PUBLIC_API_URL`.

The design comes from my identity skill (`abzal-identity`, spec `5-fpl-gaffer.md`). That skill decides colours, type, wording and components. This file describes what the app does.

- `src/app/globals.css` is an unchanged copy of `identity.css`. Do not edit it: change the skill and copy it again.
- `src/app/extra.css` has the few rules that the identity does not have.
- `src/components/identity` has the shared parts as React components.
- `src/lib/squad.ts` makes each number that a tab shows. Do not calculate points in a component.
- `src/lib/kits.ts` gives each club one of six shirts and two colours. Do not use badges or photographs.

## Squad

- The page asks the solver for the best new squad when it opens: 100.0m, three gameweeks, no chips.
- The gameweek toggle changes the eleven, the captain and the points. The 15 stay the same.
- The best eleven of a gameweek is worked out in the browser, with the same rule as `best_eleven()` in `03-ml/evaluation/season.py`.
- A change of the budget, or a player left out, starts a new pick. The old squad stays until the new one is ready.
- If no legal squad exists, nothing moves and the status box says so.
- On a phone the status box comes directly after the controls, so that each answer is in view.
- A click on a player marks him and shows his infobox. A click in a table also moves the focus there.
- The note below the pitch gives the date of the forecast (`GET /forecast`).

## All players

One sortable table with a filter for the position. A name opens the player in the Squad tab.

## How it works

An article. Its facts come from `README.md` and `03-ml/evaluation/RESULTS.md`. Change them together.

## My team

For somebody who has a team already.

- **Setup.** 15 places on the pitch. An empty place opens the player picker. A player can be locked or removed.
- The picker leaves out players who are in the team, and puts players who cannot play last. It refuses a fourth player from one club.
- Settings: gameweeks to plan for (1 to 3), one chip or none, free transfers (0 to 5), money in the bank.
- The button works with 0 players (a new squad) or 15. Each empty place would count as a paid transfer.
- `localStorage` keeps the team in `fplg_squad`. Players who left the game are dropped, and the page says how many.
- The team cannot be edited while the solver runs.
- **Result.** The eleven, the bench and the captain that the solver chose, the transfers with their cost, and the points for each gameweek.
- The eleven and the captain are the same in each gameweek. Triple Captain counts three times in the first gameweek only.
- The solver asks more than 2 points of each transfer (`transfer_cost`). A week without a transfer is normal.

## Keyboard and screen readers

- Players, places and actions are buttons with names. Status, difficulty and captain are written in words or numbers.
- The picker keeps the focus inside, closes with Escape, and returns the focus (`src/hooks/useModal.ts`).

## Ideas

- Show the points of the last five gameweeks in the picker. This needs more data from the API.
- Compare my team with the best squad.
- Show the result of live scoring in How it works, after enough gameweeks.
