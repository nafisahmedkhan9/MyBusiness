import { useEffect, useState, type FormEvent } from "react";
import { api, errorText, type Account, type Business, type Me } from "./api";
import { Button, EmptyState, ErrorNote, PageHeader, Skeleton, StatusBadge, toast } from "./ui";

type Props = { me: Me; business: Business; onSaved: (business: Business) => void };

export function Settings({ me, business, onSaved }: Props) {
  const [name, setName] = useState(business.business_name);
  const [fallback, setFallback] = useState(business.fallback_message ?? "");
  const [accounts, setAccounts] = useState<Account[]>();
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<Account[]>(`/businesses/${business.id}/whatsapp-accounts`)
      .then(setAccounts)
      .catch((e) => setLoadError(errorText(e)));
  }, [business.id]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      onSaved(
        await api<Business>(`/businesses/${business.id}`, "PUT", {
          business_name: name,
          fallback_message: fallback,
        }),
      );
      toast("Settings saved");
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  const changed = name !== business.business_name || fallback !== (business.fallback_message ?? "");

  return (
    <>
      <PageHeader title="Settings" text="Your business details, connected numbers and account." />
      <section className="setting">
        <div>
          <h2>Business</h2>
          <p className="muted">The fallback reply goes out when a text message matches none of your rules.</p>
        </div>
        <form className="card" onSubmit={submit}>
          <label>
            Business name
            <input value={name} onChange={(e) => setName(e.target.value)} maxLength={100} required />
          </label>
          <label>
            Reply when no rule matches
            <textarea rows={4} value={fallback} onChange={(e) => setFallback(e.target.value)} maxLength={4096} />
            <small>Leave empty to send nothing</small>
          </label>
          <ErrorNote message={error} />
          <div className="form-foot">
            {changed && <span className="muted">Unsaved changes</span>}
            <Button variant="primary" busy={busy}>Save settings</Button>
          </div>
        </form>
      </section>
      <section className="setting">
        <div>
          <h2>WhatsApp numbers</h2>
          <p className="muted">Numbers that receive messages and send replies for this business.</p>
        </div>
        {accounts ? (
          <div className="card">
            {accounts.length === 0 && (
              <EmptyState icon="phone" title="No number connected" text="Ask your administrator to connect one to this business." />
            )}
            <ul className="numbers">
              {accounts.map((a) => (
                <li key={a.id}>
                  <span>{a.display_phone_number ?? `Phone number ID ${a.phone_number_id}`}</span>
                  <StatusBadge status={a.connection_status} />
                </li>
              ))}
            </ul>
          </div>
        ) : loadError ? <ErrorNote message={loadError} /> : <Skeleton rows={1} />}
      </section>
      <section className="setting">
        <div>
          <h2>Your account</h2>
          <p className="muted">To change your password, log out and choose “Forgot your password?”.</p>
          <p className="muted"><a className="link" href="/privacy.html">Privacy policy</a> · <a className="link" href="/data-deletion.html">Delete your data</a></p>
        </div>
        <dl className="card">
          <div><dt>Name</dt><dd>{me.name}</dd></div>
          <div><dt>Email</dt><dd>{me.email}</dd></div>
        </dl>
      </section>
    </>
  );
}
