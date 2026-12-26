import type { Metadata } from "next";
import "./globals.css";
import "./extra.css";

export const metadata: Metadata = {
  title: "FPL Gaffer, Abzal Amirbay",
  description: "Forecasts Fantasy Premier League points and picks a 15 player squad under budget.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-GB">
      <body className="wiki">{children}</body>
    </html>
  );
}
