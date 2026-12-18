import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

const title = "星辰平台 - 瑞池传媒";

export const metadata: Metadata = {
  title,
  robots: { index: false, follow: false },
  description: "管理项目、业务 API Key，并验证独立部署的 Seedance 视频接口。",
  icons: { icon: { url: "/star-proxy.svg", type: "image/svg+xml", sizes: "any" }, apple: "/star-proxy.svg" },
  openGraph: {
    title,
    description: "项目级 API Key 与 Seedance 视频接口管理。",
    images: [{ url: "/og-console.png", width: 1200, height: 630 }],
  },
  twitter: { card: "summary_large_image", title, images: ["/og-console.png"] },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="zh-CN" suppressHydrationWarning><body className={`${geistSans.variable} ${geistMono.variable}`}>{children}</body></html>;
}
