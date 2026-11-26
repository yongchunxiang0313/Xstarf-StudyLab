import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Link } from "@tanstack/react-router";
import { KeyRound, LogIn, MailCheck, RotateCcw, ServerOff, UserPlus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { BrandMark } from "./brand";
import { api, ApiError, setCsrfToken, type AuthConfig, type Registration } from "./api";
import { Field } from "./shared";

type View = "sign-in" | "register" | "check-email" | "forgot" | "reset-sent";

const EMPTY: Registration = {
  displayName: "",
  username: "",
  email: "",
  phone: "",
  password: "",
  acceptTerms: false,
};

function Brand() {
  return (
    <div className="brand auth-brand">
      <BrandMark surface="light" />
      <span className="brand-type">
        Xstarf
        <span>
          StudyLab<span className="brand-dot">.</span>
        </span>
      </span>
    </div>
  );
}

export function AuthLayout({
  icon,
  title,
  children,
}: {
  icon: ReactNode;
  title: string;
  children: ReactNode;
}) {
  return (
    <div className="auth-page">
      <Brand />
      <section className="study-setup auth-card">
        <span className="setup-icon">{icon}</span>
        <h2>{title}</h2>
        {children}
      </section>
    </div>
  );
}

function ErrorText({ children }: { children: string }) {
  return (
    <p className="auth-error" role="alert">
      {children}
    </p>
  );
}

export function AuthScreen({ onSignedIn }: { onSignedIn: () => void }) {
  const [view, setView] = useState<View>("sign-in");
  const [config, setConfig] = useState<AuthConfig | null>(null);
  const [configState, setConfigState] = useState<"loading" | "ready" | "error">("loading");
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [form, setForm] = useState<Registration>(EMPTY);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const registrationOpen = config?.registrationOpen === true;
  const registrationClosed = config !== null && config.registrationOpen === false;

  useEffect(() => {
    api
      .authConfig()
      .then((next) => {
        setConfig(next);
        setConfigState("ready");
      })
      .catch(() => setConfigState("error"));
  }, []);

  function show(next: View, nextNotice = "") {
    setView(next);
    setError("");
    setNotice(nextNotice);
  }

  async function signIn(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const session = await api.login(identifier, password);
      setCsrfToken(session.csrfToken);
      onSignedIn();
    } catch (e) {
      if (e instanceof ApiError && e.code === "email_not_verified") {
        setForm({ ...EMPTY, email: identifier.includes("@") ? identifier : "" });
        setNotice(e.message);
        setView("check-email");
      } else {
        setError(e instanceof ApiError ? e.message : "Sign-in failed.");
      }
    } finally {
      setBusy(false);
    }
  }

  async function register(event: FormEvent) {
    event.preventDefault();
    if (!registrationOpen) {
      setError("Registration is closed on this server.");
      return;
    }
    if (password !== confirm) {
      setError("The two passwords do not match.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await api.register({ ...form, password });
      show(
        "check-email",
        "If this address can be used, a verification message is on its way. Open the link in it to activate the account, then sign in.",
      );
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "The account could not be created.");
    } finally {
      setBusy(false);
    }
  }

  async function resend(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.resendVerification(form.email);
      setNotice("If an unverified account uses this address, a new verification message was sent.");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "The message could not be requested.");
    } finally {
      setBusy(false);
    }
  }

  async function forgot(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.requestPasswordReset(identifier);
      show("reset-sent");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "The reset could not be requested.");
    } finally {
      setBusy(false);
    }
  }

  if (view === "check-email") {
    return (
      <AuthLayout icon={<MailCheck size={28} />} title="Check your email.">
        <p>{notice}</p>
        <form onSubmit={(e) => void resend(e)}>
          <Field label="Email address">
            <input
              type="email"
              required
              autoComplete="email"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
            />
          </Field>
          {error && <ErrorText>{error}</ErrorText>}
          <div className="form-actions">
            <Button type="button" variant="ghost" onClick={() => show("sign-in")}>
              Back to sign in
            </Button>
            <Button type="submit" disabled={busy}>
              {busy ? "Sending…" : "Resend verification email"}
            </Button>
          </div>
        </form>
      </AuthLayout>
    );
  }

  if (view === "forgot" || view === "reset-sent") {
    return (
      <AuthLayout icon={<KeyRound size={28} />} title="Reset your password.">
        {view === "reset-sent" ? (
          <>
            <p>
              If an account matches, a reset link is on its way. It expires after a short time and
              works once. Resetting signs the account out on every device.
            </p>
            <div className="form-actions">
              <Button type="button" onClick={() => show("sign-in")}>
                Back to sign in
              </Button>
            </div>
          </>
        ) : (
          <form onSubmit={(e) => void forgot(e)}>
            <p>Enter the email address or username of the account.</p>
            <Field label="Email or username">
              <input
                required
                autoFocus
                autoComplete="username"
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
              />
            </Field>
            {error && <ErrorText>{error}</ErrorText>}
            <div className="form-actions">
              <Button type="button" variant="ghost" onClick={() => show("sign-in")}>
                Back to sign in
              </Button>
              <Button type="submit" disabled={busy}>
                {busy ? "Sending…" : "Send reset link"}
              </Button>
            </div>
          </form>
        )}
      </AuthLayout>
    );
  }

  if (view === "register" && !registrationOpen) {
    return (
      <AuthLayout icon={<UserPlus size={28} />} title="Registration is closed.">
        <p>
          {configState === "loading"
            ? "Checking whether this server is accepting new accounts."
            : configState === "error"
              ? "StudyLab could not confirm whether registration is open. Account creation stays disabled until the server answers."
              : "This StudyLab server is not accepting new accounts. An administrator creates accounts. Existing accounts can still sign in or reset a password."}
        </p>
        <div className="form-actions">
          <Button type="button" variant="ghost" onClick={() => show("sign-in")}>
            Back to sign in
          </Button>
          <Button type="button" variant="ghost" onClick={() => show("forgot")}>
            Forgot password?
          </Button>
        </div>
      </AuthLayout>
    );
  }

  if (view === "register") {
    return (
      <AuthLayout icon={<UserPlus size={28} />} title="Create your account.">
        <p>
          Your courses and study history are stored on this StudyLab server, visible only to you.
        </p>
        <form onSubmit={(e) => void register(e)}>
          <Field label="Full name">
            <input
              required
              maxLength={100}
              autoComplete="name"
              value={form.displayName}
              onChange={(e) => setForm({ ...form, displayName: e.target.value })}
            />
          </Field>
          <Field label="Username" hint="3–30 lowercase letters, digits, or underscores.">
            <input
              required
              minLength={3}
              maxLength={30}
              autoComplete="username"
              value={form.username}
              onChange={(e) => setForm({ ...form, username: e.target.value })}
            />
          </Field>
          <Field label="Email address">
            <input
              type="email"
              required
              autoComplete="email"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
            />
          </Field>
          <Field
            label="Phone number (optional)"
            hint="International format, for example +1 555 010 0199. Not verified."
          >
            <input
              type="tel"
              autoComplete="tel"
              value={form.phone}
              onChange={(e) => setForm({ ...form, phone: e.target.value })}
            />
          </Field>
          <Field label="Password" hint={`At least ${config?.minPasswordLength ?? 10} characters.`}>
            <input
              type="password"
              required
              minLength={config?.minPasswordLength ?? 10}
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </Field>
          <Field label="Confirm password">
            <input
              type="password"
              required
              autoComplete="new-password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
            />
          </Field>
          <label className="auth-consent">
            <input
              type="checkbox"
              checked={form.acceptTerms}
              onChange={(e) => setForm({ ...form, acceptTerms: e.target.checked })}
            />
            <span>
              I agree to the <Link to="/terms">Terms of Service</Link> and{" "}
              <Link to="/privacy">Privacy Notice</Link>.
            </span>
          </label>
          {error && <ErrorText>{error}</ErrorText>}
          <div className="form-actions">
            <Button type="button" variant="ghost" onClick={() => show("sign-in")}>
              I already have an account
            </Button>
            <Button type="submit" disabled={busy || !form.acceptTerms}>
              {busy ? "Creating account…" : "Create account"}
            </Button>
          </div>
        </form>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout icon={<LogIn size={28} />} title="Welcome back.">
      <p>
        Your courses, materials, and study history are stored on this StudyLab server under your
        account.
      </p>
      <form onSubmit={(e) => void signIn(e)}>
        <Field label="Email or username">
          <input
            required
            autoFocus
            autoComplete="username"
            value={identifier}
            onChange={(e) => setIdentifier(e.target.value)}
          />
        </Field>
        <Field label="Password">
          <input
            type="password"
            required
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </Field>
        {error && <ErrorText>{error}</ErrorText>}
        <div className="form-actions">
          <Button type="button" variant="ghost" onClick={() => show("forgot")}>
            Forgot password?
          </Button>
          <Button type="submit" disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
          </Button>
        </div>
      </form>
      <p className="material-hint auth-note">
        <button type="button" className="auth-text-button" onClick={() => show("register")}>
          Sign up
        </button>
        {" · "}
        <button
          type="button"
          className="auth-text-button"
          onClick={() =>
            show(
              "check-email",
              "Enter the email address of the account. If it is still waiting for verification, a new link is sent.",
            )
          }
        >
          Resend verification email
        </button>
      </p>
      {registrationClosed ? (
        <p className="material-hint auth-note">
          New accounts are not being accepted. Sign up explains why.
        </p>
      ) : null}
    </AuthLayout>
  );
}

export function ServerUnavailable({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <AuthLayout icon={<ServerOff size={28} />} title="StudyLab is unavailable.">
      <p>{message} Your data is stored on the server and has not been changed.</p>
      <Button onClick={onRetry}>
        <RotateCcw />
        Try again
      </Button>
    </AuthLayout>
  );
}
