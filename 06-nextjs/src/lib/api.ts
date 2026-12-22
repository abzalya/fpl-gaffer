// API Fetches & Logic
// Version: 1.0.0

const API_URL = process.env.NEXT_PUBLIC_API_URL;

// Defining Types of API responses (similar to contracts in 05-api)
export type GameweekResponse = {
    gameweek_id: number;
    name: string;
    deadline: string;
    is_next: boolean;
};

export type FixtureResponse = {
    horizon: number;
    is_home: boolean | null;
    opponent: string;
    difficulty: number | null;
};

export type PlayerResponse = {
    opta_code: number;
    name: string;
    club: string;
    club_short: string;
    position: string;
    price: number;
    status: string | null;
    predicted_pts_h1: number | null;
    predicted_pts_h2: number | null;
    predicted_pts_h3: number | null;
    fixtures: FixtureResponse[];
};

export type PointsResponse = {
    gw: number;
    pts: number;
};

export type SquadResponse = {
    club: string;
    name: string;
    price: number;
    position: string;
    opta_code: number;
    is_captain: boolean;
    is_starter: boolean;
    expected_pts: PointsResponse[];
};

export type TransferResponse = {
    club: string;
    name: string;
    price: number;
    position: string;
    opta_code: number;    
};

export type OptimizeResponse = {
    status: string;
    horizon: number;
    solve_time_ms: number;
    error_message: string | null;
    squad: { squad: SquadResponse[] };
    transfers_in: { transfers: TransferResponse[] } | null;
    transfers_out: { transfers: TransferResponse[] } | null;
};

export type SquadRequest= {
    opta_code: number;
    locked: boolean;
};

export type ChipsRequest = {
    wildcard: boolean;
    free_hit: boolean;
    bench_boost: boolean;
    triple_captain: boolean;
};

export type OptimizeRequest = {
    existing_squad: SquadRequest[] | null;
    chips: ChipsRequest;
    bank: number;
    free_transfers: number;
    horizon: number;
};

// Turns a failed response into an Error carrying the API's own explanation
async function toError(response: Response): Promise<Error> {
    const body: unknown = await response.json().catch(() => null);
    const detail = body && typeof body === "object" && "detail" in body ? body.detail : null;
    if (typeof detail === "string" && detail) return new Error(detail);
    if (Array.isArray(detail)) {
        const messages = detail.flatMap((d: unknown) =>
            d && typeof d === "object" && "msg" in d && typeof d.msg === "string"
                ? [d.msg.replace(/^Value error, /, "")]
                : []
        );
        if (messages.length > 0) return new Error(messages.join("; "));
    }
    return new Error(`The server answered ${response.status}.`);
}

async function request(path: string, init?: RequestInit): Promise<Response> {
    let response: Response;
    try {
        response = await fetch(`${API_URL}${path}`, init);
    } catch {
        throw new Error("Cannot reach the server. Check that the API is running.");
    }
    if (!response.ok) throw await toError(response);
    return response;
}

export async function getPlayers(): Promise<PlayerResponse[]> {
    const response = await request("/players");
    const data: PlayerResponse[] = await response.json();
    return data.map(p => ({ ...p, price: Number(p.price) }));
}
export async function getNextGameweek(): Promise<GameweekResponse> {
    const response = await request("/gameweek/next");
    return response.json();
}
export async function postOptimize(req: OptimizeRequest): Promise<OptimizeResponse> {
    const response = await request("/optimize", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(req),
    });
    const data: OptimizeResponse = await response.json();
    // coerce string numbers from API to numbers
    if (data.squad?.squad) {
        data.squad.squad = data.squad.squad.map(p => ({
            ...p,
            price: Number(p.price),
            expected_pts: p.expected_pts.map(ep => ({ ...ep, pts: Number(ep.pts) })),
        }));
    }
    if (data.transfers_in?.transfers) {
        data.transfers_in.transfers = data.transfers_in.transfers.map(t => ({ ...t, price: Number(t.price) }));
    }
    if (data.transfers_out?.transfers) {
        data.transfers_out.transfers = data.transfers_out.transfers.map(t => ({ ...t, price: Number(t.price) }));
    }
    return data;
}
