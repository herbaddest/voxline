/* Site-wide SEO settings. Server-side only values (read at build and request time). */

function normalise(url: string): string {
  const u = url.trim().replace(/\/+$/, "");
  return u.startsWith("http") ? u : `https://${u}`;
}

/**
 * The public address used in canonical links, the sitemap and link previews.
 * FRONTEND_URL is the same setting the API uses (e.g. https://voxline.store). On Vercel it falls back to the
 * project's production domain, so preview deployments still point search engines at the real site.
 */
export const SITE_URL = normalise(
  process.env.FRONTEND_URL || process.env.NEXT_PUBLIC_SITE_URL || process.env.VERCEL_PROJECT_PRODUCTION_URL || "http://localhost:3000",
);

/** Only the production site is indexed; Vercel preview deployments tell search engines to stay away. */
export const INDEXABLE = process.env.VERCEL_ENV ? process.env.VERCEL_ENV === "production" : process.env.SEO_NOINDEX !== "true";

export const SITE_NAME = "Voxline";
export const SITE_TAGLINE = "Virtual numbers, proxies and RDP servers";
export const SITE_DESCRIPTION =
  "Virtual phone numbers for SMS verification (WhatsApp, Telegram and more), dedicated and rotating proxies, and Windows and Linux RDP servers. Pay with prepaid credits by card or M-Pesa and track every order.";
export const SITE_KEYWORDS = [
  "virtual numbers",
  "virtual phone number",
  "SMS verification",
  "receive SMS online",
  "WhatsApp verification number",
  "Telegram number",
  "USA number",
  "UK number",
  "proxies",
  "residential proxies",
  "SOCKS5 proxy",
  "RDP",
  "buy RDP",
  "Windows RDP",
  "M-Pesa",
  "Kenya",
];

/** Absolute URL for a path on the public site. */
export const absolute = (path = "/") => `${SITE_URL}${path.startsWith("/") ? path : `/${path}`}`;

/** Pages that must never appear in search results (signed-in area, checkout, admin, API). */
export const PRIVATE_PATHS = ["/dashboard", "/wallet", "/account", "/progress", "/my-services", "/my-numbers", "/checkout", "/admin", "/api/"];

/** Metadata for signed-in/private pages: a title for the tab, but no indexing. */
export const privatePage = (title: string) => ({ title, robots: { index: false, follow: false } });

/**
 * Metadata for a public page: title, description, canonical address and matching link-preview text.
 * (Child pages replace the parent's openGraph block entirely, so it is rebuilt here each time.)
 */
export function pageMeta({ title, description, path, absoluteTitle = false }: { title: string; description: string; path: string; absoluteTitle?: boolean }) {
  // Always the full title: a nested layout's plain-string title would otherwise drop the " · Voxline" suffix.
  const full = absoluteTitle ? title : `${title} · ${SITE_NAME}`;
  const image = { url: "/opengraph-image", width: 1200, height: 630, alt: `${SITE_NAME}: virtual numbers, proxies and RDP servers` };
  return {
    title: { absolute: full },
    description,
    alternates: { canonical: path },
    openGraph: { type: "website" as const, siteName: SITE_NAME, locale: "en_KE", title: full, description, url: path, images: [image] },
    twitter: { card: "summary_large_image" as const, title: full, description, images: [image.url] },
  };
}

export function breadcrumbs(items: [string, string][]) {
  return {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: items.map(([name, path], i) => ({ "@type": "ListItem", position: i + 1, name, item: absolute(path) })),
  };
}
