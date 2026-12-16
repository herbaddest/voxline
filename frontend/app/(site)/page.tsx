import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Price } from "@/components/price";
import { Container } from "@/components/ui";
import { JsonLd } from "@/components/json-ld";
import { countriesPhrase } from "@/lib/seo-data";
import { hasValidSession, serverGet } from "@/lib/server-api";
import { SITE_DESCRIPTION, SITE_NAME, absolute, pageMeta } from "@/lib/site";
import type { NumberServiceSummary, Page, ProxyProduct, RDPPlan } from "@/lib/types";

export const dynamic = "force-dynamic";

export const metadata: Metadata = pageMeta({
  title: `${SITE_NAME}: Virtual Numbers, Proxies & RDP Servers`,
  description: SITE_DESCRIPTION,
  path: "/",
  absoluteTitle: true,
});

/** Common questions: shown on the page and given to search engines as FAQ structured data. */
function faqs(countries: string): [string, string][] {
  return [
    ["What is a virtual number used for?", "A virtual number receives verification codes by SMS or voice call, so you can sign up for apps like WhatsApp or Telegram without using your own SIM card. Pick a service and a country and a number is assigned straight away."],
    ["What happens if no code arrives?", "A one-time activation holds the number for a short window. If no code arrives, your credits are returned automatically. You can also cancel and get a refund while you wait."],
    ["How do I pay?", "With M-Pesa. Buy a credit pack from $5, or pay for a single order at checkout: you enter your M-Pesa number and confirm the prompt on your phone with your PIN. Prices are in US dollars and you see the exact amount in Kenyan Shillings before you pay. 1 credit is worth $1 and credits are added as soon as M-Pesa confirms the payment."],
    ["Which countries are available?", countries ? `Numbers are currently available in ${countries}. Proxies and RDP servers are listed by country on their pages.` : "Numbers, proxies and RDP servers are listed by country on their pages."],
    ["How do I get my proxy or RDP server?", "After you order, follow each step on the Progress page. When it is ready, the login details appear in your account, encrypted and visible only to you."],
  ];
}

const STEPS = [
  ["Create an account and buy credits", "Pay with M-Pesa: buy a credit pack or pay for one order directly. 1 credit = $1, added only after M-Pesa confirms the payment."],
  ["Choose a service", "Pick a number for WhatsApp, Telegram or general use, a proxy or an RDP plan, and pay with credits or M-Pesa. A number is shown straight away so you can request your code."],
  ["Track it and get access", "Each order shows its progress step by step. Once it is ready, access details appear in your account, visible only to you."],
];

type Summary = { total: number; from: { usd: number; kes: number } | null } | null;
function summary<T extends { price_usd: number; price_kes: number }>(page: Page<T> | null): Summary {
  if (!page) return null;
  const first = page.items[0];
  return { total: page.total, from: first ? { usd: first.price_usd, kes: first.price_kes } : null };
}

function numberSummary(list: NumberServiceSummary[] | null): Summary {
  if (!list) return null;
  const prices = list.filter((s) => s.countries_in_stock > 0 && s.from_price).map((s) => s.from_price!);
  const low = prices.sort((a, b) => a.price_kes - b.price_kes)[0];
  return { total: list.length, from: low ? { usd: low.price_usd, kes: low.price_kes } : null };
}

