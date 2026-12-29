// Addresses of my other sites. Read on the server when the page is built, so a client component gets them as props.

function address(value: string | undefined, development: string, published: string): string {
  if (value) return value.replace(/\/+$/, "");
  return process.env.NODE_ENV === "development" ? development : published;
}

export const SITES = {
  portfolio: address(process.env.SITE_URL, "http://localhost:3000", "https://aamirbay.me"),
  chess: address(process.env.CHESS_URL, "http://localhost:3001", "https://chess.aamirbay.me"),
};
export type SiteAddresses = typeof SITES;
