"use client";

import Link from "next/link";
import { RequireAuth } from "@/components/require-auth";
import { ConnectionBadge, NumberStatusBadge } from "@/components/status";
import { ButtonLink, Container, EmptyState, ErrorText, IsoTag, Loading, PageHeader, Panel, Table, Td, Th } from "@/components/ui";
import { date, prettyNumber } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import type { MyNumber } from "@/lib/types";

function MyNumbersList() {
  const { data, error, loading } = useApi<MyNumber[]>("/api/my-numbers");

  return (
    <Container className="py-8">
      <PageHeader title="My Numbers" description="Numbers assigned to your account." action={<ButtonLink href="/numbers" variant="secondary" size="sm">Get another number</ButtonLink>} />
      {error && <ErrorText>{error.message}</ErrorText>}
      {loading && <Loading />}
      {data && data.length === 0 && (
        <Panel padded={false}>
          <EmptyState title="You don’t have any numbers yet" action={<ButtonLink href="/numbers">Browse numbers</ButtonLink>}>
            Numbers appear here once an order becomes active. Orders still being processed are on the{" "}
            <Link href="/progress" className="underline">Progress</Link> page.
          </EmptyState>
        </Panel>
      )}
      {data && data.length > 0 && (
        <Panel padded={false}>
          <Table>
            <thead>
              <tr>
                <Th>Number</Th>
                <Th>Country</Th>
                <Th>Purchased</Th>
                <Th>Expires</Th>
                <Th>Status</Th>
                <Th className="text-right">Actions</Th>
              </tr>
            </thead>
            <tbody>
              {data.map((n) => (
                <tr key={n.id}>
                  <Td className="font-mono font-medium tabular whitespace-nowrap">{prettyNumber(n.number, n.country.dial_code)}</Td>
                  <Td>
                    <span className="flex items-center gap-2 whitespace-nowrap">
                      <IsoTag iso={n.country.iso_code} />
                      {n.country.name}
                    </span>
                  </Td>
                  <Td className="whitespace-nowrap">{date(n.assigned_at)}</Td>
                  <Td className="whitespace-nowrap">{n.expires_at ? date(n.expires_at) : "No expiry"}</Td>
                  <Td>
                    <div className="flex flex-wrap gap-1.5">
                      <NumberStatusBadge status={n.status} />
                      <ConnectionBadge status={n.connection_status} />
                    </div>
                  </Td>
                  <Td className="text-right whitespace-nowrap">
                    <ButtonLink href={`/my-numbers/${n.id}`} variant="secondary" size="sm">
                      Manage
                    </ButtonLink>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Panel>
      )}
    </Container>
  );
}

export default function MyNumbersPage() {
  return (
    <RequireAuth>
      <MyNumbersList />
    </RequireAuth>
  );
}
