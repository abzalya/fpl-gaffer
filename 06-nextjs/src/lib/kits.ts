// One of the six kits and two colours for each club, by the short name that FPL uses.
// A plain shirt shows the first colour only.

export type KitName = "plain" | "stripes" | "hoops" | "halves" | "sleeves" | "sash";
export type Kit = { kit: KitName; a: string; b: string };

const KITS: Record<string, Kit> = {
  ARS: { kit: "sleeves", a: "#EF0107", b: "#FFFFFF" },
  AVL: { kit: "sleeves", a: "#670E36", b: "#95BFE5" },
  BHA: { kit: "stripes", a: "#0057B8", b: "#FFFFFF" },
  BOU: { kit: "stripes", a: "#DA291C", b: "#000000" },
  BRE: { kit: "stripes", a: "#E30613", b: "#FFFFFF" },
  BUR: { kit: "sleeves", a: "#6C1D45", b: "#99D6EA" },
  CHE: { kit: "plain", a: "#034694", b: "#FFFFFF" },
  COV: { kit: "plain", a: "#8ED1F4", b: "#0B2A4A" },
  CRY: { kit: "halves", a: "#1B458F", b: "#C4122E" },
  EVE: { kit: "plain", a: "#003399", b: "#FFFFFF" },
  FUL: { kit: "sleeves", a: "#FFFFFF", b: "#000000" },
  HUL: { kit: "stripes", a: "#F5A12D", b: "#111111" },
  IPS: { kit: "plain", a: "#0044A9", b: "#FFFFFF" },
  LEE: { kit: "sleeves", a: "#FFFFFF", b: "#FFCD00" },
  LEI: { kit: "plain", a: "#003090", b: "#FDBE11" },
  LIV: { kit: "plain", a: "#C8102E", b: "#FFFFFF" },
  MCI: { kit: "plain", a: "#6CABDD", b: "#FFFFFF" },
  MUN: { kit: "sleeves", a: "#DA291C", b: "#000000" },
  NEW: { kit: "stripes", a: "#FFFFFF", b: "#241F20" },
  NFO: { kit: "plain", a: "#DD0000", b: "#FFFFFF" },
  SOU: { kit: "stripes", a: "#D71920", b: "#FFFFFF" },
  SUN: { kit: "stripes", a: "#EB172B", b: "#FFFFFF" },
  TOT: { kit: "sleeves", a: "#FFFFFF", b: "#132257" },
  WHU: { kit: "sleeves", a: "#7A263A", b: "#1BB1E7" },
  WOL: { kit: "sleeves", a: "#FDB913", b: "#231F20" },
};

const KEEPER: Kit = { kit: "sleeves", a: "#6f7a86", b: "#202122" };
const UNKNOWN_CLUB: Kit = { kit: "plain", a: "#a9b4c2", b: "#202122" };

export function kitOf(club: string, position: string): Kit {
  return position === "GKP" ? KEEPER : KITS[club] ?? UNKNOWN_CLUB;
}
