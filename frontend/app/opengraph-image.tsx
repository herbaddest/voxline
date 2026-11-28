import { ImageResponse } from "next/og";
import { SITE_NAME, SITE_URL } from "@/lib/site";

// Link preview image (WhatsApp, Facebook, X, LinkedIn, Slack, Google Discover). Rendered once at build time.
export const alt = `${SITE_NAME}: virtual numbers, proxies and RDP servers`;
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function OpenGraphImage() {
  const host = SITE_URL.replace(/^https?:\/\//, "");
  const pill = (label: string) => (
    <div style={{ display: "flex", padding: "14px 28px", borderRadius: 999, border: "2px solid #d9d6cc", background: "#ffffff", fontSize: 30, color: "#2b2b28" }}>
      {label}
    </div>
  );
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", justifyContent: "space-between", padding: "72px 80px", background: "#F7F6F2", fontFamily: "sans-serif" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 24 }}>
          <svg width="96" height="96" viewBox="0 0 32 32">
            <rect width="32" height="32" rx="7.5" fill="#777B63" />
            <path d="M8.4 8.6 16 23.4" stroke="#FFFFFF" strokeWidth="3.6" strokeLinecap="round" />
            <path d="M16 23.4 23.4 9.1" stroke="#FFFFFF" strokeWidth="1.9" strokeLinecap="round" />
            <circle cx="23.6" cy="8.6" r="2.2" fill="#FFFFFF" />
          </svg>
          <div style={{ display: "flex", fontSize: 64, fontWeight: 700, color: "#2b2b28", letterSpacing: -1 }}>{SITE_NAME}</div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          <div style={{ display: "flex", fontSize: 68, fontWeight: 700, color: "#2b2b28", lineHeight: 1.1, letterSpacing: -1.5 }}>
            Virtual numbers, proxies and RDP servers.
          </div>
          <div style={{ display: "flex", fontSize: 32, color: "#6f6f68" }}>SMS verification numbers · Pay by card or M-Pesa · Track every order</div>
        </div>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <div style={{ display: "flex", gap: 16 }}>
            {pill("Numbers")}
            {pill("Proxies")}
            {pill("RDP servers")}
          </div>
          <div style={{ display: "flex", fontSize: 30, color: "#777B63", fontWeight: 700 }}>{host}</div>
        </div>
      </div>
    ),
    size,
  );
}
