import { Shirt } from "@/components/identity/Shirt";
import { PlayerResponse } from "@/lib/api";
import { kitOf } from "@/lib/kits";
import { points, show } from "@/lib/squad";

type Props = {
  player: PlayerResponse;
  week: number;
  captain?: boolean;
  notes?: string[];      // more facts, in words, below the number
  pressed: boolean;
  onClick: () => void;
};

function Label({ player, week, captain, notes = [] }: Props) {
  return (
    <>
      <span>{player.name}{captain && " (c)"}</span>
      <b>{show(points(player, week))}</b>
      {notes.map(note => <small key={note}>{note}</small>)}
    </>
  );
}

export function PitchPlayer(props: Props) {
  return (
    <button type="button" className="player" aria-pressed={props.pressed} onClick={props.onClick}>
      <Shirt kit={kitOf(props.player.club_short, props.player.position)}/>
      <span className="label"><Label {...props}/></span>
    </button>
  );
}

export function BenchPlayer(props: Props) {
  return (
    <button type="button" aria-pressed={props.pressed} onClick={props.onClick}><Label {...props}/></button>
  );
}
