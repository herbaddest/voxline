import type { Metadata } from "next";
import { JsonLd } from "@/components/json-ld";
import { serverGet } from "@/lib/server-api";
import { SITE_NAME, absolute, breadcrumbs, pageMeta } from "@/lib/site";
import type { Money, NumberServiceDetail } from "@/lib/types";

type Props = { params: Promise<{ service: string }>; children?: React.ReactNode };

const dollars = (cents: number) => `$${(cents / 100).toFixed(2)}`;

async function load(slug: string) {
  return /^[a-z0-9-]{1,60}$/.test(slug) ? serverGet<NumberServiceDetail>(`/api/number-services/${slug}`) : null;
}

function lowest(svc: NumberServiceDetail): Money | null {
  const all = svc.countries.flatMap((c) => [c.activation, c.rental_7d, c.rental_30d]).filter((m): m is Money => !!m);
  return all.sort((a, b) => a.price_usd - b.price_usd)[0] ?? svc.from_price;
}

function countryList(svc: NumberServiceDetail) {
  const names = svc.countries.map((c) => c.country.name);
  return names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : names[0] ?? "";
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { service } = await params;
  const svc = await load(service);
  if (!svc) return { title: "Number service not found", robots: { index: false, follow: true } };
  const low = lowest(svc);
  const countries = countryList(svc);
  const title = svc.is_general ? "Virtual numbers for any service" : `${svc.name} verification numbers`;
  const what = svc.is_general ? "a virtual number that receives SMS codes from any sender" : `a virtual number to receive your ${svc.name} verification code`;
  const description =
    `Get ${what}${countries ? ` in ${countries}` : ""}.` +
    `${low ? ` From ${dollars(low.price_usd)}.` : ""} Code by SMS or voice call, one-time activation or 7/30-day rental, refunded automatically if no code arrives.`;
  return pageMeta({ title, description, path: `/numbers/${svc.slug}` });
}

export default async function ServiceLayout({ params, children }: Props) {
  const { service } = await params;
  const svc = await load(service);
  const low = svc ? lowest(svc) : null;
  return (
    <>
      {svc && (
        <>
          <JsonLd data={breadcrumbs([["Home", "/"], ["Virtual numbers", "/numbers"], [svc.name, `/numbers/${svc.slug}`]])} />
          <JsonLd
            data={{
              "@context": "https://schema.org",
              "@type": "Service",
              name: svc.is_general ? "Virtual phone numbers (any sender)" : `${svc.name} verification numbers`,
              serviceType: "Virtual phone number for SMS verification",
              provider: { "@type": "Organization", name: SITE_NAME, url: absolute("/") },
              url: absolute(`/numbers/${svc.slug}`),
              areaServed: "Worldwide",
              ...(low
                ? { offers: { "@type": "Offer", price: (low.price_usd / 100).toFixed(2), priceCurrency: "USD", availability: "https://schema.org/InStock", url: absolute(`/numbers/${svc.slug}`) } }
                : {}),
            }}
          />
        </>
      )}
      {children}
    </>
  );
}
