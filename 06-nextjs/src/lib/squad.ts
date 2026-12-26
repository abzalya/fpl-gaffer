// Facts about players and squads that every tab shows. Each number comes from here,
// so the pitch, the infobox and the tables cannot disagree.
import type { FixtureResponse, PlayerResponse, SquadResponse } from "@/lib/api";

export const WEEKS = ["This week", "Next week", "Week after"] as const;
export const POSITIONS = ["GKP", "DEF", "MID", "FWD"];
export const POSITION_NAMES: Record<string, string> = {
  GKP: "Goalkeeper", DEF: "Defender", MID: "Midfielder", FWD: "Forward",
};
export const AVAILABILITY: Record<string, string> = {
  d: "Doubtful", i: "Injured", s: "Suspended", u: "Unavailable", n: "Unavailable",
};

// A doubtful player and an unknown status count as available
export function cannotPlay(p: PlayerResponse): boolean {
  return p.status !== null && p.status !== "d" && p.status in AVAILABILITY;
}

// The rules of the game. The solver has its own copy in 04-optimizer/config.yaml.
export const MAX_BUDGET = 100;
export const PER_CLUB = 3;
export const SQUAD_COUNTS: Record<string, number> = { GKP: 2, DEF: 5, MID: 5, FWD: 3 };

export const one = (n: number) => n.toFixed(1);
const tenths = (n: number) => Math.round(n * 10) / 10;

function raw(p: PlayerResponse, week: number): number | null {
  return [p.predicted_pts_h1, p.predicted_pts_h2, p.predicted_pts_h3][week] ?? null;
}

// Forecast points, rounded once, so that the numbers on the page add up. null: no forecast
export function points(p: PlayerResponse, week: number): number | null {
  const value = raw(p, week);
  return value === null ? null : tenths(value);
}

export function threeWeeks(p: PlayerResponse): number | null {
  const all = [0, 1, 2].map(w => points(p, w));
  return all.some(v => v === null) ? null : tenths(all.reduce<number>((sum, v) => sum + (v ?? 0), 0));
}

export function perMillion(p: PlayerResponse): number | null {
  const total = threeWeeks(p);
  return total === null ? null : total / p.price;
}

export function cost(players: { price: number }[]): number {
  return tenths(players.reduce((sum, p) => sum + p.price, 0));
}

export function show(value: number | null): string {
  return value === null ? "none" : one(value);
}

function oneFixture(f: FixtureResponse, difficulty: boolean): string {
  const place = f.is_home === null ? "" : f.is_home ? " (H)" : " (A)";
  return f.opponent + place + (difficulty && f.difficulty !== null ? ` ${f.difficulty}` : "");
}

// "MIL (H)", "MIL (H) and NOR (A)" for two matches, or "no match"
export function plays(p: { fixtures: FixtureResponse[] }, week: number, difficulty = false): string {
  const matches = p.fixtures.filter(f => f.horizon === week + 1);
  return matches.map(f => oneFixture(f, difficulty)).join(" and ") || "no match";
}

// The solver's answer is newer than the player list, which the API keeps for five minutes
export function withSquad(players: PlayerResponse[], squad: SquadResponse[]): PlayerResponse[] {
  const fresh = new Map(squad.map(s => [s.opta_code, s]));
  const merge = (p: PlayerResponse, s: SquadResponse): PlayerResponse => ({
    ...p,
    price: s.price,
    predicted_pts_h1: s.expected_pts[0]?.pts ?? p.predicted_pts_h1,
    predicted_pts_h2: s.expected_pts[1]?.pts ?? p.predicted_pts_h2,
    predicted_pts_h3: s.expected_pts[2]?.pts ?? p.predicted_pts_h3,
  });
  const known = new Set(players.map(p => p.opta_code));
  const missing = squad.filter(s => !known.has(s.opta_code)).map(s => merge({
    opta_code: s.opta_code, name: s.name, club: s.club, club_short: "", position: s.position, price: s.price,
    status: null, predicted_pts_h1: null, predicted_pts_h2: null, predicted_pts_h3: null, fixtures: [],
  }, s));
  return [...players.map(p => {
    const s = fresh.get(p.opta_code);
    return s ? merge(p, s) : p;
  }), ...missing];
}

export type Eleven = {
  rows: PlayerResponse[][];   // goalkeeper, defenders, midfielders, forwards
  bench: PlayerResponse[];    // goalkeeper first
  captain: PlayerResponse;
  shape: string;              // "3-4-3"
  points: number;             // the captain counts twice
};

// The legal eleven with the most forecast points in one gameweek. Same rule as best_eleven()
// in 03-ml/evaluation/season.py. null if the players cannot make one.
export function bestEleven(squad: PlayerResponse[], week: number): Eleven | null {
  const value = (p: PlayerResponse) => raw(p, week) ?? 0;
  const byPoints = (a: PlayerResponse, b: PlayerResponse) => value(b) - value(a) || a.opta_code - b.opta_code;
  const [keepers, defenders, midfielders, forwards] =
    POSITIONS.map(pos => squad.filter(p => p.position === pos).sort(byPoints));

  let best: { rows: PlayerResponse[][]; total: number; shape: string } | null = null;
  for (let d = 3; d <= 5; d++) {
    for (let m = 2; m <= 5; m++) {
      const f = 10 - d - m;
      if (f < 1 || f > 3) continue;
      const rows = [keepers.slice(0, 1), defenders.slice(0, d), midfielders.slice(0, m), forwards.slice(0, f)];
      if (rows.flat().length !== 11) continue;
      const total = rows.flat().reduce((sum, p) => sum + value(p), 0);
      if (!best || total > best.total + 1e-9) best = { rows, total, shape: `${d}-${m}-${f}` };
    }
  }
  if (!best) return null;

  const starters = best.rows.flat();
  const captain = [...starters].sort(byPoints)[0];
  const bench = squad.filter(p => !starters.includes(p))
    .sort((a, b) => Number(b.position === "GKP") - Number(a.position === "GKP") || byPoints(a, b));
  const total = starters.reduce((sum, p) => sum + (points(p, week) ?? 0), points(captain, week) ?? 0);
  return { rows: best.rows, bench, captain, shape: best.shape, points: tenths(total) };
}

export function mostFromOneClub(squad: PlayerResponse[]): { count: number; clubs: string[] } {
  const counts = new Map<string, number>();
  for (const p of squad) counts.set(p.club, (counts.get(p.club) ?? 0) + 1);
  const count = Math.max(0, ...counts.values());
  return { count, clubs: [...counts].filter(([, n]) => n === count).map(([club]) => club) };
}

export function inWords(list: string[]): string {
  return list.length < 2 ? list.join("") : `${list.slice(0, -1).join(", ")} and ${list[list.length - 1]}`;
}
