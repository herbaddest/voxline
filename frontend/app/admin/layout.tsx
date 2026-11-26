import type { Metadata } from "next";

export const metadata: Metadata = {
  title: { default: "Admin console · Voxline", template: "%s · Voxline admin" },
  robots: { index: false, follow: false },
};

export default function AdminRootLayout({ children }: { children: React.ReactNode }) {
  return children;
}
