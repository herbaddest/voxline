import type { Metadata } from "next";
import { pageMeta } from "@/lib/site";
import { Suspense } from "react";
import { AuthForm } from "@/components/auth-form";

export const metadata: Metadata = pageMeta({
  title: "Create account",
  description: "Create a free Voxline account in under a minute. Buy credits by card or M-Pesa and get virtual numbers, proxies and RDP servers.",
  path: "/register",
});

export default function RegisterPage() {
  return (
    <Suspense>
      <AuthForm mode="register" />
    </Suspense>
  );
}
