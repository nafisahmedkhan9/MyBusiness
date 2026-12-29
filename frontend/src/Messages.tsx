import { useEffect, useState } from "react";
import { api, errorText, type Business, type Message } from "./api";

const REFRESH_MS = 10_000;
const time = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

export function Messages({ business }: { business: Business }) {
  const [page, setPage] = useState<{ messages: Message[]; has_more: boolean }>();
  const [limit, setLimit] = useState(50);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const next = await api<NonNullable<typeof page>>(`/businesses/${business.id}/messages?limit=${limit}`);
        if (!active) return;
        setPage(next);
        setError("");
      } catch (e) {
        if (active) setError(errorText(e));
      }
    }
    load();
    const timer = setInterval(() => {
      if (!document.hidden) load();
    }, REFRESH_MS);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [business.id, limit]);

  return (
    <>
      <h1>Messages</h1>
      <p className="muted">Newest first. Updates every 10 seconds.</p>
      {error && <p className="error" role="alert">{error}</p>}
      {!page && !error && <p className="muted">Loading…</p>}
      {page?.messages.length === 0 && (
        <p className="notice">No messages yet. They appear here when customers write to your connected number.</p>
      )}
      {page && page.messages.length > 0 && (
        <div className="table">
          <table>
            <thead>
              <tr><th>Time</th><th>Customer</th><th>Message</th><th>Status</th></tr>
            </thead>
            <tbody>
              {page.messages.map((m) => (
                <tr key={m.id}>
                  <td className="nowrap">{time.format(new Date(m.created_at))}</td>
                  <td className="nowrap">+{m.customer_wa_id}</td>
                  <td>
                    <span className="direction">{m.direction === "inbound" ? "Received" : "Auto-reply"}</span>
                    <p className="text">{m.message_text ?? `[${m.message_type}]`}</p>
                    {m.error && <p className="error-detail">{m.error}</p>}
                  </td>
                  <td><span className={`status ${m.status}`}>{m.status}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {page?.has_more && limit < 500 && (
        <button onClick={() => setLimit(Math.min(limit * 2, 500))}>Show older messages</button>
      )}
      {page?.has_more && limit >= 500 && <p className="muted">Showing the latest 500 messages.</p>}
    </>
  );
}
