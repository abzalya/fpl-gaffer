"use client";

import { useCallback, useMemo, useRef, useState } from "react";
import { Tabs } from "@/components/identity/Tabs";
import { MyTeam } from "@/components/my-team/MyTeam";
import { HowTab } from "@/components/HowTab";
import { PlayersTab } from "@/components/PlayersTab";
import { SquadTab } from "@/components/SquadTab";
import { useGameData } from "@/hooks/useGameData";
import { usePick } from "@/hooks/usePick";
import type { SiteAddresses } from "@/lib/sites";
import { bestEleven, withSquad } from "@/lib/squad";

type Tab = "squad" | "players" | "how" | "team";

const TABS: { id: Tab; label: string }[] = [
  { id: "squad", label: "Squad" },
  { id: "players", label: "All players" },
  { id: "how", label: "How it works" },
  { id: "team", label: "My team" },
];

const NOBODY: number[] = [];

function longDate(date: string): string {
  return new Date(date).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
}

export function Gaffer({ sites }: { sites: SiteAddresses }) {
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
  const loadError = data.players.status === "error" ? data.players.message : null;
  const forecastDate = forecast && longDate(forecast.made_at);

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
            forecastDate={forecastDate} error={loadError ?? (firstPickFailed ? pick.note : null)} onRetry={retry}/>
        </section>
        <section hidden={tab !== "players"}>
          <PlayersTab players={players} squad={squad} out={picked?.out ?? NOBODY} selected={selected} onSelect={select}
            forecastDate={forecastDate} error={loadError} onRetry={retry}/>
        </section>
        <section className="article" hidden={tab !== "how"}>
          <HowTab sites={sites} playerCount={players.length}/>
        </section>
        <section hidden={tab !== "team"}><MyTeam data={data}/></section>
      </main>
    </>
  );
}
