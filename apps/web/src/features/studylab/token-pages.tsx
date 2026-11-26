import { useEffect, useState, type FormEvent } from "react";
import { Link } from "@tanstack/react-router";
import { KeyRound, MailCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { api, ApiError } from "./api";
import { AuthLayout } from "./auth";
import { Field } from "./shared";

type State = "working" | "done" | "error" | "form";

/** Reads a one-time token from the URL fragment and removes it from the address bar. */
function useLinkToken(): string | null {
  const [token, setToken] = useState<string | null>(null);
  useEffect(() => {
    const value = new URLSearchParams(window.location.hash.replace(/^#/, "")).get("token");
    if (window.location.hash) {
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
    }
    setToken(value ?? "");
  }, []);
  return token;
}

function outcome(error: unknown): string {
  return error instanceof ApiError ? error.message : "The request could not be completed.";
}

export function VerifyEmailPage() {
  const token = useLinkToken();
  const [state, setState] = useState<State>("working");
  const [message, setMessage] = useState("");
  useEffect(() => {
    if (token === null) return;
    if (!token) {
      setState("error");
      setMessage(
        "This verification link is missing its token. Request a new one from the sign-in page.",
      );
      return;
    }
    api
      .verifyEmail(token)
      .then(() => setState("done"))
      .catch((error) => {
        setMessage(outcome(error));
        setState("error");
      });
  }, [token]);
  return (
    <AuthLayout
      icon={<MailCheck size={28} />}
      title={state === "done" ? "Email verified." : "Verifying your email."}
    >
      {state === "working" && <p>Confirming the link…</p>}
      {state === "done" && <p>Your address is confirmed. Sign in to open your workspace.</p>}
      {state === "error" && (
        <p className="auth-error" role="alert">
          {message}
        </p>
      )}
      {state !== "working" && (
        <div className="form-actions">
          <Button asChild>
            <Link to="/">Sign in</Link>
          </Button>
        </div>
      )}
    </AuthLayout>
  );
}

export function ResetPasswordPage() {
  const token = useLinkToken();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [state, setState] = useState<State>("form");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!token) return;
    if (password !== confirm) {
      setMessage("The two passwords do not match.");
      setState("error");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      await api.resetPassword(token, password);
      setState("done");
    } catch (error) {
      setMessage(outcome(error));
      setState("error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthLayout
      icon={<KeyRound size={28} />}
      title={state === "done" ? "Password updated." : "Choose a new password."}
    >
      {token === "" && (
        <>
          <p className="auth-error" role="alert">
            This reset link is missing its token. Request a new one from the sign-in page.
          </p>
          <div className="form-actions">
            <Button asChild>
              <Link to="/">Sign in</Link>
            </Button>
          </div>
        </>
      )}
      {state === "done" ? (
        <p>
          Your password was changed and every device was signed out. Sign in with the new password.
        </p>
      ) : (
        token !== "" &&
        token !== null && (
          <form onSubmit={(e) => void submit(e)}>
            <p>The link works once. Choosing a new password signs the account out everywhere.</p>
            <Field label="New password" hint="At least 10 characters.">
              <input
                type="password"
                required
                minLength={10}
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
            {state === "error" && (
              <p className="auth-error" role="alert">
                {message}
              </p>
            )}
            <div className="form-actions">
              <Button type="submit" disabled={busy}>
                Update password
              </Button>
            </div>
          </form>
        )
      )}
      {state === "done" && (
        <div className="form-actions">
          <Button asChild>
            <Link to="/">Sign in</Link>
          </Button>
        </div>
      )}
    </AuthLayout>
  );
}

export function ConfirmEmailPage() {
  const token = useLinkToken();
  const [state, setState] = useState<State>("working");
  const [message, setMessage] = useState("");
  useEffect(() => {
    if (token === null) return;
    if (!token) {
      setState("error");
      setMessage("This confirmation link is missing its token.");
      return;
    }
    api
      .confirmEmailChange(token)
      .then(() => setState("done"))
      .catch((error) => {
        setMessage(outcome(error));
        setState("error");
      });
  }, [token]);
  return (
    <AuthLayout
      icon={<MailCheck size={28} />}
      title={state === "done" ? "Email address updated." : "Confirming the new address."}
    >
      {state === "working" && <p>Confirming the link…</p>}
      {state === "done" && (
        <p>This address is now used for the account. Sign in with it next time.</p>
      )}
      {state === "error" && (
        <p className="auth-error" role="alert">
          {message}
        </p>
      )}
      {state !== "working" && (
        <div className="form-actions">
          <Button asChild>
            <Link to="/">Continue</Link>
          </Button>
        </div>
      )}
    </AuthLayout>
  );
}
