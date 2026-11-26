import { useEffect, useState, type FormEvent } from "react";
import { KeyRound, LogOut, Mail, Shield, Trash2, UserRound } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { api, type AccountSession, type SecurityEvent } from "./api";
import { useLab } from "./store";
import { Field, Modal, PageHeading } from "./shared";

const EVENT_LABELS: Record<string, string> = {
  account_registered: "Account created",
  account_created_by_operator: "Account created by an administrator",
  email_verified: "Email address verified",
  login_succeeded: "Signed in",
  login_failed: "Failed sign-in",
  login_blocked_unverified: "Sign-in blocked until email is verified",
  password_changed: "Password changed",
  password_reset_completed: "Password reset",
  password_set_by_operator: "Password set by an administrator",
  password_check_failed: "Incorrect password entered",
  profile_updated: "Profile updated",
  email_change_requested: "Email change requested",
  email_changed: "Email address changed",
  session_revoked: "A session was signed out",
  sessions_revoked: "Other sessions were signed out",
  account_exported: "Account data exported",
  account_deleted: "Account deleted",
  account_disabled: "Account disabled",
  account_enabled: "Account enabled",
};

function when(value: string | null) {
  return value ? new Date(value).toLocaleString() : "—";
}

function device(agent: string) {
  const match = agent.match(/(Edg|Chrome|Firefox|Safari)\/[\d.]+/);
  return match ? match[0].replace("/", " ") : agent.slice(0, 48) || "Unknown device";
}

