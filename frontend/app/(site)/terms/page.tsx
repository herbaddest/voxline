import type { Metadata } from "next";
import { pageMeta } from "@/lib/site";
import { ProsePage } from "@/components/prose-page";

export const metadata: Metadata = pageMeta({
  title: "Terms of Service",
  description: "The terms for using Voxline: accounts, prepaid credits, refunds and acceptable use of virtual numbers, proxies and RDP servers.",
  path: "/terms",
});

export default function TermsPage() {
  return (
    <ProsePage title="Terms of Service" updated="26 November 2026">
      <p>These terms govern your use of Voxline. By creating an account you agree to them. Operators should review this document with legal counsel before launch.</p>
      <h2>1. The service</h2>
      <p>Voxline provides virtual phone numbers for a fixed price and billing period. Features such as SMS reception and calls are available only for numbers connected to a telecom network, as shown on each number’s status.</p>
      <h2>2. Accounts</h2>
      <p>You are responsible for keeping your login details secure and for all activity on your account. You must provide accurate information.</p>
      <h2>3. Wallet and payments</h2>
      <p>Payments are made by M-Pesa and processed by Palpluss. You see the exact amount in Kenyan Shillings before you confirm the prompt on your phone. Credits are added, and orders paid, only after the payment is verified with the payment provider. Credits are used to pay for services and are not interest-bearing.</p>
      <h2>4. Orders and refunds</h2>
      <p>If a paid order cannot be fulfilled, the full amount is returned to your wallet. Once a number is active, its fee covers the stated billing period.</p>
      <h2>5. Acceptable use</h2>
      <p>You may not use Voxline numbers for fraud, harassment, spam, impersonation or any unlawful purpose. We may suspend accounts that breach these terms.</p>
      <h2>6. Expiry</h2>
      <p>Numbers with a billing period expire at the end of that period unless renewed, after which they may be reassigned.</p>
      <h2>7. Liability</h2>
      <p>The service is provided as is. To the extent permitted by law, our liability is limited to the amount you paid for the affected order.</p>
    </ProsePage>
  );
}
