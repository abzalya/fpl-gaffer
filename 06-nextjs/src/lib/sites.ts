// Addresses of my other sites. Read on the server when the page is built, so a client component gets them as props.
// In a production build an address that is not set is undefined, and its word is shown without a link.

function address(value: string | undefined, development: string): string | undefined {
  if (value) return value.replace(/\/+$/, "");
  return process.env.NODE_ENV === "development" ? development : undefined;
}

export const SITES = {
  portfolio: address(process.env.SITE_URL, "http://localhost:3000"),
  chess: address(process.env.CHESS_URL, "http://localhost:3001"),
};
export type SiteAddresses = typeof SITES;
