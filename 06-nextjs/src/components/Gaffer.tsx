"use client";

import { useCallback, useMemo, useRef, useState } from "react";
import { Tabs } from "@/components/identity/Tabs";
import { MyTeam } from "@/components/my-team/MyTeam";
import { SquadTab } from "@/components/SquadTab";
import { useGameData } from "@/hooks/useGameData";
import { usePick } from "@/hooks/usePick";
import { bestEleven, withSquad } from "@/lib/squad";

type Tab = "squad" | "team";

const TABS: { id: Tab; label: string }[] = [
  { id: "squad", label: "Squad" },
  { id: "team", label: "My team" },
];

function longDate(date: string): string {
  return new Date(date).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
}

export function Gaffer() {
  const [tab, setTab] = useState<Tab>("squad");
  const [week, setWeek] = useState(0);
  const [chosen, setChosen] = useState<number | null>(null); // the player in the infobox. null: the captain
  const infobox = useRef<HTMLDivElement>(null);
  const data = useGameData();
  const pick = usePick();

  const loaded = data.players.status === "ready" ? data.players.data : null;
  const picked = pick.picked;
  const players = useMemo(() => (loaded ? withSquad(loaded, picked?.squad ?? []) : []), [loaded, picked]);
  const squad = useMemo(() => {
    const codes = new Set(picked?.squad.map(p => p.opta_code));
    return players.filter(p => codes.has(p.opta_code));
  }, [players, picked]);
  const eleven = useMemo(() => bestEleven(squad, week), [squad, week]);
  const selected = players.find(p => p.opta_code === (chosen ?? eleven?.captain.opta_code)) ?? null;

  // A name in a table can be far from the infobox, so the page and the focus go there
  const select = useCallback((code: number, fromTable = false) => {
    setChosen(code);
    if (!fromTable) return;
    setTab("squad");
    requestAnimationFrame(() => {
      infobox.current?.parentElement?.scrollIntoView({ block: "nearest" });
      infobox.current?.focus({ preventScroll: true });
    });
  }, []);

  const forecast = data.forecast.status === "ready" ? data.forecast.data : null;
  const firstPickFailed = !pick.picked && !pick.picking;
  const error = data.players.status === "error" ? data.players.message : firstPickFailed ? pick.note : null;

  function retry() {
    data.reload();
    if (firstPickFailed) pick.pickAgain();
  }

  return (
    <>
      <Tabs tabs={TABS} open={tab} onOpen={setTab}/>
      <main className="panel">
        <section hidden={tab !== "squad"}>
          <SquadTab players={players} squad={squad} eleven={eleven} pick={pick} week={week} onWeek={setWeek}
            selected={selected} onSelect={select} infoboxRef={infobox} gameweek={forecast?.gameweek_id ?? null}
            forecastDate={forecast && longDate(forecast.made_at)} error={error} onRetry={retry}/>
        </section>
        <section hidden={tab !== "team"}><MyTeam data={data}/></section>
      </main>
    </>
  );
}
