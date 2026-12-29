# FPL Gaffer: guide to the web app

This guide tells you what to change, where, and how. What each tab does is in [`SPEC.md`](SPEC.md). The full project setup is in [`../README.md`](../README.md).

Public address: https://fpl.aamirbay.me

## Run it on your computer

1. Start the API: `cd 05-api && ../.venv/bin/python -m uvicorn main:app`
2. In `06-nextjs/.env.local`, set `NEXT_PUBLIC_API_URL=http://localhost:8000`.
3. Start the app: `cd 06-nextjs && bun install && bun dev`
4. Open http://localhost:3002.

The chess site also uses port 8000. To run both, add `--port 8010` to step 1 and use `http://localhost:8010` in step 2.

## What to change, and where

All paths start in `06-nextjs/`.

| I want to change | File |
| --- | --- |
| The players, prices and points | No file. Run the weekly command (below). |
| The text of How it works | `src/components/HowTab.tsx` |
| The names or the order of the tabs | `TABS` in `src/components/Gaffer.tsx` |
| The Squad tab | `src/components/SquadTab.tsx` |
| The All players table | `src/components/PlayersTab.tsx` |
| The My team tab | `src/components/my-team/` |
| The shirt of a club | `src/lib/kits.ts` |
| The title in the browser tab | `src/app/layout.tsx` |
| The four links at the top | `src/components/identity/SiteHeader.tsx` |
| The addresses of the other sites | `src/lib/sites.ts` |
| A style that only this app needs | `src/app/extra.css` |
| The rules of the solver | `../04-optimizer/config.yaml` |

Do not edit `src/app/globals.css`. It is a copy of the `abzal-identity` skill. Change the skill, then copy the file again.

## Update the forecast each week

Do this after the last match of a gameweek and before the next deadline. Run it in the root folder of the repo:

```bash
.venv/bin/python scripts/run_gameweek.py
```

The app can show old numbers for five minutes after the run.

## Add the shirt of a new club

A club without an entry gets a grey shirt.

1. Open `src/lib/kits.ts`.
2. Add a line with the short name that FPL uses:

   ```ts
   LEE: { kit: "sleeves", a: "#FFFFFF", b: "#FFCD00" },
   ```

3. For `kit`, use `plain`, `stripes`, `hoops`, `halves`, `sleeves` or `sash`. `a` is the main colour and `b` is the second colour.

## Hide the My team tab

Delete its line from `TABS` in `src/components/Gaffer.tsx`. Put the line back to show the tab again.

## Publish

Nothing in this repo publishes the app yet. The plan is in [`../PLANS.md`](../PLANS.md).

1. Set `NEXT_PUBLIC_API_URL` to the public address of the API. The build keeps this value, so build again if you change it.
2. Start the API with `ALLOWED_ORIGINS=https://fpl.aamirbay.me`. Without it, the browser refuses the answers of the API.
3. Put a limit on the number of requests. Each visit to the Squad tab runs the solver and writes to the database.
4. Run `bun run build`, then `bun run start`.

Set `SITE_URL` or `CHESS_URL` before the build only if the address of the portfolio or the chess site changes.

## Check your change

```bash
bunx tsc --noEmit && bun run lint && bun run build
```
