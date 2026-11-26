import Link from "next/link";
import { NumberList } from "@/components/numbers/number-list";
import { ButtonLink, Container, IsoTag, Panel, PanelHeader } from "@/components/ui";
import { serverGet } from "@/lib/server-api";
import { Price } from "@/components/price";
import type { Country, Page, PhoneNumber, ProxyProduct, RDPPlan } from "@/lib/types";

export const dynamic = "force-dynamic";

const STEPS = [
  ["Create an account", "Register with your email. A wallet is created for you automatically."],
  ["Add funds", "Top up your wallet through Paystack. Balances update only after the payment is verified."],
  ["Choose a service", "Pick a number, proxy or RDP plan. Paying from your wallet confirms the order instantly."],
  ["Track delivery", "Follow each step on the Progress page. Delivered services and their access details appear in My Services."],
];

type Summary = { total: number; from: { usd: number; kes: number } | null } | null;
function summary<T extends { price_usd: number; price_kes: number }>(page: Page<T> | null): Summary {
  if (!page) return null;
  const first = page.items[0];
  return { total: page.total, from: first ? { usd: first.price_usd, kes: first.price_kes } : null };
}

export default async function HomePage() {
  const [countries, featured, numbers, proxies, rdps] = await Promise.all([
    serverGet<Country[]>("/api/countries?with_stock=true"),
    serverGet<PhoneNumber[]>("/api/numbers/featured?limit=6"),
    serverGet<Page<PhoneNumber>>("/api/numbers?available_only=true&sort=price_asc&page_size=1"),
    serverGet<Page<ProxyProduct>>("/api/proxies?in_stock=true&sort=price_asc&page_size=1"),
    serverGet<Page<RDPPlan>>("/api/rdps?in_stock=true&sort=price_asc&page_size=1"),
  ]);
  const categories: { href: string; title: string; body: string; unit: [string, string]; short: string; data: Summary }[] = [
    { href: "/numbers", title: "Virtual numbers", body: "Phone numbers in other countries, for verification, support lines or a local presence.", unit: ["number", "numbers"], short: "numbers", data: summary(numbers) },
    { href: "/proxies", title: "Proxies", body: "HTTP, HTTPS and SOCKS5 proxies by country: datacenter, ISP, residential and mobile IPs.", unit: ["product", "products"], short: "proxies", data: summary(proxies) },
    { href: "/rdps", title: "RDP servers", body: "Windows and Linux remote desktops with dedicated CPU, RAM and storage.", unit: ["plan", "plans"], short: "RDPs", data: summary(rdps) },
  ];

  return (
    <Container className="py-10 sm:py-14">
      <section className="max-w-2xl">
        <h1 className="text-2xl font-semibold tracking-tight sm:text-[28px]">Numbers, proxies and remote desktops from one wallet.</h1>
        <p className="mt-3 text-[15px] leading-relaxed text-muted">
          Voxline sells virtual phone numbers, proxies and RDP servers. You pay from a prepaid wallet and can follow every order from
          payment to delivery. Prices are listed up front, and access details are shown only to you.
        </p>
        <div className="mt-6 flex flex-wrap gap-2">
          <ButtonLink href="/numbers" variant="secondary">Numbers</ButtonLink>
          <ButtonLink href="/proxies" variant="secondary">Proxies</ButtonLink>
          <ButtonLink href="/rdps" variant="secondary">RDPs</ButtonLink>
          <ButtonLink href="/register">Create an account</ButtonLink>
        </div>
      </section>

      <section className="mt-10 grid gap-px overflow-hidden rounded-md border border-line bg-line md:grid-cols-3">
        {categories.map((c) => (
          <Link key={c.href} href={c.href} className="group flex flex-col bg-panel p-5 hover:bg-[#fbfaf8]">
            <p className="font-medium">{c.title}</p>
            <p className="mt-1 flex-1 text-[13px] leading-relaxed text-muted">{c.body}</p>
            <div className="mt-4 flex items-end justify-between gap-2 border-t border-line pt-3 text-[13px]">
              {c.data === null ? <span className="text-muted">Catalogue unavailable</span> : c.data.total === 0 || !c.data.from ? (
                <span className="text-muted">None in stock right now</span>
              ) : (
                <div>
                  <p className="mb-1 text-xs text-muted">{c.data.total} {c.data.total === 1 ? c.unit[0] : c.unit[1]} · from</p>
                  <Price usd={c.data.from.usd} kes={c.data.from.kes} size="sm" />
                </div>
              )}
              <span className="font-medium text-accent group-hover:text-accent-dark">Browse {c.short} →</span>
            </div>
          </Link>
        ))}
      </section>

      <section className="mt-10">
        <div className="mb-3 flex items-baseline justify-between">
          <h2 className="text-[15px] font-semibold">Numbers by country</h2>
          <Link href="/numbers" className="text-[13px] text-accent hover:text-accent-dark">All numbers →</Link>
        </div>
        {countries === null ? (
          <p className="text-[13px] text-muted">The catalogue is temporarily unavailable.</p>
        ) : countries.length === 0 ? (
          <p className="text-[13px] text-muted">No numbers are listed right now. Please check back soon.</p>
        ) : (
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
            {countries.map((c) => (
              <Link
                key={c.id}
                href={`/numbers?country=${c.iso_code}`}
                className="flex items-center justify-between gap-2 rounded border border-line bg-panel px-3 py-2.5 text-sm hover:border-line-strong"
              >
                <span className="flex min-w-0 items-center gap-2">
                  <IsoTag iso={c.iso_code} />
                  <span className="truncate">{c.name}</span>
                </span>
                <span className="text-xs text-muted tabular">{c.available_count}</span>
              </Link>
            ))}
          </div>
        )}
      </section>

      {featured && featured.length > 0 && (
        <section className="mt-10">
          <Panel padded={false}>
            <PanelHeader title="Selected available numbers" action={<Link href="/numbers" className="text-[13px] text-accent hover:text-accent-dark">Browse all →</Link>} />
            <NumberList numbers={featured} />
          </Panel>
        </section>
      )}

      <section className="mt-10">
        <h2 className="mb-3 text-[15px] font-semibold">How it works</h2>
        <ol className="grid gap-px overflow-hidden rounded-md border border-line bg-line sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map(([title, body], i) => (
            <li key={title} className="bg-panel p-5">
              <span className="font-mono text-xs text-muted">0{i + 1}</span>
              <p className="mt-2 font-medium">{title}</p>
              <p className="mt-1 text-[13px] leading-relaxed text-muted">{body}</p>
            </li>
          ))}
        </ol>
        <p className="mt-4 max-w-2xl text-[13px] leading-relaxed text-muted">
          A number shows SMS or call features only after it has been connected to a telecom network. Until then, its status says so
          plainly. Proxy and RDP logins are encrypted at rest and revealed only to the account that bought them.
        </p>
      </section>
    </Container>
  );
}
