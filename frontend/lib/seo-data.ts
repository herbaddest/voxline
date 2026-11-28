import "server-only";
import { serverGet } from "./server-api";
import type { Country } from "./types";

/** "Australia, Canada and Germany": the countries currently offered for a catalogue (live from the API). */
export async function countriesPhrase(endpoint: "/api/countries?with_stock=true" | "/api/proxies/countries" | "/api/rdps/countries"): Promise<string> {
  const list = (await serverGet<(Country & { available_count?: number })[]>(endpoint)) ?? [];
  const names = list.filter((c) => (c.available_count ?? 1) > 0).map((c) => c.name);
  if (names.length <= 1) return names[0] ?? "";
  return `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
}
