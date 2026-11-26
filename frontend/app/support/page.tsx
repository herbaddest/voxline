import Link from "next/link";
import { ProsePage } from "@/components/prose-page";

export const metadata = { title: "Support" };

export default function SupportPage() {
  return (
    <ProsePage title="Support">
      <p>We’re happy to help with orders, payments and numbers. Please include your order reference (for example <code className="font-mono text-[13px]">VX-AB12CD34</code>) or payment reference when you contact us.</p>
      <h2>Contact</h2>
      <p>Email: <a className="text-accent underline" href="mailto:support@voxline.app">support@voxline.app</a>. We aim to reply within one business day.</p>
      <h2>Common questions</h2>
      <ul className="space-y-2">
        <li><strong>My deposit hasn’t appeared.</strong> Open <Link href="/wallet" className="text-accent underline">Wallet</Link> → Deposits and select “Check status”. Funds are added as soon as Paystack confirms the payment.</li>
        <li><strong>My order is still processing.</strong> Paid orders are activated in order received. You can follow every step on the <Link href="/progress" className="text-accent underline">Progress</Link> page.</li>
        <li><strong>An order failed.</strong> The amount is returned to your wallet automatically.</li>
        <li><strong>Why can’t I receive SMS yet?</strong> A number can receive messages only once it is connected to a telecom network. Its status on My Numbers shows whether that has happened.</li>
      </ul>
    </ProsePage>
  );
}
