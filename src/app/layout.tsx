import type { Metadata } from "next";
import localFont from "next/font/local";
import { SiteHeader } from "@/components/find-you/site-header";
import "./globals.css";

const notoSans = localFont({
  src: "../components/find-you/fonts/noto-sans-kr.woff2",
  weight: "100 900",
  display: "swap",
  preload: false,
  variable: "--font-find-you",
  adjustFontFallback: false,
});

export const metadata: Metadata = {
  title: { default: "Find you | 분실물 찾기", template: "%s | Find you" },
  description: "동네에서 잃어버린 물건을 찾고, 분실물과 습득물을 등록하세요.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="ko" className={`h-full antialiased ${notoSans.variable}`}>
      <body className="min-h-full">
        <SiteHeader />
        {children}
      </body>
    </html>
  );
}