export default async function LandingPage() {
  // Signed-in customers get their dashboard instead of the public introduction.
  if (await hasValidSession()) redirect("/dashboard");

  const [numbers, proxies, rdps, numberCountries] = await Promise.all([
    serverGet<NumberServiceSummary[]>("/api/number-services"),
    serverGet<Page<ProxyProduct>>("/api/proxies?in_stock=true&sort=price_asc&page_size=1"),
    serverGet<Page<RDPPlan>>("/api/rdps?in_stock=true&sort=price_asc&page_size=1"),
    countriesPhrase("/api/countries?with_stock=true"),
  ]);
  const faq = faqs(numberCountries);

  const services: { href: string; title: string; body: string; points: string[]; cta: string; data: Summary }[] = [
    {
      href: "/numbers",
      title: "Virtual numbers",
      body: "A number in another country for account verification: for one service such as WhatsApp, or for general use.",
      points: ["One-time activation or 7 and 30-day rental", "Codes by SMS or voice call", "Pick a service and country; a number is assigned"],
      cta: "View numbers",
      data: numberSummary(numbers),
    },
    {
      href: "/proxies",
      title: "Proxies",
      body: "Dedicated and rotating proxies by country for browsing, testing and automation.",
      points: ["HTTP, HTTPS and SOCKS5", "Datacenter, ISP, residential and mobile IPs", "Login visible only to you"],
      cta: "View proxies",
      data: summary(proxies),
    },
    {
      href: "/rdps",
      title: "RDP servers",
      body: "Windows and Linux remote desktops with dedicated resources, ready to connect to.",
      points: ["Set CPU, RAM and storage per plan", "Several locations", "Login encrypted and private"],
      cta: "View RDP plans",
      data: summary(rdps),
    },
  ];

  return (
    <Container className="py-10 sm:py-14">
      <JsonLd
        data={[
          { "@context": "https://schema.org", "@type": "Organization", name: SITE_NAME, url: absolute("/"), logo: absolute("/apple-icon.png") },
          { "@context": "https://schema.org", "@type": "WebSite", name: SITE_NAME, url: absolute("/") },
          {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            mainEntity: faq.map(([q, a]) => ({ "@type": "Question", name: q, acceptedAnswer: { "@type": "Answer", text: a } })),
          },
        ]}
      />
      <section className="max-w-2xl">
        <h1 className="text-2xl font-semibold tracking-tight sm:text-[28px]">Virtual numbers, proxies and RDP servers.</h1>
        <p className="mt-3 text-[15px] leading-relaxed text-muted">
          Buy credits once, pay for what you need with them, and follow each order until it is ready. Prices are in USD credits; you pay by
          M-Pesa in Kenyan Shillings.
        </p>
      </section>

      <section className="mt-10 grid gap-px overflow-hidden rounded-md border border-line bg-line md:grid-cols-3" aria-label="Services">
        {services.map((s) => (
          <Link key={s.href} href={s.href} className="group flex flex-col bg-panel p-5 hover:bg-[#fbfaf8]">
            <h2 className="font-medium">{s.title}</h2>
            <p className="mt-1 text-[13px] leading-relaxed text-muted">{s.body}</p>
            <ul className="mt-3 flex-1 space-y-1 text-[13px]">
              {s.points.map((p) => (
                <li key={p} className="flex gap-2">
                  <span className="mt-[7px] h-1 w-1 shrink-0 rounded-full bg-accent" aria-hidden />
                  {p}
                </li>
              ))}
            </ul>
            <div className="mt-4 flex items-end justify-between gap-2 border-t border-line pt-3 text-[13px]">
              {s.data === null ? (
                <span className="text-muted">Prices unavailable right now</span>
              ) : !s.data.from ? (
                <span className="text-muted">None in stock right now</span>
              ) : (
                <div>
                  <p className="mb-1 text-xs text-muted">From</p>
                  <Price usd={s.data.from.usd} kes={s.data.from.kes} size="sm" />
                </div>
              )}
              <span className="font-medium text-accent group-hover:text-accent-dark">{s.cta} →</span>
            </div>
          </Link>
        ))}
      </section>

      <section className="mt-10">
        <h2 className="mb-3 text-[15px] font-semibold">How it works</h2>
        <ol className="grid gap-px overflow-hidden rounded-md border border-line bg-line md:grid-cols-3">
          {STEPS.map(([title, body], i) => (
            <li key={title} className="bg-panel p-5">
              <span className="font-mono text-xs text-muted">0{i + 1}</span>
              <p className="mt-2 font-medium">{title}</p>
              <p className="mt-1 text-[13px] leading-relaxed text-muted">{body}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="mt-10" aria-labelledby="faq-heading">
        <h2 id="faq-heading" className="mb-3 text-[15px] font-semibold">Common questions</h2>
        <div className="divide-y divide-line overflow-hidden rounded-md border border-line bg-panel">
          {faq.map(([q, a]) => (
            <details key={q} className="group px-5 py-3.5">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-medium [&::-webkit-details-marker]:hidden">
                {q}
                <span aria-hidden className="text-muted transition-transform group-open:rotate-45">+</span>
              </summary>
              <p className="mt-2 text-[13px] leading-relaxed text-muted">{a}</p>
            </details>
          ))}
        </div>
      </section>
    </Container>
  );
}
