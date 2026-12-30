import { useEffect, useRef, useState, type ReactNode } from "react";
import type { Business, Me } from "./api";
import { Icon, IconButton, initials, Popover, Toasts, type IconName } from "./ui";
import { usePoll, type MessagePage } from "./usePoll";

export const PAGES = ["overview", "rules", "messages", "settings"] as const;
export type Page = (typeof PAGES)[number];

const COLLAPSED_KEY = "sidebar-collapsed";
const ALERTS_MS = 60_000;
const when = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

type ShellProps = {
  me: Me;
  business: Business;
  page: Page;
  onBusiness: (id: string) => void;
  onLogout: () => void;
  children: ReactNode;
};

export function Shell({ me, business, page, onBusiness, onLogout, children }: ShellProps) {
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem(COLLAPSED_KEY) === "1");
  const [drawer, setDrawer] = useState(false);
  const closeButton = useRef<HTMLButtonElement>(null);
  const menuButton = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    document.title = `${page[0].toUpperCase()}${page.slice(1)} · ${business.business_name}`;
  }, [page, business.business_name]);

  // On small screens the sidebar is a drawer over the page.
  useEffect(() => {
    if (!drawer) return;
    closeButton.current?.focus();
    const close = () => setDrawer(false);
    const escape = (e: KeyboardEvent) => e.key === "Escape" && close();
    const wide = matchMedia("(min-width: 901px)");
    wide.addEventListener("change", close);
    document.addEventListener("keydown", escape);
    return () => {
      wide.removeEventListener("change", close);
      document.removeEventListener("keydown", escape);
      requestAnimationFrame(() => menuButton.current?.focus());
    };
  }, [drawer]);

  function toggleCollapsed() {
    localStorage.setItem(COLLAPSED_KEY, collapsed ? "0" : "1");
    setCollapsed(!collapsed);
  }

  return (
    <div className={`shell ${collapsed ? "collapsed" : ""} ${drawer ? "drawer-open" : ""}`}>
      <aside className="sidebar">
        <div className="workspace">
          <span className="avatar square" aria-hidden="true">{initials(business.business_name)}</span>
          {me.businesses.length > 1 ? (
            <select aria-label="Business" value={business.id} onChange={(e) => onBusiness(e.target.value)}>
              {me.businesses.map((b) => <option key={b.id} value={b.id}>{b.business_name}</option>)}
            </select>
          ) : (
            <strong className="workspace-name">{business.business_name}</strong>
          )}
          <button ref={closeButton} type="button" className="icon-btn drawer-only" aria-label="Close menu" onClick={() => setDrawer(false)}>
            <Icon name="close" />
          </button>
        </div>
        <nav aria-label="Main">
          {PAGES.map((p) => (
            <a key={p} href={`#${p}`} aria-current={p === page ? "page" : undefined} data-tip={collapsed ? p : undefined} onClick={() => setDrawer(false)}>
              <Icon name={p as IconName} />
              <span>{p}</span>
            </a>
          ))}
        </nav>
      </aside>
      <div className="scrim" onClick={() => setDrawer(false)} />
      <div className="content" inert={drawer}>
        <header className="topbar">
          <button ref={menuButton} type="button" className="icon-btn menu-btn" aria-label="Open menu" onClick={() => setDrawer(true)}>
            <Icon name="menu" />
          </button>
          <IconButton className="collapse-btn" icon="sidebar" label={collapsed ? "Expand sidebar" : "Collapse sidebar"} aria-expanded={!collapsed} onClick={toggleCollapsed} />
          <span className="crumb">{page}</span>
          <div className="topbar-end">
            <Notifications key={business.id} businessId={business.id} />
            <Popover label="Your account" className="profile-btn" trigger={<span className="avatar">{initials(me.name)}</span>}>
              {() => (
                <>
                  <div className="profile">
                    <strong>{me.name}</strong>
                    <span className="muted">{me.email}</span>
                  </div>
                  <button type="button" className="menu-item" onClick={onLogout}><Icon name="logout" size={16} />Log out</button>
                </>
              )}
            </Popover>
          </div>
        </header>
        {/* The key remounts the page, so one business's data never shows under another. */}
        <main key={business.id}>{children}</main>
      </div>
      <Toasts />
    </div>
  );
}

/** Replies that failed among the latest messages. "Seen" is remembered in this browser. */
function Notifications({ businessId }: { businessId: string }) {
  const seenKey = `alerts-seen-${businessId}`;
  const { data, error } = usePoll<MessagePage>(`/businesses/${businessId}/messages?limit=50`, ALERTS_MS);
  const [seen, setSeen] = useState(() => localStorage.getItem(seenKey) ?? "");
  const failed = data?.messages.filter((m) => m.status === "failed") ?? [];
  const unread = failed.filter((m) => m.created_at > seen).length;

  function markSeen() {
    if (!failed.length) return;
    localStorage.setItem(seenKey, failed[0].created_at);
    setSeen(failed[0].created_at);
  }

  return (
    <Popover
      label={unread ? `Notifications, ${unread} new` : "Notifications"}
      className="icon-btn"
      onOpen={markSeen}
      trigger={<><Icon name="bell" />{unread > 0 && <span className="dot" />}</>}
    >
      {(close) => (
        <div className="alerts">
          <h2>Notifications</h2>
          {failed.length === 0 && (
            <p className="muted">
              {error ? "Notifications could not be loaded." : data ? "Nothing needs your attention. Failed replies show up here." : "Loading…"}
            </p>
          )}
          <ul>
            {failed.slice(0, 5).map((m) => (
              <li key={m.id}>
                <Icon name="alert" size={16} />
                <div>
                  <p>Reply to +{m.customer_wa_id} failed</p>
                  <p className="muted">{when.format(new Date(m.created_at))}</p>
                </div>
              </li>
            ))}
          </ul>
          {failed.length > 0 && <a className="link" href="#messages" onClick={close}>Open messages</a>}
        </div>
      )}
    </Popover>
  );
}
