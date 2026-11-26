import "server-only";

const BACKEND_URL = process.env.BACKEND_URL || "http://127.0.0.1:8000";

/** Server-component fetch straight to FastAPI. Returns null on failure so pages can degrade gracefully. */
export async function serverGet<T>(path: string): Promise<T | null> {
  try {
    const res = await fetch(`${BACKEND_URL}${path}`, { cache: "no-store", headers: { Accept: "application/json" } });
    if (!res.ok) return null;
    return (await res.json()) as T;
  } catch {
    return null;
  }
}
