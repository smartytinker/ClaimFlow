import { Link } from "react-router-dom";

import type { Claim } from "../api";
import { formatDate, formatMoney, humanize } from "../format";
import { Empty, StatusBadge } from "./ui";

export function ClaimTable({ claims, emptyText = "No claims match." }: { claims: Claim[]; emptyText?: string }) {
  if (claims.length === 0) return <Empty>{emptyText}</Empty>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[42rem]">
        <thead className="border-b border-rule">
          <tr>
            <th className="th">Reference</th>
            <th className="th">Type</th>
            <th className="th">Incident</th>
            <th className="th text-right">Claimed</th>
            <th className="th">Status</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-rule">
          {claims.map((claim) => (
            <tr key={claim.id} className="group relative transition hover:bg-paper">
              <td className="td">
                <Link to={`/claims/${claim.id}`} className="font-mono text-[0.8rem] font-medium text-brand after:absolute after:inset-0">
                  {claim.claim_reference}
                </Link>
                {claim.duplicate_flag && (
                  <span className="ml-2 rounded bg-orange-50 px-1.5 py-0.5 text-[0.65rem] font-semibold text-orange-800 ring-1 ring-orange-200">
                    Possible duplicate
                  </span>
                )}
              </td>
              <td className="td text-ink-soft">{humanize(claim.claim_type)}</td>
              <td className="td text-ink-soft">{formatDate(claim.incident_date)}</td>
              <td className="td text-right font-mono tabular-nums">{formatMoney(claim.claimed_amount)}</td>
              <td className="td">
                <StatusBadge status={claim.status} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
