import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Network Asset Mapper",
  description: "Scan a local subnet and map discovered assets.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
