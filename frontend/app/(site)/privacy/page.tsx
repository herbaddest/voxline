import type { Metadata } from "next";
import { pageMeta } from "@/lib/site";
import { ProsePage } from "@/components/prose-page";

export const metadata: Metadata = pageMeta({
  title: "Privacy Policy",
  description: "How Voxline collects, uses and protects your personal data, payment details and service credentials.",
  path: "/privacy",
});

export default function PrivacyPage() {
  return (
    <ProsePage title="Privacy Policy" updated="26 November 2026">
      <p>This policy explains what we collect and why. Operators should review it with legal counsel for their jurisdiction (e.g. the Kenya Data Protection Act, GDPR) before launch.</p>
      <h2>What we collect</h2>
      <ul>
        <li>Account details: name, email address and an optional contact phone number.</li>
        <li>Order and wallet records: numbers ordered, amounts, references and timestamps.</li>
        <li>Payment records for M-Pesa payments made through our payment provider Palpluss: the M-Pesa phone number used, amount, status, references and the M-Pesa receipt number. We never see or store your M-Pesa PIN.</li>
        <li>Messages and call records for your numbers, once telecom features are enabled.</li>
      </ul>
      <h2>How we use it</h2>
      <p>To provide the service, process payments, prevent fraud, and contact you about your account and orders.</p>
      <h2>Sharing</h2>
      <p>We share data only with processors needed to run the service — Palpluss (and through it Safaricom M-Pesa) for payments and, where applicable, telecom providers to operate your numbers — or when required by law.</p>
      <h2>Security</h2>
      <p>Passwords are stored as salted hashes. Sessions use secure, http-only cookies. Access to administrative functions is restricted by role.</p>
      <h2>Your rights</h2>
      <p>You may request access to, correction of, or deletion of your personal data by contacting support.</p>
    </ProsePage>
  );
}
