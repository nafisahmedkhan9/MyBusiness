import { useState, type FormEvent, type ReactNode } from "react";
import { api, errorText } from "./api";
import { Button, ErrorNote, Icon } from "./ui";

/** The signed-out frame: the form, and on wide screens an example of what the product does. */
export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="auth">
      <main className="auth-form">
        <p className="brand"><span className="brand-mark"><Icon name="rules" size={16} /></span>WhatsApp auto-replies</p>
        {children}
        <p className="muted auth-legal"><a className="link" href="/privacy.html">Privacy policy</a></p>
      </main>
      <div className="auth-side" aria-hidden="true">
        <div className="sample">
          <p className="muted">When a message contains</p>
          <p className="bubble in">price</p>
          <p className="muted">Reply straight away</p>
          <p className="bubble out">Thanks for asking! Which service would you like a price for?</p>
        </div>
      </div>
    </div>
  );
}

function useSubmit(action: () => Promise<unknown>, onDone: () => Promise<void> | void) {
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

export type EmailLink = { kind: "verify" | "reset"; token: string };

/** Emailed links look like /#reset=TOKEN. */
export function readEmailLink(): EmailLink | null {
  const match = /^#(verify|reset)=([\w-]+)$/.exec(location.hash);
  return match && { kind: match[1] as EmailLink["kind"], token: match[2] };
}

export function Auth({ notice, onDone }: { notice: string; onDone: () => Promise<void> }) {
  const [isSignup, setIsSignup] = useState(false);
  const [forgot, setForgot] = useState(false);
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

  if (forgot) return <ForgotPassword initialEmail={email} onBack={() => setForgot(false)} />;

  return (
    <AuthLayout>
      {notice && <p className="notice" role="status">{notice}</p>}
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
        <ErrorNote message={error} />
        <Button variant="primary" busy={busy}>{isSignup ? "Create account" : "Log in"}</Button>
      </form>
      {!isSignup && (
        <button
          className="btn btn-ghost"
          onClick={() => {
            setForgot(true);
            setPassword("");
            setError("");
          }}
        >
          Forgot your password?
        </button>
      )}
      <button
        className="btn btn-ghost"
        onClick={() => {
          setIsSignup(!isSignup);
          setPassword("");
          setError("");
        }}
      >
        {isSignup ? "I already have an account" : "Create an account"}
      </button>
    </AuthLayout>
  );
}

function ForgotPassword({ initialEmail, onBack }: { initialEmail: string; onBack: () => void }) {
  const [email, setEmail] = useState(initialEmail);
  const [sent, setSent] = useState(false);
  const { busy, error, submit } = useSubmit(
    () => api("/auth/forgot-password", "POST", { email }),
    () => setSent(true),
  );
  return (
    <AuthLayout>
      <h1>Reset your password</h1>
      {sent ? (
        <p role="status">
          If {email} has an account, a reset link is on its way. It works for 1 hour. Check your spam folder too.
        </p>
      ) : (
        <form onSubmit={submit}>
          <label>
            Email
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required />
          </label>
          <ErrorNote message={error} />
          <Button variant="primary" busy={busy}>Send reset link</Button>
        </form>
      )}
      <button className="btn btn-ghost" onClick={onBack}>Back to log in</button>
    </AuthLayout>
  );
}

type LinkProps = { link: EmailLink; onDone: (notice: string) => Promise<void>; onCancel: () => void };

export function FollowEmailLink({ link, onDone, onCancel }: LinkProps) {
  const [password, setPassword] = useState("");
  const isReset = link.kind === "reset";
  const { busy, error, submit } = useSubmit(
    () =>
      isReset
        ? api("/auth/reset-password", "POST", { token: link.token, password })
        : api("/auth/verify-email", "POST", { token: link.token }),
    () => onDone(isReset ? "Password changed. Log in with your new password." : "Email confirmed."),
  );
  // Confirming takes a click, because some mail scanners open links and would use them up.
  return (
    <AuthLayout>
      <h1>{isReset ? "Choose a new password" : "Confirm your email"}</h1>
      {!isReset && <p className="muted">Only continue if you created this account.</p>}
      <form onSubmit={submit}>
        {isReset && (
          <label>
            New password
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="new-password"
              minLength={10}
              maxLength={128}
              required
            />
            <small>At least 10 characters. You will be logged out on every device.</small>
          </label>
        )}
        <ErrorNote message={error} />
        <Button variant="primary" busy={busy}>{isReset ? "Change password" : "Confirm email"}</Button>
      </form>
      <button className="btn btn-ghost" onClick={onCancel}>Go to the dashboard</button>
    </AuthLayout>
  );
}

type CheckInboxProps = { email: string; onDone: () => Promise<void>; onLogout: () => void };

export function CheckInbox({ email, onDone, onLogout }: CheckInboxProps) {
  const [sent, setSent] = useState(false);
  const { busy, error, submit } = useSubmit(
    () => {
      setSent(false);
      return api("/auth/resend-verification", "POST");
    },
    () => setSent(true),
  );
  return (
    <AuthLayout>
      <h1>Confirm your email</h1>
      <p>
        Open the link we emailed to <strong>{email}</strong>, then{" "}
        <button className="link" onClick={onDone}>check again</button>.
      </p>
      <p className="muted">Nothing there? Check your spam folder, or send a new link.</p>
      <form onSubmit={submit}>
        <ErrorNote message={error} />
        {sent && <p className="notice" role="status">A new link is on its way.</p>}
        <Button variant="primary" busy={busy}>Send a new link</Button>
      </form>
      <button className="btn btn-ghost" onClick={onLogout}>Log out</button>
    </AuthLayout>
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
    <AuthLayout>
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
        <ErrorNote message={error} />
        <Button variant="primary" busy={busy}>Add business</Button>
      </form>
      <button className="btn btn-ghost" onClick={onLogout}>Log out</button>
    </AuthLayout>
  );
}
