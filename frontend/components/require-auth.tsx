"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { useAuth } from "@/lib/auth";
import { Loading } from "./ui";

/** Client-side guard. The backend independently enforces every permission. */
export function RequireAuth({ children, admin = false }: { children: React.ReactNode; admin?: boolean }) {
  const { user, loading } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (loading) return;
    if (!user) router.replace(`${admin ? "/admin/login" : "/login"}?next=${encodeURIComponent(pathname)}`);
    else if (admin && user.role !== "admin") router.replace("/");
  }, [loading, user, admin, router, pathname]);

  if (loading || !user || (admin && user.role !== "admin")) return <Loading />;
  return <>{children}</>;
}
