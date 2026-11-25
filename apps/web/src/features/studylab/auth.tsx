import { useEffect, useState, type FormEvent } from "react";
import { GraduationCap, LogIn, RotateCcw, ServerOff, UserPlus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { api, ApiError, setCsrfToken } from "./api";
import { Field } from "./shared";

function Brand() {
  return (
    <div className="brand auth-brand">
      <span className="brand-symbol">
        <GraduationCap size={25} />
      </span>
      <span className="brand-type">
        Xstarf
        <span>
          StudyLab<span className="brand-dot">.</span>
        </span>
      </span>
    </div>
  );
}

export function AuthScreen({ onSignedIn }: { onSignedIn: () => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [registrationOpen, setRegistrationOpen] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api
      .authConfig()
      .then((config) => setRegistrationOpen(config.registrationOpen))
      .catch(() => setRegistrationOpen(false));
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const session =
        mode === "login"
          ? await api.login(email, password)
          : await api.register(email, password, name);
      setCsrfToken(session.csrfToken);
      onSignedIn();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Sign-in failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-page">
      <Brand />
      <section className="study-setup auth-card">
        <span className="setup-icon">
          {mode === "login" ? <LogIn size={28} /> : <UserPlus size={28} />}
        </span>
        <h2>{mode === "login" ? "Welcome back." : "Create your account."}</h2>
        <p>
          Your courses, materials, and study history are stored on this StudyLab server under your
          account.
        </p>
        <form onSubmit={(e) => void submit(e)}>
          {mode === "register" && (
            <Field label="Name (optional)">
              <input value={name} maxLength={100} onChange={(e) => setName(e.target.value)} />
            </Field>
          )}
          <Field label="Email">
            <input
              type="email"
              required
              autoFocus
              autoComplete="username"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </Field>
          <Field label="Password" {...(mode === "register" && { hint: "At least 10 characters." })}>
            <input
              type="password"
              required
              minLength={mode === "register" ? 10 : undefined}
              autoComplete={mode === "login" ? "current-password" : "new-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </Field>
          {error && (
            <p className="auth-error" role="alert">
              {error}
            </p>
          )}
          <div className="form-actions">
            {registrationOpen && (
              <Button
                type="button"
                variant="ghost"
                onClick={() => {
                  setMode(mode === "login" ? "register" : "login");
                  setError("");
                }}
              >
                {mode === "login" ? "Create an account" : "I already have an account"}
              </Button>
            )}
            <Button type="submit" disabled={busy}>
              {mode === "login" ? "Sign in" : "Create account"}
            </Button>
          </div>
        </form>
        {!registrationOpen && mode === "login" && (
          <p className="material-hint auth-note">
            Accounts on this server are created by its administrator.
          </p>
        )}
      </section>
    </div>
  );
}

export function ServerUnavailable({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="auth-page">
      <Brand />
      <section className="study-setup auth-card">
        <span className="setup-icon">
          <ServerOff size={28} />
        </span>
        <h2>StudyLab is unavailable.</h2>
        <p>{message} Your data is stored on the server and has not been changed.</p>
        <Button onClick={onRetry}>
          <RotateCcw />
          Try again
        </Button>
      </section>
    </div>
  );
}
