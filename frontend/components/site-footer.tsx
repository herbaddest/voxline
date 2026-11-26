import Link from "next/link";
import { Container } from "./ui";

export function SiteFooter() {
  return (
    <footer className="mt-16 border-t border-line bg-panel">
      <Container className="flex flex-col gap-3 py-6 text-[13px] text-muted sm:flex-row sm:items-center sm:justify-between">
        <p>© {new Date().getFullYear()} Voxline. Numbers, proxies and RDP servers.</p>
        <nav className="flex gap-5">
          <Link href="/support" className="hover:text-ink">Support</Link>
          <Link href="/terms" className="hover:text-ink">Terms</Link>
          <Link href="/privacy" className="hover:text-ink">Privacy</Link>
        </nav>
      </Container>
    </footer>
  );
}
