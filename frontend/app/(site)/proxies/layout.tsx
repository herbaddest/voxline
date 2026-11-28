import type { Metadata } from "next";
import { JsonLd } from "@/components/json-ld";
import { serverGet } from "@/lib/server-api";
import { countriesPhrase } from "@/lib/seo-data";
import { breadcrumbs, pageMeta } from "@/lib/site";
import type { Page, ProxyProduct } from "@/lib/types";

export async function generateMetadata(): Promise<Metadata> {
  const cheapest = await serverGet<Page<ProxyProduct>>("/api/proxies?in_stock=true&sort=price_asc&page_size=1");
  const countries = await countriesPhrase("/api/proxies/countries");
  const from = cheapest?.items[0] ? ` From $${(cheapest.items[0].price_usd / 100).toFixed(2)}.` : "";
  return pageMeta({
    title: "Buy proxies: residential, ISP, mobile and datacenter",
    description: `Dedicated and rotating proxies${countries ? ` in ${countries}` : ""}. HTTP, HTTPS and SOCKS5, IPv4 and IPv6.${from} Pay with credits by card or M-Pesa.`,
    path: "/proxies",
  });
}

export default function ProxiesLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <JsonLd data={breadcrumbs([["Home", "/"], ["Proxies", "/proxies"]])} />
      {children}
    </>
  );
}
