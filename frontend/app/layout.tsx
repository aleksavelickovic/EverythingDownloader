import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Everything Downloader",
  description:
    "Paste a social-media link and get the original media file — no watermark, no login.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className="antialiased">{children}</body>
    </html>
  );
}
