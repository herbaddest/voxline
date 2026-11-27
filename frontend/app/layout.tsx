import type { Metadata, Viewport } from "next";
import { GeistMono } from "geist/font/mono";
import { GeistSans } from "geist/font/sans";
import { NavigationTracker } from "@/components/back-button";
import { AuthProvider } from "@/lib/auth";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Voxline — Virtual numbers, proxies and RDP servers", template: "%s · Voxline" },
  description: "Virtual numbers, proxies and RDP servers. Pay with prepaid credits and track every order until it is ready.",
};

export const viewport: Viewport = { themeColor: "#F7F6F2", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${GeistSans.variable} ${GeistMono.variable}`}>
      <body className="flex min-h-screen flex-col font-sans">
        <AuthProvider>
          <NavigationTracker />
          {children}
        </AuthProvider>
      </body>
    </html>
  );
}
