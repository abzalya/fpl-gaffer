// Function to join the optimize response with the cached players information. 
import { PlayerResponse, SquadResponse } from "@/lib/api";

// The optimiser's fields always win. The rest comes from the player list, which may not have the player.
export type EnrichedPlayer = SquadResponse
    & Pick<PlayerResponse, "club_short" | "status" | "fixtures">
    & Partial<Pick<PlayerResponse, "predicted_pts_h1" | "predicted_pts_h2" | "predicted_pts_h3">>;

export function enrichSquad(squad: SquadResponse[], players: PlayerResponse[]): EnrichedPlayer[] {
    const playerMap = new Map(players.map(p => [p.opta_code, p]));
    return squad.map(s => {
        const info = playerMap.get(s.opta_code);
        return {
            ...info,
            ...s,
            club_short: info?.club_short ?? "",
            status: info?.status ?? null,
            fixtures: info?.fixtures ?? [],
        };
    });
}
