import type { Metadata } from "next";
import { JsonLd } from "@/components/json-ld";
import { serverGet } from "@/lib/server-api";
import { countriesPhrase } from "@/lib/seo-data";
import { breadcrumbs, pageMeta } from "@/lib/site";
import type { Page, RDPPlan } from "@/lib/types";

export async function generateMetadata(): Promise<Metadata> {
  const cheapest = await serverGet<Page<RDPPlan>>("/api/rdps?in_stock=true&sort=price_asc&page_size=1");
  const countries = await countriesPhrase("/api/rdps/countries");
  const from = cheapest?.items[0] ? ` From $${(cheapest.items[0].price_usd / 100).toFixed(2)}.` : "";
  return pageMeta({
    title: "Buy RDP servers: Windows and Linux",
    description: `Windows and Linux remote desktop (RDP) servers with dedicated CPU, RAM and storage${countries ? ` in ${countries}` : ""}.${from} Login details delivered privately to your account. Pay with credits by card or M-Pesa.`,
    path: "/rdps",
  });
}

export default function RdpsLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <JsonLd data={breadcrumbs([["Home", "/"], ["RDP servers", "/rdps"]])} />
      {children}
    </>
  );
}
