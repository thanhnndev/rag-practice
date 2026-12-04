import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600", "700"],
  display: "swap",
});

const jetBrainsMono = JetBrains_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Luật Giáo dục AI — Tra cứu văn bản pháp luật giáo dục Việt Nam",
  description:
    "Trợ lý tra cứu văn bản quy phạm pháp luật về giáo dục tại Việt Nam (GraphRAG). Trích dẫn nguồn từ dữ liệu đã ingest — không thay cho tư vấn pháp lý.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="vi" suppressHydrationWarning>
      <body
        className={`${inter.variable} ${inter.className} ${jetBrainsMono.variable} min-w-0 overflow-x-hidden font-sans antialiased`}
      >
        {children}
      </body>
    </html>
  );
}
