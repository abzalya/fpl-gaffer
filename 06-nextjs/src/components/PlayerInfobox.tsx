import { CSSProperties, Ref } from "react";
import { Shirt } from "@/components/identity/Shirt";
import { PlayerResponse } from "@/lib/api";
import { kitOf } from "@/lib/kits";
import { AVAILABILITY, one, perMillion, plays, points, POSITION_NAMES, show, WEEKS } from "@/lib/squad";

const MOST = 10; // points at a full bar

function ordinal(n: number): string {
  const last = n % 100 >= 11 && n % 100 <= 13 ? 0 : n % 10;
  return n + (["th", "st", "nd", "rd"][last] ?? "th");
}

function valueInWords(player: PlayerResponse, players: PlayerResponse[]): string {
  const value = perMillion(player);
  if (value === null) return "No forecast";
  const peers = players.filter(p => p.position === player.position && perMillion(p) !== null);
  const rank = 1 + peers.filter(p => (perMillion(p) ?? 0) > value).length;
  return `${value.toFixed(2)} points per million, ${ordinal(rank)} of ${peers.length}`;
}

// The title takes the focus when a table opens the box
export function PlayerInfobox({ player, players, week, role, action, titleRef }: {
  player: PlayerResponse;
  players: PlayerResponse[];
  week: number | null;                       // the gameweek on the pitch
  role: string;
  action?: { label: string; onClick: () => void };
  titleRef?: Ref<HTMLDivElement>;
}) {
  return (
    <aside className="infobox" aria-label="Selected player">
      <div className="infobox-title" ref={titleRef} tabIndex={-1}>{player.name}</div>
      <div className="infobox-picture"><Shirt kit={kitOf(player.club_short, player.position)} width={104}/></div>
      <table>
        <tbody>
          <tr><th scope="row">Position</th><td>{POSITION_NAMES[player.position]}</td></tr>
          <tr><th scope="row">Club</th><td>{player.club}</td></tr>
          <tr><th scope="row">Cost</th><td>{one(player.price)}m</td></tr>
          {player.status && AVAILABILITY[player.status] && (
            <tr><th scope="row">Availability</th><td>{AVAILABILITY[player.status]}</td></tr>
          )}
          {WEEKS.map((name, w) => {
            const value = points(player, w);
            return (
              <tr key={name}>
                <th scope="row">{name}</th>
                <td>
                  <span className={w === week ? "bar on" : "bar"}
                    style={{ "--v": `${Math.min(100, (value ?? 0) / MOST * 100)}%` } as CSSProperties}>
                    {show(value)}
                  </span>
                </td>
              </tr>
            );
          })}
          <tr><th scope="row">Plays</th><td>{[0, 1, 2].map(w => plays(player, w)).join(", ")}</td></tr>
          <tr><th scope="row">Value</th><td>{valueInWords(player, players)}</td></tr>
          <tr><th scope="row">In the squad</th><td>{role}</td></tr>
        </tbody>
      </table>
      {action && (
        <div className="infobox-action">
          <button type="button" className="button" onClick={action.onClick}>{action.label}</button>
        </div>
      )}
    </aside>
  );
}
