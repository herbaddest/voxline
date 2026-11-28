import type { Metadata } from "next";
import { privatePage } from "@/lib/site";

export const metadata: Metadata = privatePage("Checkout");

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
