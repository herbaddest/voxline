import { Container } from "./ui";

export function ProsePage({ title, updated, children }: { title: string; updated?: string; children: React.ReactNode }) {
  return (
    <Container className="max-w-2xl py-10">
      <h1 className="text-xl font-semibold">{title}</h1>
      {updated && <p className="mt-1 text-[13px] text-muted">Last updated {updated}</p>}
      <div className="mt-6 space-y-4 text-[14px] leading-relaxed text-ink [&_h2]:mt-8 [&_h2]:text-[15px] [&_h2]:font-semibold [&_li]:ml-5 [&_li]:list-disc [&_p]:text-[#4a4a45]">
        {children}
      </div>
    </Container>
  );
}
