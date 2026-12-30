import { useCallback, useEffect, useState } from "react";
import { api, ApiError, errorText, type Business, type Me } from "./api";
import { Auth, AuthLayout, CheckInbox, CreateBusiness, FollowEmailLink, readEmailLink } from "./Auth";
import { Messages } from "./Messages";
import { Overview } from "./Overview";
import { Rules } from "./Rules";
import { Settings } from "./Settings";
import { PAGES, Shell, type Page } from "./Shell";
import { Button, ErrorNote } from "./ui";

const SLOW_MS = 4000;
const readPage = (): Page => PAGES.find((p) => location.hash === `#${p}`) ?? "overview";

export function App() {
  const [me, setMe] = useState<Me | null>();
  const [error, setError] = useState("");
  const [businessId, setBusinessId] = useState<string>();
  const [page, setPage] = useState(readPage);
  const [link, setLink] = useState(readEmailLink);
  const [notice, setNotice] = useState("");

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
    const onHash = () => {
      setPage(readPage());
      const next = readEmailLink();
      if (next) setLink(next);
      // Keeps the token out of the address bar and browser history.
      if (next) history.replaceState(null, "", location.pathname);
    };
    onHash();
    const onSignedOut = () => setMe(null);
    window.addEventListener("hashchange", onHash);
    window.addEventListener("signed-out", onSignedOut);
    return () => {
      window.removeEventListener("hashchange", onHash);
      window.removeEventListener("signed-out", onSignedOut);
    };
  }, [load]);

  async function followedLink(message: string) {
    setNotice(message);
    await load();
    setLink(null);
  }

  async function logout() {
    setNotice("");
    try {
      await api("/auth/logout", "POST");
      setMe(null);
      setBusinessId(undefined);
    } catch (e) {
      setError(errorText(e));
    }
  }

  if (link)
    return (
      <FollowEmailLink key={link.token} link={link} onDone={followedLink} onCancel={() => setLink(null)} />
    );
  if (error)
    return (
      <AuthLayout>
        <h1>Something went wrong</h1>
        <ErrorNote message={error} />
        <Button onClick={load}>Try again</Button>
      </AuthLayout>
    );
  if (me === undefined) return <Splash />;
  if (me === null) return <Auth notice={notice} onDone={load} />;
  if (me.must_verify_email) return <CheckInbox email={me.email} onDone={load} onLogout={logout} />;

  const business = me.businesses.find((b) => b.id === businessId) ?? me.businesses[0];
  if (!business) return <CreateBusiness name={me.name} onDone={load} onLogout={logout} />;

  const update = (next: Business) =>
    setMe({ ...me, businesses: me.businesses.map((b) => (b.id === next.id ? next : b)) });

  return (
    <Shell me={me} business={business} page={page} onBusiness={setBusinessId} onLogout={logout}>
      {page === "overview" && <Overview business={business} />}
      {page === "rules" && <Rules business={business} />}
      {page === "messages" && <Messages business={business} />}
      {page === "settings" && <Settings me={me} business={business} onSaved={update} />}
    </Shell>
  );
}

function Splash() {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), SLOW_MS);
    return () => clearTimeout(timer);
  }, []);
  return (
    <main className="splash" role="status">
      <span className="spinner" />
      <p className="muted">{slow ? "The server is waking up. This can take up to a minute." : "Loading…"}</p>
    </main>
  );
}
