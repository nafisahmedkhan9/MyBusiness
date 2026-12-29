import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { api, errorText, type Account, type Business, type Rule, type RuleInput } from "./api";

export function Rules({ business }: { business: Business }) {
  const base = `/businesses/${business.id}`;
  const [rules, setRules] = useState<Rule[]>();
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState<Rule | "new">();
  const [deleting, setDeleting] = useState<string>();
  const [busy, setBusy] = useState<string>();

  const load = useCallback(async () => {
    try {
      const [nextRules, nextAccounts] = await Promise.all([
        api<Rule[]>(`${base}/rules`),
        api<Account[]>(`${base}/whatsapp-accounts`),
      ]);
      setRules(nextRules);
      setAccounts(nextAccounts);
      setError("");
    } catch (e) {
      setError(errorText(e));
    }
  }, [base]);
  useEffect(() => void load(), [load]);

  async function change(id: string, action: () => Promise<unknown>) {
    setBusy(id);
    try {
      await action();
      await load();
      setDeleting(undefined);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(undefined);
    }
  }

  const toggle = ({ id, ...rule }: Rule) =>
    change(id, () => api(`${base}/rules/${id}`, "PUT", { ...rule, is_active: !rule.is_active }));

  return (
    <>
      <div className="heading">
        <h1>Rules</h1>
        {accounts.length > 0 && (
          <button className="primary" onClick={() => setEditing("new")}>Add rule</button>
        )}
      </div>
      <p className="muted">
        Exact matches are checked first, then “contains” rules. If several match, the oldest one replies.
      </p>
      {error && <p className="error" role="alert">{error}</p>}
      {!rules && !error && <p className="muted">Loading…</p>}
      {rules && accounts.length === 0 && (
        <p className="notice">No WhatsApp number is connected to this business yet. Rules need a connected number.</p>
      )}
      {rules?.length === 0 && accounts.length > 0 && (
        <p className="notice">No rules yet. Add one to start replying automatically.</p>
      )}
      <ul className="rules">
        {rules?.map((rule) => (
          <li key={rule.id} className={rule.is_active ? "" : "off"}>
            <div className="exchange">
              <p className="when">{rule.trigger_type === "exact_match" ? "Message is" : "Message contains"}</p>
              <p className="bubble in">{rule.trigger_value}</p>
              <p className="when">Reply</p>
              <p className="bubble out">{rule.response_message}</p>
            </div>
            <div className="actions">
              {deleting === rule.id ? (
                <>
                  <span>Delete this rule?</span>
                  <button className="danger" disabled={busy === rule.id} onClick={() => change(rule.id, () => api(`${base}/rules/${rule.id}`, "DELETE"))}>Delete</button>
                  <button onClick={() => setDeleting(undefined)}>Keep</button>
                </>
              ) : (
                <>
                  <label className="switch">
                    <input type="checkbox" role="switch" aria-label={`Rule for ${rule.trigger_value}`} checked={rule.is_active} disabled={busy === rule.id} onChange={() => toggle(rule)} />
                    {rule.is_active ? "On" : "Off"}
                  </label>
                  <button className="quiet" aria-label={`Edit rule for ${rule.trigger_value}`} onClick={() => setEditing(rule)}>Edit</button>
                  <button className="quiet" aria-label={`Delete rule for ${rule.trigger_value}`} onClick={() => setDeleting(rule.id)}>Delete</button>
                </>
              )}
            </div>
          </li>
        ))}
      </ul>
      {editing && (
        <RuleDialog
          rule={editing === "new" ? undefined : editing}
          accounts={accounts}
          save={(input) =>
            editing === "new"
              ? api(`${base}/rules`, "POST", input)
              : api(`${base}/rules/${editing.id}`, "PUT", input)
          }
          onClose={() => setEditing(undefined)}
          onSaved={load}
        />
      )}
    </>
  );
}

type DialogProps = {
  rule?: Rule;
  accounts: Account[];
  save: (input: RuleInput) => Promise<unknown>;
  onClose: () => void;
  onSaved: () => Promise<void>;
};

function RuleDialog({ rule, accounts, save, onClose, onSaved }: DialogProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [form, setForm] = useState<RuleInput>({
    phone_number_id: rule?.phone_number_id ?? accounts[0].phone_number_id,
    trigger_type: rule?.trigger_type ?? "exact_match",
    trigger_value: rule?.trigger_value ?? "",
    response_message: rule?.response_message ?? "",
    is_active: rule?.is_active ?? true,
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal();
  }, []);
  const set = (changes: Partial<RuleInput>) => setForm({ ...form, ...changes });

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await save(form);
      await onSaved();
      onClose();
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  }

  return (
    <dialog ref={dialog} onClose={onClose} aria-labelledby="rule-title">
      <form onSubmit={submit}>
        <h2 id="rule-title">{rule ? "Edit rule" : "Add rule"}</h2>
        {accounts.length > 1 && (
          <label>
            WhatsApp number
            <select value={form.phone_number_id} onChange={(e) => set({ phone_number_id: e.target.value })}>
              {accounts.map((a) => (
                <option key={a.id} value={a.phone_number_id}>{a.display_phone_number ?? `ID ${a.phone_number_id}`}</option>
              ))}
            </select>
          </label>
        )}
        <label>
          When the customer's message
          <select value={form.trigger_type} onChange={(e) => set({ trigger_type: e.target.value as RuleInput["trigger_type"] })}>
            <option value="exact_match">is exactly</option>
            <option value="contains">contains the word or phrase</option>
          </select>
        </label>
        <label>
          Trigger text
          <input value={form.trigger_value} onChange={(e) => set({ trigger_value: e.target.value })} maxLength={200} required />
          <small>Capital letters and extra spaces don't matter</small>
        </label>
        <label>
          Reply with
          <textarea rows={5} value={form.response_message} onChange={(e) => set({ response_message: e.target.value })} maxLength={4096} required />
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <div className="buttons">
          <button type="button" onClick={() => dialog.current?.close()}>Cancel</button>
          <button className="primary" disabled={busy}>Save rule</button>
        </div>
      </form>
    </dialog>
  );
}
