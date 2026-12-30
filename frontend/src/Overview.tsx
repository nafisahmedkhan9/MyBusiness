import { useMemo, useState } from "react";
import { type Account, type Business, type Message, type Rule } from "./api";
import { ActivityChart, type Day } from "./ActivityChart";
import { EmptyState, ErrorNote, Icon, PageHeader, Segmented, Skeleton, StatusBadge, type IconName } from "./ui";
import { usePoll, type MessagePage } from "./usePoll";

const REFRESH_MS = 60_000;
// The most the API returns in one request.
const LIMIT = 500;
const time = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
const DELIVERY = [
  ["read", "Read"],
  ["delivered", "Delivered"],
  ["sent", "Sent"],
  ["accepted", "Accepted by WhatsApp"],
  ["queued", "Waiting to send"],
  ["failed", "Failed"],
] as const;

type Range = "7" | "14" | "30";

function summarize(messages: Message[], range: number) {
  const start = new Date();
  start.setHours(0, 0, 0, 0);
  start.setDate(start.getDate() - range + 1);
  const days: Day[] = Array.from({ length: range }, (_, i) => {
    const date = new Date(start);
    date.setDate(date.getDate() + i);
    return { date, received: 0, replies: 0 };
  });
  const byDate = new Map(days.map((d) => [d.date.toDateString(), d]));
  const customers = new Set<string>();
  const delivery: Record<string, number> = {};
  let received = 0;
  let replies = 0;
  for (const m of messages) {
    const day = byDate.get(new Date(m.created_at).toDateString());
    if (!day) continue;
    if (m.direction === "inbound") {
      received++;
      day.received++;
      customers.add(m.customer_wa_id);
    } else {
      delivery[m.status] = (delivery[m.status] ?? 0) + 1;
      if (m.status !== "failed" && m.status !== "queued") {
        replies++;
        day.replies++;
      }
    }
  }
  return { start, days, received, replies, customers: customers.size, delivery, failed: delivery.failed ?? 0 };
}

export function Overview({ business }: { business: Business }) {
  const base = `/businesses/${business.id}`;
  const [range, setRange] = useState<Range>("7");
  const messages = usePoll<MessagePage>(`${base}/messages?limit=${LIMIT}`, REFRESH_MS);
  const rules = usePoll<Rule[]>(`${base}/rules`, REFRESH_MS);
  const accounts = usePoll<Account[]>(`${base}/whatsapp-accounts`, REFRESH_MS);
  const all = messages.data?.messages;
  const stats = useMemo(() => all && summarize(all, Number(range)), [all, range]);

  // With a busy inbox, 500 messages may not reach back to the start of the range.
  const oldest = all?.at(-1);
  const partial = messages.data?.has_more && oldest && stats && new Date(oldest.created_at) > stats.start;
  const error = messages.error || rules.error || accounts.error;
  const activeRules = rules.data?.filter((r) => r.is_active).length;
  const steps = [
    { done: !!accounts.data?.length, text: "Connect a WhatsApp number", href: "#settings" },
    { done: !!activeRules, text: "Turn on a reply rule", href: "#rules" },
    { done: !!all?.length, text: "Receive your first message", href: "#messages" },
  ];
  const ready = all && rules.data && accounts.data;

  return (
    <>
      <PageHeader title="Overview" text="How your automatic replies are doing.">
        <Segmented label="Date range" value={range} onChange={setRange} options={[["7", "7 days"], ["14", "14 days"], ["30", "30 days"]]} />
      </PageHeader>
      <ErrorNote message={error} onRetry={() => { messages.reload(); rules.reload(); accounts.reload(); }} />
      {ready && steps.some((s) => !s.done) && (
        <section className="card setup">
          <h2>Finish setting up</h2>
          <ol>
            {steps.map((s) => (
              <li key={s.text} className={s.done ? "done" : ""}>
                <span className="step">{s.done && <Icon name="check" size={14} />}</span>
                {s.done ? <span>{s.text}<span className="sr-only"> (done)</span></span> : <a className="link" href={s.href}>{s.text}</a>}
              </li>
            ))}
          </ol>
        </section>
      )}
      {!stats && !error && <><Skeleton rows={2} /><Skeleton rows={6} /></>}
      {stats && all && (
        <>
          {partial && <p className="notice">These figures cover your latest {LIMIT} messages, so earlier days may be incomplete.</p>}
          <div className="stats">
            <Stat icon="received" label="Messages received" value={stats.received} hint={`Last ${range} days`} />
            <Stat icon="sent" label="Replies sent" value={stats.replies} hint={activeRules === undefined ? "" : `${activeRules} ${activeRules === 1 ? "rule" : "rules"} on`} />
            <Stat icon="users" label="Customers" value={stats.customers} hint="Different numbers" />
            <Stat icon="alert" label="Failed replies" value={stats.failed} hint={stats.failed ? "Check Messages for details" : "No problems"} bad={stats.failed > 0} />
          </div>
          <div className="overview-grid">
            <ActivityChart days={stats.days} />
            <Delivery counts={stats.delivery} />
          </div>
          <section className="card">
            <div className="card-head">
              <h2>Latest messages</h2>
              <a className="link" href="#messages">View all</a>
            </div>
            {all.length === 0 ? (
              <EmptyState icon="messages" title="No messages yet" text="They appear here when customers write to your connected number." />
            ) : (
              <ul className="recent">
                {all.slice(0, 5).map((m) => (
                  <li key={m.id}>
                    <span className={`direction-icon ${m.direction}`}><Icon name={m.direction === "inbound" ? "received" : "sent"} size={14} /></span>
                    <div>
                      <p className="one-line">{m.message_text ?? `[${m.message_type}]`}</p>
                      <p className="muted">{m.direction === "inbound" ? "From" : "Reply to"} +{m.customer_wa_id} · {time.format(new Date(m.created_at))}</p>
                    </div>
                    <StatusBadge status={m.status} />
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </>
  );
}

function Stat({ icon, label, value, hint, bad }: { icon: IconName; label: string; value: number; hint: string; bad?: boolean }) {
  return (
    <div className={`card stat ${bad ? "bad" : ""}`}>
      <p className="stat-label"><Icon name={icon} size={16} />{label}</p>
      <p className="stat-value">{value.toLocaleString()}</p>
      <p className="muted">{hint}</p>
    </div>
  );
}

function Delivery({ counts }: { counts: Record<string, number> }) {
  const total = Object.values(counts).reduce((a, b) => a + b, 0);
  return (
    <section className="card">
      <h2>Reply delivery</h2>
      <p className="muted">Where each reply is now</p>
      {total === 0 ? (
        <p className="chart-empty muted">No replies in this period.</p>
      ) : (
        <ul className="delivery">
          {DELIVERY.map(([status, label]) => (
            <li key={status} className={status}>
              <span>{label}</span>
              <strong>{counts[status] ?? 0}</strong>
              <span className="track"><span style={{ width: `${((counts[status] ?? 0) / total) * 100}%` }} /></span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
