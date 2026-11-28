import type { Metadata } from "next";
import { pageMeta } from "@/lib/site";
import { Suspense } from "react";
import { AuthForm } from "@/components/auth-form";

export const metadata: Metadata = pageMeta({
  title: "Sign in",
  description: "Sign in to your Voxline account to buy virtual numbers, proxies and RDP servers, top up credits and follow your orders.",
  path: "/login",
});

export default function LoginPage() {
  return (
    <Suspense>
      <AuthForm mode="login" />
    </Suspense>
  );
}
