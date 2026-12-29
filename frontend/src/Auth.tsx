import { useState, type FormEvent } from "react";
import { api, errorText } from "./api";

function useSubmit(action: () => Promise<unknown>, onDone: () => Promise<void>) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await action();
      await onDone();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, setError, submit };
}

export function Auth({ onDone }: { onDone: () => Promise<void> }) {
  const [isSignup, setIsSignup] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const { busy, error, setError, submit } = useSubmit(
    () =>
      isSignup
        ? api("/auth/signup", "POST", { name, email, password })
        : api("/auth/login", "POST", { email, password }),
    onDone,
  );

  return (
    <main className="narrow">
      <h1>{isSignup ? "Create your account" : "Log in"}</h1>
      <p className="muted">Set up automatic WhatsApp replies for your business.</p>
      <form onSubmit={submit}>
        {isSignup && (
          <label>
            Your name
            <input value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" maxLength={100} required />
          </label>
        )}
        <label>
          Email
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required />
        </label>
        <label>
          Password
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete={isSignup ? "new-password" : "current-password"}
            minLength={isSignup ? 10 : undefined}
            maxLength={128}
            required
          />
          {isSignup && <small>At least 10 characters</small>}
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={busy}>{isSignup ? "Create account" : "Log in"}</button>
      </form>
      <button
        className="quiet"
        onClick={() => {
          setIsSignup(!isSignup);
          setPassword("");
          setError("");
        }}
      >
        {isSignup ? "I already have an account" : "Create an account"}
      </button>
    </main>
  );
}

type CreateProps = { name: string; onDone: () => Promise<void>; onLogout: () => void };

export function CreateBusiness({ name, onDone, onLogout }: CreateProps) {
  const [businessName, setBusinessName] = useState("");
  const { busy, error, submit } = useSubmit(
    () => api("/businesses", "POST", { business_name: businessName }),
    onDone,
  );
  return (
    <main className="narrow">
      <h1>Welcome, {name}</h1>
      <p className="muted">
        Add your business to get started. If it is already set up, ask your administrator for access, then{" "}
        <button className="link" onClick={onDone}>check again</button>.
      </p>
      <form onSubmit={submit}>
        <label>
          Business name
          <input value={businessName} onChange={(e) => setBusinessName(e.target.value)} autoComplete="organization" maxLength={100} required />
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={busy}>Add business</button>
      </form>
      <button className="quiet" onClick={onLogout}>Log out</button>
    </main>
  );
}
