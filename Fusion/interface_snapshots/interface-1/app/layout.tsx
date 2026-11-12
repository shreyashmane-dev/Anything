import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "FUSION — Personal AI Assistant",
  description: "Intelligent, local-first multi-agent AI assistant with holographic interface.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="bg-[#05070c] text-slate-100 antialiased overflow-hidden font-sans">
        {children}
      </body>
    </html>
  );
}
