import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { api, type AuditEntry, type Page } from "../api";
import { Empty, ErrorNote, PageHeader, Skeleton } from "../components/ui";
import { formatDateTime, humanize } from "../format";

const PAGE_SIZE = 25;

export function AuditPage() {
  const [page, setPage] = useState<Page<AuditEntry> | null>(null);
  const [offset, setOffset] = useState(0);
  const [entity, setEntity] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setPage(null);
    api
      .audit({ entity_type: entity, limit: PAGE_SIZE, offset })
      .then(setPage)
      .catch((e) => setError((e as Error).message));
  }, [entity, offset]);

  return (
    <>
      <PageHeader title="Audit trail" subtitle="Append-only record of every change, written in the same transaction as the change itself." />
      <div className="card">
        <div className="flex items-center gap-3 border-b border-rule px-4 py-3">
          <label className="flex items-center gap-2 text-sm text-ink-soft">
            Entity
            <select className="field w-auto py-1.5" value={entity} onChange={(e) => { setEntity(e.target.value); setOffset(0); }}>
              <option value="">All</option>
              {["CLAIM", "POLICY", "CUSTOMER", "USER", "REVIEWER"].map((t) => (
                <option key={t} value={t}>{humanize(t)}</option>
              ))}
            </select>
          </label>
          {page && <span className="ml-auto text-sm text-ink-faint">{page.total} records</span>}
        </div>
        <ErrorNote message={error} />
        {!page ? (
          <div className="space-y-2 p-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-12" />)}</div>
        ) : page.items.length === 0 ? (
          <Empty>No audit records.</Empty>
        ) : (
          <ul className="divide-y divide-rule">
            {page.items.map((entry) => (
              <li key={entry.id} className="grid gap-1 px-4 py-3 text-sm sm:grid-cols-[10rem_1fr_auto] sm:gap-4">
                <span className="font-mono text-xs text-ink-faint sm:pt-0.5">{formatDateTime(entry.created_at)}</span>
                <div>
                  <p>
                    <span className="font-medium">{humanize(entry.action)}</span>{" "}
                    <span className="text-ink-faint">on</span>{" "}
                    {entry.entity_type === "CLAIM" ? (
                      <Link to={`/claims/${entry.entity_id}`} className="text-brand hover:underline">claim #{entry.entity_id}</Link>
                    ) : (
                      <span>{entry.entity_type.toLowerCase()} #{entry.entity_id}</span>
                    )}
                  </p>
                  {entry.reason && <p className="text-ink-soft">“{entry.reason}”</p>}
                  {entry.new_values && (
                    <p className="mt-0.5 truncate font-mono text-xs text-ink-faint" title={JSON.stringify(entry.new_values)}>
                      {Object.entries(entry.new_values).map(([k, v]) => `${k}=${String(v)}`).join("  ")}
                    </p>
                  )}
                </div>
                <span className="text-xs text-ink-faint">{entry.actor_id ? `user #${entry.actor_id}` : "system"}</span>
              </li>
            ))}
          </ul>
        )}
        {page && page.total > PAGE_SIZE && (
          <div className="flex justify-end gap-2 border-t border-rule px-4 py-3">
            <button className="btn py-1.5" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>Previous</button>
            <button className="btn py-1.5" disabled={offset + PAGE_SIZE >= page.total} onClick={() => setOffset(offset + PAGE_SIZE)}>Next</button>
          </div>
        )}
      </div>
    </>
  );
}
