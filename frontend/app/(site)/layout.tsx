import { BackBar } from "@/components/back-button";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";

/** Customer-facing site: public pages and the signed-in customer area. The admin console has its own layout. */
export default function SiteLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <SiteHeader />
      <main className="flex-1">
        <BackBar />
        {children}
      </main>
      <SiteFooter />
    </>
  );
}
