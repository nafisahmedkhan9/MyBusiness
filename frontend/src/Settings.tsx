import { useEffect, useState, type FormEvent } from "react";
import { api, errorText, type Account, type Business } from "./api";

type Props = { business: Business; onSaved: (business: Business) => void };

export function Settings({ business, onSaved }: Props) {
  const [name, setName] = useState(business.business_name);
  const [fallback, setFallback] = useState(business.fallback_message ?? "");
  const [accounts, setAccounts] = useState<Account[]>();
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<Account[]>(`/businesses/${business.id}/whatsapp-accounts`)
      .then(setAccounts)
      .catch((e) => setError(errorText(e)));
  }, [business.id]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setSaved(false);
    setError("");
    try {
      onSaved(
        await api<Business>(`/businesses/${business.id}`, "PUT", {
          business_name: name,
          fallback_message: fallback,
        }),
      );
      setSaved(true);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <h1>Settings</h1>
      <form className="panel" onSubmit={submit} onChange={() => setSaved(false)}>
        <label>
          Business name
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={100} required />
        </label>
        <label>
          Reply when no rule matches
          <textarea rows={3} value={fallback} onChange={(e) => setFallback(e.target.value)} maxLength={4096} />
          <small>Leave empty to send nothing</small>
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <div className="buttons">
          <span role="status">{saved && "Saved"}</span>
          <button className="primary" disabled={busy}>Save settings</button>
        </div>
      </form>
      <h2>WhatsApp numbers</h2>
      {accounts?.length === 0 && <p className="notice">No number is connected yet.</p>}
      <ul className="numbers">
        {accounts?.map((a) => (
          <li key={a.id}>
            <span>{a.display_phone_number ?? `Phone number ID ${a.phone_number_id}`}</span>
            <span className={`status ${a.connection_status}`}>{a.connection_status}</span>
          </li>
        ))}
      </ul>
    </>
  );
}
