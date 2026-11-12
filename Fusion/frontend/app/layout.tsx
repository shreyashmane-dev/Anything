import type { Metadata } from "next";
import { Rajdhani, JetBrains_Mono } from "next/font/google";
import "./tailwind.css";
import "./globals.css";
import { ThemeProvider } from "@/lib/ThemeContext";
import ServiceWorkerRegister from "@/components/ServiceWorkerRegister";
import { ToastProvider } from "@/components/ui/Toast";

const rajdhani = Rajdhani({
  subsets: ["latin"],
  weight: ["500", "600", "700"],
  variable: "--font-display",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "600", "700"],
  variable: "--font-mono",
});

export const metadata: Metadata = {
  title: "FUSION — 3D Anime Mecha Autonomous AI",
  description: "Crimson & Electric-Blue 3D holographic multi-agent AI operating cockpit.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className={`${rajdhani.variable} ${jetbrainsMono.variable}`} suppressHydrationWarning>
      <body className="antialiased overflow-hidden font-sans bg-[#05060b] text-[#f4f7ff]">
        <ThemeProvider>
          <ToastProvider>
            <ServiceWorkerRegister />
            {children}
          </ToastProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
