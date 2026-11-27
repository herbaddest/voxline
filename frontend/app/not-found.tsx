import { BackBar } from "@/components/back-button";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { ButtonLink, Container } from "@/components/ui";

export default function NotFound() {
  return (
    <>
    <SiteHeader />
    <main className="flex-1">
    <BackBar />
    <Container className="py-20 text-center">
      <p className="font-mono text-[13px] text-muted">404</p>
      <h1 className="mt-2 text-lg font-semibold">Page not found</h1>
      <p className="mt-1 text-muted">The page you’re looking for doesn’t exist or has moved.</p>
      <ButtonLink href="/" variant="secondary" className="mt-6">Go home</ButtonLink>
    </Container>
    </main>
    <SiteFooter />
    </>
  );
}
