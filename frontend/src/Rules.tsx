import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, errorText, type Account, type Business, type Rule, type RuleInput } from "./api";
import { Button, EmptyState, ErrorNote, IconButton, Modal, PageHeader, SearchField, Segmented, Skeleton, toast } from "./ui";

type Show = "all" | "on" | "off";

export function Rules({ business }: { business: Business }) {
  const base = `/businesses/${business.id}`;
  const [rules, setRules] = useState<Rule[]>();
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState<Rule | "new">();
  const [deleting, setDeleting] = useState<Rule>();
  const [busy, setBusy] = useState<string>();
  const [query, setQuery] = useState("");
  const [show, setShow] = useState<Show>("all");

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

  async function change(id: string, action: () => Promise<unknown>, done: string) {
    setBusy(id);
    try {
      await action();
      await load();
      toast(done);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(undefined);
    }
  }

  const toggle = ({ id, ...rule }: Rule) =>
    change(id, () => api(`${base}/rules/${id}`, "PUT", { ...rule, is_active: !rule.is_active }), rule.is_active ? "Rule turned off" : "Rule turned on");

  const needle = query.trim().toLowerCase();
  const found = rules?.filter(
    (r) =>
      (show === "all" || r.is_active === (show === "on")) &&
      `${r.trigger_value} ${r.response_message}`.toLowerCase().includes(needle),
  );
  const canAdd = accounts.length > 0;

  return (
    <>
      <PageHeader title="Rules" text="Exact matches are checked first, then “contains” rules. If several match, the oldest one replies.">
        {canAdd && <Button variant="primary" icon="plus" onClick={() => setEditing("new")}>Add rule</Button>}
      </PageHeader>
      <ErrorNote message={error} onRetry={load} />
      {!rules && !error && <Skeleton rows={6} />}
      {rules && !canAdd && (
        <div className="card">
          <EmptyState icon="phone" title="No WhatsApp number connected" text="Rules need a connected number. Ask your administrator to connect one to this business." />
        </div>
      )}
      {rules?.length === 0 && canAdd && (
        <div className="card">
          <EmptyState icon="rules" title="No rules yet" text="Add one to start replying automatically.">
            <Button variant="primary" icon="plus" onClick={() => setEditing("new")}>Add rule</Button>
          </EmptyState>
        </div>
      )}
      {rules && found && rules.length > 0 && (
        <>
          <div className="toolbar">
            <SearchField label="Search rules" value={query} onChange={setQuery} />
            <Segmented label="Show" value={show} onChange={setShow} options={[["all", "All"], ["on", "On"], ["off", "Off"]]} />
          </div>
          <div className="card table">
            {found.length === 0 ? (
              <EmptyState icon="search" title="No matches" text="Try a different search or filter.">
                <Button onClick={() => { setQuery(""); setShow("all"); }}>Clear filters</Button>
              </EmptyState>
            ) : (
              <ul className="rules">
                {found.map((rule) => (
                  <li key={rule.id} className={rule.is_active ? "" : "off"}>
                    <div className="trigger">
                      <p className="muted">{rule.trigger_type === "exact_match" ? "Message is" : "Message contains"}</p>
                      <p className="bubble in">{rule.trigger_value}</p>
                    </div>
                    <div className="reply">
                      <p className="muted">Reply</p>
                      <p className="bubble out">{rule.response_message}</p>
                    </div>
                    <div className="actions">
                      <label className="switch">
                        <input type="checkbox" role="switch" aria-label={`Rule for ${rule.trigger_value}`} checked={rule.is_active} disabled={busy === rule.id} onChange={() => toggle(rule)} />
                        {rule.is_active ? "On" : "Off"}
                      </label>
                      <IconButton icon="edit" label="Edit" aria-label={`Edit rule for ${rule.trigger_value}`} onClick={() => setEditing(rule)} />
                      <IconButton icon="trash" label="Delete" aria-label={`Delete rule for ${rule.trigger_value}`} onClick={() => setDeleting(rule)} />
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
      {deleting && (
        <Modal title="Delete this rule?" onClose={() => setDeleting(undefined)}>
          {(close) => (
            <>
              <p>Messages matching <strong>{deleting.trigger_value}</strong> will no longer get this reply. This can't be undone.</p>
              <div className="modal-actions">
                <Button onClick={close}>Keep rule</Button>
                <Button
                  variant="danger"
                  busy={busy === deleting.id}
                  onClick={async () => {
                    await change(deleting.id, () => api(`${base}/rules/${deleting.id}`, "DELETE"), "Rule deleted");
                    close();
                  }}
                >
                  Delete rule
                </Button>
              </div>
            </>
          )}
        </Modal>
      )}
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
  const [form, setForm] = useState<RuleInput>({
    phone_number_id: rule?.phone_number_id ?? accounts[0].phone_number_id,
    trigger_type: rule?.trigger_type ?? "exact_match",
    trigger_value: rule?.trigger_value ?? "",
    response_message: rule?.response_message ?? "",
    is_active: rule?.is_active ?? true,
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (changes: Partial<RuleInput>) => setForm({ ...form, ...changes });

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await save(form);
      await onSaved();
      toast(rule ? "Rule saved" : "Rule added");
      onClose();
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  }

  return (
    <Modal title={rule ? "Edit rule" : "Add rule"} onClose={onClose}>
      {(close) => (
        <form onSubmit={submit}>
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
          <ErrorNote message={error} />
          <div className="modal-actions">
            <Button type="button" onClick={close}>Cancel</Button>
            <Button variant="primary" busy={busy}>Save rule</Button>
          </div>
        </form>
      )}
    </Modal>
  );
}
