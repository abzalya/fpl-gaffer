"use client";

import { useMemo, useState } from "react";
import { Toggle } from "@/components/identity/Controls";
import { Column, SortableTable } from "@/components/identity/SortableTable";
import { PlayerResponse } from "@/lib/api";
import { one, perMillion, POSITIONS, POSITION_NAMES, threeWeeks } from "@/lib/squad";

const FILTERS = [
  { value: "all", label: "All" },
  ...POSITIONS.map(value => ({ value, label: `${POSITION_NAMES[value]}s` })),
];

const noForecast = (p: PlayerResponse) => threeWeeks(p) === null;

export function PlayersTab({ players, squad, out, selected, onSelect, forecastDate, error, onRetry }: {
  players: PlayerResponse[];
  squad: PlayerResponse[];
  out: number[];
  selected: PlayerResponse | null;
  onSelect: (code: number, fromTable?: boolean) => void;
  forecastDate: string | null;
  error: string | null;
  onRetry: () => void;
}) {
  const [position, setPosition] = useState("all");

  const rows = useMemo(
    () => players.filter(p => position === "all" || p.position === position), [players, position]);

  const columns = useMemo<Column<PlayerResponse>[]>(() => {
    const picked = new Set(squad.map(p => p.opta_code));
    const place = (p: PlayerResponse) =>
      picked.has(p.opta_code) ? "Picked" : out.includes(p.opta_code) ? "Left out by you" : "";
    const top = Math.max(1, ...players.map(p => threeWeeks(p) ?? 0));
    return [
      {
        key: "name", label: "Player", value: p => p.name,
        cell: p => <button type="button" className="link" onClick={() => onSelect(p.opta_code, true)}>{p.name}</button>,
      },
      { key: "position", label: "Position", value: p => POSITIONS.indexOf(p.position), cell: p => POSITION_NAMES[p.position] },
      { key: "club", label: "Club", value: p => p.club },
      { key: "cost", label: "Cost", num: true, value: p => p.price, cell: p => one(p.price) },
      {
        key: "weeks", label: "Three weeks", num: true, value: threeWeeks,
        cell: p => noForecast(p) ? "no forecast" : one(threeWeeks(p) ?? 0), shade: p => (threeWeeks(p) ?? 0) / top,
      },
      { key: "value", label: "Per million", num: true, value: perMillion, cell: p => perMillion(p)?.toFixed(2) },
      { key: "squad", label: "Squad", value: p => place(p) || null, cell: place },
    ];
  }, [players, squad, out, onSelect]);

  return (
    <>
      <h1>All players</h1>
      {error ? (
        <>
          <div className="status" aria-live="polite"><b>No players to show</b><span>{error}</span></div>
          <div className="button-row"><button type="button" className="button" onClick={onRetry}>Try again</button></div>
        </>
      ) : (
        <>
          <p>
            {rows.length} {position === "all" ? "players" : `${POSITION_NAMES[position].toLowerCase()}s`}. Click a heading
            to sort, or a name to read about the player.
          </p>
          <div className="button-row above-pitch">
            <Toggle label="Position" options={FILTERS} value={position} onChange={setPosition}/>
          </div>
          <p className="note">
            Three weeks is the forecast for the next three gameweeks together. A darker cell means more points. Cost is in
            millions.{forecastDate && ` The forecast is from ${forecastDate}.`}
          </p>
          <SortableTable label="All players" columns={columns} rows={rows} rowKey={p => p.opta_code}
            initial={{ key: "weeks", up: false }} isMarked={p => p.opta_code === selected?.opta_code} minWidth={700}/>
        </>
      )}
    </>
  );
}
