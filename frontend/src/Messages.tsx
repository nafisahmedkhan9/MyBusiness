import { useState } from "react";
import type { Business, Message } from "./api";
import { Button, EmptyState, ErrorNote, PageHeader, SearchField, Segmented, Skeleton, StatusBadge } from "./ui";
import { usePoll, type MessagePage } from "./usePoll";

const REFRESH_MS = 10_000;
const MAX = 500;
const time = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
type Show = "all" | "inbound" | "outbound" | "failed";

const isShown = (m: Message, show: Show) =>
  show === "all" || (show === "failed" ? m.status === "failed" : m.direction === show);

export function Messages({ business }: { business: Business }) {
  const [limit, setLimit] = useState(50);
  const [show, setShow] = useState<Show>("all");
  const [query, setQuery] = useState("");
  const { data, error, reload } = usePoll<MessagePage>(`/businesses/${business.id}/messages?limit=${limit}`, REFRESH_MS);

  const needle = query.trim().toLowerCase();
  const found = data?.messages.filter(
    (m) => isShown(m, show) && `+${m.customer_wa_id} ${m.message_text ?? m.message_type}`.toLowerCase().includes(needle),
  );
  const filtered = show !== "all" || needle !== "";

  return (
    <>
      <PageHeader title="Messages" text="Newest first. Updates every 10 seconds. Messages are deleted after 30 days." />
      <ErrorNote message={error} onRetry={reload} />
      {!data && !error && <Skeleton rows={8} />}
      {data?.messages.length === 0 && (
        <div className="card">
          <EmptyState icon="messages" title="No messages yet" text="They appear here when customers write to your connected number." />
        </div>
      )}
      {data && found && data.messages.length > 0 && (
        <>
          <div className="toolbar">
            <SearchField label="Search messages or numbers" value={query} onChange={setQuery} />
            <Segmented label="Show" value={show} onChange={setShow} options={[["all", "All"], ["inbound", "Received"], ["outbound", "Replies"], ["failed", "Failed"]]} />
          </div>
          <div className="card table">
            {found.length === 0 ? (
              <EmptyState icon="search" title="No matches" text={data.has_more ? "Nothing in the messages loaded so far. Older ones may match." : "Try a different search or filter."}>
                <Button onClick={() => { setQuery(""); setShow("all"); }}>Clear filters</Button>
              </EmptyState>
            ) : (
              <table>
                <thead>
                  <tr><th>Customer</th><th>Message</th><th>Status</th><th>Time</th></tr>
                </thead>
                <tbody>
                  {found.map((m) => (
                    <tr key={m.id}>
                      <td className="nowrap customer">+{m.customer_wa_id}</td>
                      <td className="message">
                        <span className="muted">{m.direction === "inbound" ? "Received" : "Auto-reply"}</span>
                        <p className="text">{m.message_text ?? `[${m.message_type}]`}</p>
                        {m.error && <p className="error-detail">{m.error}</p>}
                      </td>
                      <td><StatusBadge status={m.status} /></td>
                      <td className="nowrap muted">{time.format(new Date(m.created_at))}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
          <div className="table-foot">
            <span className="muted">
              {filtered ? `${found.length} of ${data.messages.length} loaded messages` : `${data.messages.length} messages`}
              {data.has_more && limit >= MAX && `. Only the latest ${MAX} can be shown.`}
            </span>
            {data.has_more && limit < MAX && (
              <Button busy={data.messages.length < limit} onClick={() => setLimit(Math.min(limit * 2, MAX))}>Show older messages</Button>
            )}
          </div>
        </>
      )}
    </>
  );
}
