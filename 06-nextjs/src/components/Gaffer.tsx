"use client";

import { useState } from "react";
import { Tabs } from "@/components/identity/Tabs";
import { MyTeam } from "@/components/my-team/MyTeam";
import { useGameData } from "@/hooks/useGameData";

type Tab = "team";

const TABS: { id: Tab; label: string }[] = [
  { id: "team", label: "My team" },
];

export function Gaffer() {
  const [tab, setTab] = useState<Tab>("team");
  const data = useGameData();

  return (
    <>
      <Tabs tabs={TABS} open={tab} onOpen={setTab}/>
      <main className="panel">
        <section hidden={tab !== "team"}><MyTeam data={data}/></section>
      </main>
    </>
  );
}