export function AccountPage() {
  const { user, actions, signOut, setUser } = useLab();
  const [profile, setProfile] = useState({
    displayName: user.displayName,
    username: user.username ?? "",
    phone: user.phone ?? "",
  });
  const [password, setPassword] = useState<{
    current: string;
    next: string;
    confirm: string;
  } | null>(null);
  const [emailChange, setEmailChange] = useState<{ email: string; password: string } | null>(null);
  const [sessions, setSessions] = useState<AccountSession[] | null>(null);
  const [events, setEvents] = useState<SecurityEvent[] | null>(null);
  const [remove, setRemove] = useState<{ password: string; confirmation: string } | null>(null);

  useEffect(() => {
    api
      .sessions()
      .then(setSessions)
      .catch(() => setSessions([]));
    api
      .securityEvents()
      .then(setEvents)
      .catch(() => setEvents([]));
  }, []);

  async function saveProfile(event: FormEvent) {
    event.preventDefault();
    const updated = await actions.updateProfile(profile);
    if (updated) {
      setUser(updated);
      toast.success("Profile saved");
    }
  }

  return (
    <>
      <PageHeading
        title="Account"
        description="Your sign-in details, sessions, and the record of security events for this account."
      />
      <section className="settings-section">
        <form onSubmit={(e) => void saveProfile(e)}>
          <h2>Profile</h2>
          <div className="form-grid">
            <Field label="Full name">
              <input
                required
                maxLength={100}
                value={profile.displayName}
                onChange={(e) => setProfile({ ...profile, displayName: e.target.value })}
              />
            </Field>
            <Field label="Username">
              <input
                required
                minLength={3}
                maxLength={30}
                value={profile.username}
                onChange={(e) => setProfile({ ...profile, username: e.target.value })}
              />
            </Field>
            <Field label="Phone number (optional)">
              <input
                type="tel"
                value={profile.phone}
                onChange={(e) => setProfile({ ...profile, phone: e.target.value })}
              />
            </Field>
            <Field
              label="Email address"
              hint="Changed from the button below; the new address must confirm."
            >
              <input value={user.email} readOnly />
            </Field>
          </div>
          <div className="settings-actions">
            <Button type="submit">
              <UserRound />
              Save profile
            </Button>
            <Button
              type="button"
              variant="outline"
              onClick={() => setEmailChange({ email: "", password: "" })}
            >
              <Mail />
              Change email
            </Button>
            <Button
              type="button"
              variant="outline"
              onClick={() => setPassword({ current: "", next: "", confirm: "" })}
            >
              <KeyRound />
              Change password
            </Button>
            <Button type="button" variant="outline" onClick={() => void signOut()}>
              <LogOut />
              Sign out
            </Button>
          </div>
        </form>
      </section>
      <section className="settings-section">
        <div>
          <h2>Sessions</h2>
          <p>Devices currently signed in. Signing one out does not affect the others.</p>
          <ul className="account-list">
            {(sessions ?? []).map((session) => (
              <li key={session.id}>
                <div>
                  <strong>
                    {device(session.userAgent)}
                    {session.current ? " · this device" : ""}
                  </strong>
                  <small>
                    {session.ipAddress || "Unknown address"} · last used {when(session.lastSeenAt)}
                  </small>
                </div>
                {!session.current && (
                  <Button
                    variant="outline"
                    onClick={async () => {
                      await api.revokeSession(session.id);
                      setSessions((list) => list?.filter((s) => s.id !== session.id) ?? null);
                      toast.success("Session signed out");
                    }}
                  >
                    Sign out
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </div>
        <div className="settings-actions">
          <Button
            variant="outline"
            onClick={async () => {
              const result = await actions.revokeOtherSessions();
              if (result) {
                setSessions((list) => list?.filter((s) => s.current) ?? null);
                toast.success(
                  result.revoked
                    ? `Signed out ${result.revoked} other session${result.revoked === 1 ? "" : "s"}`
                    : "No other sessions",
                );
              }
            }}
          >
            <Shield />
            Sign out other sessions
          </Button>
        </div>
      </section>
      <section className="settings-section">
        <div>
          <h2>Security activity</h2>
          <p>Recent events recorded for this account. Passwords and links are never stored here.</p>
          <ul className="account-list">
            {(events ?? []).slice(0, 12).map((event, index) => (
              <li key={`${event.createdAt}-${index}`}>
                <div>
                  <strong>{EVENT_LABELS[event.kind] ?? event.kind}</strong>
                  <small>
                    {when(event.createdAt)}
                    {event.ipAddress ? ` · ${event.ipAddress}` : ""}
                  </small>
                </div>
              </li>
            ))}
            {events?.length === 0 && <li>No events recorded yet.</li>}
          </ul>
        </div>
      </section>
      <section className="settings-section">
        <div>
          <h2 className="danger-heading">Delete account</h2>
          <p>
            Permanently deletes this account and every course, file, flashcard, and study record it
            holds. Export your data first. This cannot be undone.
          </p>
        </div>
        <div className="settings-actions">
          <Button variant="outline" asChild>
            <a href={api.accountExportUrl} download>
              Export account data
            </a>
          </Button>
          <Button
            variant="destructive"
            onClick={() => setRemove({ password: "", confirmation: "" })}
          >
            <Trash2 />
            Delete account
          </Button>
        </div>
      </section>
      {password && (
        <Modal
          title="Change password"
          description="Other signed-in devices will be signed out."
          open
          onClose={() => setPassword(null)}
        >
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (password.next !== password.confirm) {
                toast.error("The two passwords do not match.");
                return;
              }
              if (await actions.changePassword(password.current, password.next)) {
                toast.success("Password changed");
                setPassword(null);
              }
            }}
          >
            <Field label="Current password">
              <input
                type="password"
                required
                autoComplete="current-password"
                value={password.current}
                onChange={(e) => setPassword({ ...password, current: e.target.value })}
              />
            </Field>
            <Field label="New password" hint="At least 10 characters.">
              <input
                type="password"
                required
                minLength={10}
                autoComplete="new-password"
                value={password.next}
                onChange={(e) => setPassword({ ...password, next: e.target.value })}
              />
            </Field>
            <Field label="Confirm new password">
              <input
                type="password"
                required
                autoComplete="new-password"
                value={password.confirm}
                onChange={(e) => setPassword({ ...password, confirm: e.target.value })}
              />
            </Field>
            <div className="form-actions">
              <Button type="button" variant="outline" onClick={() => setPassword(null)}>
                Cancel
              </Button>
              <Button type="submit">Change password</Button>
            </div>
          </form>
        </Modal>
      )}
      {emailChange && (
        <Modal
          title="Change email address"
          description="A confirmation link is sent to the new address. Nothing changes until it is opened."
          open
          onClose={() => setEmailChange(null)}
        >
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              const ok = await actions.changeEmail(emailChange.email, emailChange.password);
              if (ok) {
                toast.success("If the address can be used, a confirmation message was sent.");
                setEmailChange(null);
              }
            }}
          >
            <Field label="New email address">
              <input
                type="email"
                required
                autoComplete="email"
                value={emailChange.email}
                onChange={(e) => setEmailChange({ ...emailChange, email: e.target.value })}
              />
            </Field>
            <Field label="Current password">
              <input
                type="password"
                required
                autoComplete="current-password"
                value={emailChange.password}
                onChange={(e) => setEmailChange({ ...emailChange, password: e.target.value })}
              />
            </Field>
            <div className="form-actions">
              <Button type="button" variant="outline" onClick={() => setEmailChange(null)}>
                Cancel
              </Button>
              <Button type="submit">Send confirmation</Button>
            </div>
          </form>
        </Modal>
      )}
      {remove && (
        <Modal
          title="Delete this account?"
          description="This permanently removes the account and all of its data."
          open
          onClose={() => setRemove(null)}
        >
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              const ok = await actions.deleteAccount(remove.password, remove.confirmation);
              if (ok) toast.success("Account deleted");
            }}
          >
            <Field label="Current password">
              <input
                type="password"
                required
                autoComplete="current-password"
                value={remove.password}
                onChange={(e) => setRemove({ ...remove, password: e.target.value })}
              />
            </Field>
            <Field label="Type DELETE to confirm">
              <input
                required
                value={remove.confirmation}
                onChange={(e) => setRemove({ ...remove, confirmation: e.target.value })}
              />
            </Field>
            <div className="form-actions">
              <Button type="button" variant="outline" onClick={() => setRemove(null)}>
                Cancel
              </Button>
              <Button type="submit" variant="destructive">
                Delete account
              </Button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}
