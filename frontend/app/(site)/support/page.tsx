import type { Metadata } from "next";
import { pageMeta } from "@/lib/site";
import Link from "next/link";
import { ProsePage } from "@/components/prose-page";

export const metadata: Metadata = pageMeta({
  title: "Support",
  description: "Help with Voxline orders, credits, numbers, proxies and RDP servers: how refunds work, missing codes and how to contact us.",
  path: "/support",
});

export default function SupportPage() {
  return (
    <ProsePage title="Support">
      <p>We’re happy to help with orders, payments and numbers. Please include your order reference (for example <code className="font-mono text-[13px]">VX-AB12CD34</code>) or payment reference when you contact us.</p>
      <h2>Contact</h2>
      <p>Email: <a className="text-accent underline" href="mailto:support@voxline.app">support@voxline.app</a>. We aim to reply within one business day.</p>
      <h2>Common questions</h2>
      <ul className="space-y-2">
        <li><strong>My credits haven’t appeared.</strong> Open <Link href="/wallet" className="text-accent underline">Credits</Link> → Top-ups and select “Check status”. Credits are added as soon as M-Pesa confirms the payment. Contact us with your M-Pesa confirmation message if money left your M-Pesa account but no credits arrived.</li>
        <li><strong>I didn’t get the M-Pesa prompt.</strong> Check the phone number, make sure the phone is on with signal, then use “Send a new one”. At most two prompts can be sent to the same number per minute.</li>
        <li><strong>No code arrived for my number.</strong> Use “Cancel &amp; refund” on the number’s page while you wait, or let the window run out. Either way your credits are returned.</li>
        <li><strong>My proxy or RDP is still processing.</strong> These are set up by our team. You can follow every step on the <Link href="/progress" className="text-accent underline">Progress</Link> page.</li>
        <li><strong>An order failed.</strong> The credits are returned to your balance automatically.</li>
      </ul>
    </ProsePage>
  );
}
