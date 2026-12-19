import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Andaaz Se — Agentic Winter Heirloom Recipe Compiler on AWS",
  description:
    "Turns your Dadi's 'thoda sa ghee' winter cooking videos into frame-calibrated recipes, visual checkpoints, and a hands-free AWS voice companion.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link
          rel="preconnect"
          href="https://fonts.gstatic.com"
          crossOrigin="anonymous"
        />
        <link
          href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600;9..144,700&family=JetBrains+Mono:wght@400;600&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap"
          rel="stylesheet"
        />
      </head>
      <body className="font-sans antialiased min-h-screen selection:bg-saffron-400/30">
        {children}
      </body>
    </html>
  );
}
