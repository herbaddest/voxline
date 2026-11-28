import type { MetadataRoute } from "next";
import { INDEXABLE, PRIVATE_PATHS, SITE_URL, absolute } from "@/lib/site";

export const dynamic = "force-dynamic";

export default function robots(): MetadataRoute.Robots {
  if (!INDEXABLE) return { rules: { userAgent: "*", disallow: "/" } };
  return {
    rules: { userAgent: "*", allow: "/", disallow: PRIVATE_PATHS },
    sitemap: absolute("/sitemap.xml"),
    host: SITE_URL,
  };
}
