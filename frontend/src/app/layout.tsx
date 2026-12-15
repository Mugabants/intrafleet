import "./globals.css";
import type { Metadata } from "next";
import { Barlow_Condensed, IBM_Plex_Mono, IBM_Plex_Sans, Manrope } from "next/font/google";
import Providers from "./providers";
import { THEME_BOOT_SCRIPT } from "@/lib/ops/theme";

const sans = IBM_Plex_Sans({ subsets: ["latin"], weight: ["400", "500", "600"], variable: "--font-sans" });
const brand = Barlow_Condensed({ subsets: ["latin"], weight: ["600", "700"], variable: "--font-brand" });
const ops = Manrope({ subsets: ["latin"], weight: ["400", "500", "600", "700"], variable: "--font-ops" });
const mono = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-mono" });

export const metadata: Metadata = {
  title: "Intrafleet Tech · Fleet telematics and transport ERP",
  description: "Live positions, speed and ignition for every vehicle in your fleet, from the GPS units you already run.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning className={`${sans.variable} ${mono.variable} ${brand.variable} ${ops.variable}`}>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOT_SCRIPT }} />
      </head>
      <body className="font-sans antialiased">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
