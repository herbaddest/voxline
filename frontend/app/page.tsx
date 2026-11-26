import Link from "next/link";
import { NumberList } from "@/components/numbers/number-list";
import { ButtonLink, Container, IsoTag, Panel, PanelHeader } from "@/components/ui";
import { serverGet } from "@/lib/server-api";
import type { Country, PhoneNumber } from "@/lib/types";

export const dynamic = "force-dynamic";

const STEPS = [
  ["Create an account", "Register with your email. A wallet is created for you automatically."],
  ["Add funds", "Top up your wallet through Paystack. Balances update only after the payment is verified."],
  ["Choose a number", "Pick a number by country. Paying from your wallet confirms the order instantly."],
  ["Track activation", "Follow each step on the Progress page. Active numbers appear under My Numbers."],
];

export default async function HomePage() {
  const [countries, featured] = await Promise.all([
    serverGet<Country[]>("/api/countries?with_stock=true"),
    serverGet<PhoneNumber[]>("/api/numbers/featured?limit=6"),
  ]);

  return (
    <Container className="py-10 sm:py-14">
      <section className="max-w-2xl">
        <h1 className="text-2xl font-semibold tracking-tight sm:text-[28px]">Virtual phone numbers, without the paperwork.</h1>
        <p className="mt-3 text-[15px] leading-relaxed text-muted">
          Voxline lets you get a phone number in another country, pay for it from a prepaid wallet, and follow its activation from order to
          delivery. Prices are listed up front and every order has a reference you can track.
        </p>
        <div className="mt-6 flex flex-wrap gap-2">
          <ButtonLink href="/numbers">Browse available numbers</ButtonLink>
          <ButtonLink href="/register" variant="secondary">
            Create an account
          </ButtonLink>
        </div>
      </section>

      <section className="mt-12">
        <div className="mb-3 flex items-baseline justify-between">
          <h2 className="text-[15px] font-semibold">Available countries</h2>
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
          A number shows SMS or call features only after it has been connected to a telecom network. Until then, its status says so plainly.
        </p>
      </section>
    </Container>
  );
}
