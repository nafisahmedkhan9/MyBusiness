import { useCallback, useEffect, useState } from "react";
import { api, ApiError, errorText, type Business, type Me } from "./api";
import { Auth, CreateBusiness } from "./Auth";
import { Messages } from "./Messages";
import { Rules } from "./Rules";
import { Settings } from "./Settings";

const TABS = ["rules", "messages", "settings"] as const;
type Tab = (typeof TABS)[number];
const readTab = (): Tab => TABS.find((t) => location.hash === `#${t}`) ?? "rules";

export function App() {
  const [me, setMe] = useState<Me | null>();
  const [error, setError] = useState("");
  const [businessId, setBusinessId] = useState<string>();
  const [tab, setTab] = useState(readTab);

  const load = useCallback(async () => {
    setError("");
    try {
      setMe(await api<Me>("/me"));
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) setMe(null);
      else setError(errorText(e));
    }
  }, []);

  useEffect(() => {
    load();
    const onHash = () => setTab(readTab());
    const onSignedOut = () => setMe(null);
    window.addEventListener("hashchange", onHash);
    window.addEventListener("signed-out", onSignedOut);
    return () => {
      window.removeEventListener("hashchange", onHash);
      window.removeEventListener("signed-out", onSignedOut);
    };
  }, [load]);

  async function logout() {
    try {
      await api("/auth/logout", "POST");
      setMe(null);
      setBusinessId(undefined);
    } catch (e) {
      setError(errorText(e));
    }
  }

  if (error)
    return (
      <main className="narrow">
        <p className="error" role="alert">{error}</p>
        <button onClick={load}>Try again</button>
      </main>
    );
  if (me === undefined) return <main className="narrow muted">Loading…</main>;
  if (me === null) return <Auth onDone={load} />;

  const business = me.businesses.find((b) => b.id === businessId) ?? me.businesses[0];
  if (!business) return <CreateBusiness name={me.name} onDone={load} onLogout={logout} />;

  const update = (next: Business) =>
    setMe({ ...me, businesses: me.businesses.map((b) => (b.id === next.id ? next : b)) });

  return (
    <>
      <header className="top">
        <div className="top-row">
          {me.businesses.length > 1 ? (
            <select
              className="business"
              aria-label="Business"
              value={business.id}
              onChange={(e) => setBusinessId(e.target.value)}
            >
              {me.businesses.map((b) => (
                <option key={b.id} value={b.id}>{b.business_name}</option>
              ))}
            </select>
          ) : (
            <strong className="business">{business.business_name}</strong>
          )}
          <span className="account">
            <span className="email">{me.email}</span>
            <button className="quiet" onClick={logout}>Log out</button>
          </span>
        </div>
        <nav aria-label="Main">
          {TABS.map((t) => (
            <a key={t} href={`#${t}`} aria-current={t === tab ? "page" : undefined}>{t}</a>
          ))}
        </nav>
      </header>
      {/* The key remounts the page, so one business's data never shows under another. */}
      <main key={business.id}>
        {tab === "rules" && <Rules business={business} />}
        {tab === "messages" && <Messages business={business} />}
        {tab === "settings" && <Settings business={business} onSaved={update} />}
      </main>
    </>
  );
}
