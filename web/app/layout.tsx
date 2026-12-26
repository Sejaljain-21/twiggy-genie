import type { Metadata, Viewport } from "next";
import { Anek_Devanagari, Anek_Latin, Martian_Mono } from "next/font/google";
import "./globals.css";

const latin = Anek_Latin({
  subsets: ["latin"],
  axes: ["wdth"],
  variable: "--font-latin",
});
const devanagari = Anek_Devanagari({
  subsets: ["devanagari"],
  axes: ["wdth"],
  variable: "--font-devanagari",
  preload: false,
});
const ticket = Martian_Mono({
  subsets: ["latin"],
  axes: ["wdth"],
  variable: "--font-ticket",
  // It has no rupee sign. Without a stand-in here, that comes from Anek Latin.
  adjustFontFallback: false,
});

export const metadata: Metadata = {
  title: { default: "Twiggy Genie", template: "%s | Twiggy Genie" },
  description:
    "Order food by saying what you want, here or from Claude, Cursor and other assistants. Nothing is ordered until you say yes.",
};

export const viewport: Viewport = {
  viewportFit: "cover",
  // Shrink the page when the keyboard opens, so the message box stays visible.
  interactiveWidget: "resizes-content",
  colorScheme: "light dark",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#dde1e4" },
    { media: "(prefers-color-scheme: dark)", color: "#15191c" },
  ],
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${latin.variable} ${devanagari.variable} ${ticket.variable}`}
    >
      <body>{children}</body>
    </html>
  );
}
