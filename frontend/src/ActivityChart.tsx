import { useState, type KeyboardEvent } from "react";

export type Day = { date: Date; received: number; replies: number };

const short = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short" });
const long = new Intl.DateTimeFormat(undefined, { weekday: "short", day: "numeric", month: "short" });

/** Round axis steps (1, 2, 5, 10, 20...), about four of them. */
function axis(max: number) {
  let step = 1;
  for (let i = 0; step * 4 < max; i++) step = [1, 2, 5][i % 3] * 10 ** Math.floor(i / 3);
  const count = Math.max(1, Math.ceil(max / step));
  return Array.from({ length: count + 1 }, (_, i) => i * step);
}

export function ActivityChart({ days }: { days: Day[] }) {
  const [active, setActive] = useState<number>();
  const [asTable, setAsTable] = useState(false);
  const max = Math.max(...days.map((d) => Math.max(d.received, d.replies)));
  const ticks = axis(max);
  const top = ticks[ticks.length - 1];
  const labelEvery = Math.ceil(days.length / 6);
  // The range can shrink while a day is active.
  const day = active === undefined ? undefined : days[active];

  function onKey(e: KeyboardEvent) {
    const move = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (e.key === "Escape") setActive(undefined);
    if (!move) return;
    e.preventDefault();
    setActive(Math.min(days.length - 1, Math.max(0, (active ?? days.length - 1) + move)));
  }

  return (
    <section className="card">
      <div className="card-head">
        <div>
          <h2>Daily activity</h2>
          <p className="legend"><span className="key received" />Received<span className="key replies" />Replies sent</p>
        </div>
        {max > 0 && (
          <button type="button" className="link" onClick={() => setAsTable(!asTable)}>{asTable ? "Show chart" : "Show table"}</button>
        )}
      </div>
      {max === 0 ? (
        <p className="chart-empty muted">No messages in this period.</p>
      ) : asTable ? (
        <div className="chart-table">
          <table>
            <thead><tr><th>Day</th><th>Received</th><th>Replies sent</th></tr></thead>
            <tbody>
              {days.map((d) => <tr key={+d.date}><td>{long.format(d.date)}</td><td>{d.received}</td><td>{d.replies}</td></tr>)}
            </tbody>
          </table>
        </div>
      ) : (
        <div
          className="chart"
          role="group"
          tabIndex={0}
          aria-label="Messages received and replies sent per day. Use the left and right arrow keys to read each day."
          onKeyDown={onKey}
          onFocus={(e) => e.target.matches(":focus-visible") && setActive(days.length - 1)}
          onBlur={() => setActive(undefined)}
          onPointerLeave={() => setActive(undefined)}
        >
          {ticks.map((t) => (
            <div key={t} className="gridline" style={{ bottom: `${(t / top) * 100}%` }}><span>{t.toLocaleString()}</span></div>
          ))}
          <div className="bars">
            {days.map((d, i) => (
              <div key={+d.date} className={`day ${i === active ? "active" : ""}`} onPointerEnter={() => setActive(i)} onPointerDown={() => setActive(i)}>
                <span className="bar received" style={{ height: `${(d.received / top) * 100}%` }} />
                <span className="bar replies" style={{ height: `${(d.replies / top) * 100}%` }} />
                {(days.length - 1 - i) % labelEvery === 0 && <span className="day-label">{short.format(d.date)}</span>}
              </div>
            ))}
          </div>
          <div aria-live="polite">
            {day && active !== undefined && (
              // Shifts from left- to right-aligned across the plot, so it never leaves the card.
              <div className="chart-tip" style={{ left: `${((active + 0.5) / days.length) * 100}%`, transform: `translateX(-${((active + 0.5) / days.length) * 100}%)` }}>
                <p className="muted">{long.format(day.date)}</p>
                <p><span className="key received" /><strong>{day.received}</strong> received</p>
                <p><span className="key replies" /><strong>{day.replies}</strong> replies sent</p>
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
