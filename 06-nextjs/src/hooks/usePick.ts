"use client";

import { useEffect, useState } from "react";
import { ApiError, postOptimize, SquadResponse } from "@/lib/api";
import { inWords, MAX_BUDGET, one } from "@/lib/squad";

export type Limits = { budget: number; out: number[] };
type Picked = Limits & { squad: SquadResponse[] };

const START: Limits = { budget: MAX_BUDGET, out: [] };
const NO_CHIPS = { wildcard: false, free_hit: false, bench_boost: false, triple_captain: false };
// Quick clicks on the stepper become one request
const CLICK_PAUSE_MS = 150;

function describe(before: SquadResponse[] | undefined, after: SquadResponse[], ms: number): string {
  const time = `Picked in ${ms} ms.`;
  if (!before) return `All 15 fit the rules. ${time}`;
  const had = new Set(before.map(p => p.opta_code));
  const has = new Set(after.map(p => p.opta_code));
  const came = after.filter(p => !had.has(p.opta_code)).map(p => p.name);
  const went = before.filter(p => !has.has(p.opta_code)).map(p => p.name);
  if (came.length === 0) return `The same 15 are still the best. ${time}`;
  return `In: ${inWords(came)}. Out: ${inWords(went)}. ${time}`;
}

// The best new squad within the limits. A change that cannot be solved leaves everything as it was.
export function usePick() {
  const [picked, setPicked] = useState<Picked | null>(null);
  const [wanted, setWanted] = useState<Limits | null>(START); // the change that is being solved
  const [note, setNote] = useState("");

  useEffect(() => {
    if (!wanted) return;
    const aborter = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const answer = await postOptimize({
          existing_squad: null, chips: NO_CHIPS, bank: 0, free_transfers: 0, horizon: 3,
          budget: wanted.budget, excluded_players: wanted.out,
        }, aborter.signal);
        if (aborter.signal.aborted) return;
        const squad = answer.squad.squad;
        setNote(describe(picked?.squad, squad, answer.solve_time_ms));
        setPicked({ ...wanted, squad });
      } catch (e) {
        if (aborter.signal.aborted) return;
        const impossible = e instanceof ApiError && e.status === 422;
        const reason = e instanceof Error ? e.message : "The squad could not be picked.";
        setNote(impossible ? "No legal squad is left with that change, so nothing moved."
          : picked ? `${reason} Nothing moved.` : reason);
      }
      setWanted(null);
    }, CLICK_PAUSE_MS);
    return () => {
      clearTimeout(timer);
      aborter.abort();
    };
  }, [wanted, picked]);

  const limits = wanted ?? picked ?? START;

  function changeBudget(step: number) {
    const budget = limits.budget + step;
    if (budget > MAX_BUDGET) setNote(`The rules stop at ${one(MAX_BUDGET)}m.`);
    else setWanted({ ...limits, budget });
  }

  return {
    picked,
    picking: wanted !== null,
    budget: limits.budget,
    note,
    changeBudget,
    leaveOut: (code: number) => setWanted({ ...limits, out: [...limits.out, code] }),
    bringBack: (code: number) => setWanted({ ...limits, out: limits.out.filter(c => c !== code) }),
    pickAgain: () => setWanted(limits),
  };
}
