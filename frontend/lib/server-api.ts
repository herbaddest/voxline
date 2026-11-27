import "server-only";

// Self-hosted: http://127.0.0.1:8000 (or the Docker service). On Vercel the service binding injects the API's base URL.
const BACKEND_URL = (process.env.BACKEND_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");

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

/**
 * True when the request carries a session cookie the backend still accepts.
 * Used only to decide where to send a visitor (landing page vs dashboard); the API enforces access itself.
 */
export async function hasValidSession(): Promise<boolean> {
  const { cookies } = await import("next/headers");
  const session = (await cookies()).get("voxline_session");
  if (!session?.value) return false;
  try {
    const res = await fetch(`${BACKEND_URL}/api/auth/me`, {
      cache: "no-store",
      headers: { Accept: "application/json", Cookie: `voxline_session=${session.value}` },
    });
    return res.ok;
  } catch {
    return false;
  }
}
