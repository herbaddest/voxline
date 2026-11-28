import type { Metadata } from "next";
import { privatePage } from "@/lib/site";

export const metadata: Metadata = privatePage("Dashboard");

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return children;
}
