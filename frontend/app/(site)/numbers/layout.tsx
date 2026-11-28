import type { Metadata } from "next";
import { countriesPhrase } from "@/lib/seo-data";
import { pageMeta } from "@/lib/site";

export async function generateMetadata(): Promise<Metadata> {
  const countries = await countriesPhrase("/api/countries?with_stock=true");
  return pageMeta({
    title: "Virtual numbers for SMS verification",
    description:
      `Buy a virtual phone number to receive SMS verification codes for WhatsApp, Telegram and more.` +
      `${countries ? ` Numbers in ${countries}.` : ""} Code by SMS or voice call, refunded automatically if no code arrives.`,
    path: "/numbers",
  });
}

// Breadcrumb data lives on the service pages (Home › Virtual numbers › WhatsApp); this layout wraps them too.
export default function NumbersLayout({ children }: { children: React.ReactNode }) {
  return children;
}
