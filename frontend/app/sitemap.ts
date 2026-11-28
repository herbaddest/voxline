import type { MetadataRoute } from "next";
import { absolute } from "@/lib/site";
import { serverGet } from "@/lib/server-api";
import type { NumberServiceSummary } from "@/lib/types";

// Built on request so new number services appear without a redeploy.
export const dynamic = "force-dynamic";

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const now = new Date();
  const page = (path: string, priority: number, changeFrequency: "daily" | "weekly" | "monthly" | "yearly") => ({
    url: absolute(path),
    lastModified: now,
    changeFrequency,
    priority,
  });
  const services = (await serverGet<NumberServiceSummary[]>("/api/number-services")) ?? [];
  return [
    page("/", 1, "daily"),
    page("/numbers", 0.9, "daily"),
    ...services.map((s) => page(`/numbers/${s.slug}`, s.is_general ? 0.8 : 0.7, "daily")),
    page("/proxies", 0.9, "daily"),
    page("/rdps", 0.9, "daily"),
    page("/register", 0.5, "monthly"),
    page("/support", 0.4, "monthly"),
    page("/terms", 0.2, "yearly"),
    page("/privacy", 0.2, "yearly"),
  ];
}
