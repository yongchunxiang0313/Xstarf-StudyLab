import { useRef, useState, useEffect } from "react";
import {
  Download,
  FileUp,
  HardDrive,
  Trash2,
  ShieldCheck,
  BookOpen,
  LogOut,
  KeyRound,
  Merge,
  Replace,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { useLab } from "./store";
import { api, type ImportResult } from "./api";
import { BACKUP_KEY, STORAGE_KEY, parseBackup, type LabData } from "./model";
import { Link } from "@tanstack/react-router";
import { PageHeading, Confirm, Modal, Field } from "./shared";

type Confirmation = { title: string; description: string; label: string; run: () => void };
type BrowserCopy = { key: string; label: string; data: LabData };

const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

function summary(d: LabData) {
  return `${count(d.courses.length, "course")}, ${count(d.materials.length, "material")}, ${count(d.cards.length, "flashcard")}, ${count(d.reviews.length, "review")}, and ${count(d.quizzes.length, "quiz", "quizzes")}`;
}
function describe(result: ImportResult) {
  const c = result.created;
  const skipped = Object.values(result.skipped).reduce((a, b) => a + b, 0);
  return `Added ${count(c.courses, "course")}, ${count(c.materials, "material")}, ${count(c.cards, "flashcard")}, ${count(c.reviews, "review")}, ${count(c.quizzes, "quiz", "quizzes")}${skipped ? `; ${count(skipped, "record was", "records were")} already in your account` : ""}.`;
}

/** Reads StudyLab data saved by the browser edition on this site. Never modifies it. */
function readBrowserCopies(): { copies: BrowserCopy[]; unreadable: boolean } {
  const copies: BrowserCopy[] = [];
  let unreadable = false;
  for (const [key, label] of [
    [STORAGE_KEY, "Browser workspace"],
    [BACKUP_KEY, "Browser snapshot"],
  ] as const) {
    try {
      const raw = localStorage.getItem(key);
      if (raw) copies.push({ key, label, data: parseBackup(raw) });
    } catch {
      unreadable = true;
    }
  }
  return { copies, unreadable };
}

export function SettingsPage() {
  const { data, actions, user, signOut } = useLab();
  const fileRef = useRef<HTMLInputElement>(null);
  const [incoming, setIncoming] = useState<LabData | null>(null);
  const [browser, setBrowser] = useState<{ copies: BrowserCopy[]; unreadable: boolean }>({
    copies: [],
    unreadable: false,
  });
  const [confirm, setConfirm] = useState<Confirmation | null>(null);
  const [password, setPassword] = useState<{ current: string; next: string } | null>(null);
  useEffect(() => setBrowser(readBrowserCopies()), []);

  async function importFile(file: File | undefined) {
    if (!file) return;
    if (file.size > 20 * 1024 * 1024) {
      toast.error("Choose a backup smaller than 20 MB.");
      return;
    }
    try {
      setIncoming(parseBackup(await file.text()));
    } catch {
      toast.error(
        "Invalid or incompatible backup. Choose a StudyLab version 1 JSON export. Your current data is unchanged.",
      );
    }
  }
  return (
    <>
      <PageHeading
        title="Settings"
        description="Your workspace is yours. Keep it organized, portable, and backed up."
      />
      <div className="settings-info">
        <ShieldCheck size={23} />
        <div>
          <strong>Stored in your StudyLab account.</strong>
          <p>
            Signed in as {user.email}. Your courses, uploaded files, flashcards, and study history
            are stored on this StudyLab server and are visible only to your account. Download an
            export to keep your own copy.
          </p>
        </div>
      </div>
      <section className="settings-section">
        <div>
          <h2>Account</h2>
          <p>
            Signed in as {user.email}
            {user.username ? ` (${user.username})` : ""}. Profile, sessions, and account deletion
            are on the <Link to="/account">Account</Link> page.
          </p>
        </div>
        <div className="settings-actions">
          <Button variant="outline" onClick={() => setPassword({ current: "", next: "" })}>
            <KeyRound />
            Change password
          </Button>
          <Button variant="outline" onClick={() => void signOut()}>
            <LogOut />
            Sign out
          </Button>
        </div>
      </section>
      <section className="settings-section">
        <div>
          <h2>Export your learning data</h2>
          <p>
            Download all courses, materials, flashcards, reviews, and quiz results as a JSON file.
            Text extracted from uploaded documents is included; the original files are not.
          </p>
        </div>
        <div className="settings-actions">
          <Button asChild>
            <a href={api.exportUrl} download>
              <Download />
              Export JSON
            </a>
          </Button>
        </div>
      </section>
      <section className="settings-section">
        <div>
          <h2>Import & restore</h2>
          <p>
            Bring in a StudyLab JSON export, including one downloaded from the browser edition.
            You’ll review a summary and choose whether to add it to your account or replace your
            current workspace.
          </p>
        </div>
        <input
          ref={fileRef}
          type="file"
          hidden
          accept=".json,application/json"
          onChange={(e) => {
            void importFile(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
        <div className="settings-actions">
          <Button variant="outline" onClick={() => fileRef.current?.click()}>
            <FileUp />
            Import JSON
          </Button>
        </div>
      </section>
      <section className="settings-section">
        <div>
          <h2>Data saved in this browser</h2>
          <p>
            Earlier versions of StudyLab kept data only in the browser. You can copy that data into
            your account. The browser copy is left unchanged, and importing the same data twice does
            not create duplicates.
          </p>
          <p>
            {browser.copies.length
              ? browser.copies.map((c) => `${c.label}: ${summary(c.data)}.`).join(" ")
              : "No StudyLab browser data was found for this site."}
            {browser.unreadable ? " Some saved browser data could not be read." : ""}
          </p>
        </div>
        <div className="settings-actions">
          {browser.copies.map((copy) => (
            <Button
              key={copy.key}
              variant="outline"
              onClick={() =>
                setConfirm({
                  title: `Import ${copy.label.toLowerCase()}?`,
                  description: `${summary(copy.data)} will be added to your account. Your current courses stay, and the data in this browser is not changed.`,
                  label: "Import into account",
                  run: async () => {
                    const result = await actions.importData(copy.data, "browser_storage");
                    if (result) toast.success(describe(result));
                  },
                })
              }
            >
              <HardDrive />
              Import {copy.label.toLowerCase()}
            </Button>
          ))}
        </div>
      </section>
      <section className="settings-section">
        <div>
          <h2>Demonstration course</h2>
          <p>
            CMPS 512 — Design & Analysis of Algorithms contains 15 illustrative sample cards, not
            verified university course content.
          </p>
        </div>
        <div className="settings-actions">
          {data.courses.some((c) => c.demo) ? (
            <Button
              variant="outline"
              onClick={() =>
                setConfirm({
                  title: "Remove demonstration data?",
                  description:
                    "Demonstration courses and all their associated materials, cards, reviews, and quiz results will be removed. Your personal courses will remain.",
                  label: "Remove demo",
                  run: async () => {
                    if (await actions.removeDemo()) toast.success("Demonstration data removed");
                  },
                })
              }
            >
              <Trash2 />
              Remove demo
            </Button>
          ) : (
            <Button
              variant="outline"
              onClick={async () => {
                if (await actions.addDemo())
                  toast.success("Illustrative demonstration course added");
              }}
            >
              <BookOpen />
              Add demo course
            </Button>
          )}
        </div>
      </section>
      <section className="settings-section">
        <div>
          <h2 className="danger-heading">Reset workspace</h2>
          <p>
            Permanently remove all courses, materials, uploaded files, flashcards, and history from
            your account. Your account itself remains.
          </p>
        </div>
        <div className="settings-actions">
          <Button
            variant="destructive"
            onClick={() =>
              setConfirm({
                title: "Reset your entire workspace?",
                description:
                  "All current courses, materials, uploaded files, flashcards, review history, and quiz attempts will be removed from the server. Download an export before continuing. This cannot be undone without a backup.",
                label: "Reset workspace",
                run: async () => {
                  if (await actions.resetWorkspace()) toast.success("Workspace reset");
                },
              })
            }
          >
            <Trash2 />
            Reset all data
          </Button>
        </div>
      </section>
      {incoming && (
        <Modal
          title="Import learning data"
          description={`This backup contains ${summary(incoming)}.`}
          open
          onClose={() => setIncoming(null)}
        >
          <p className="page-description">
            <strong>Add to my account</strong> keeps your current workspace and skips records that
            were already imported. <strong>Replace workspace</strong> removes your current courses,
            materials, uploaded files, and history first.
          </p>
          <div className="form-actions">
            <Button variant="outline" onClick={() => setIncoming(null)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              onClick={async () => {
                const data = incoming;
                setIncoming(null);
                const result = await actions.restore(data);
                if (result) toast.success("Learning data restored");
              }}
            >
              <Replace />
              Replace workspace
            </Button>
            <Button
              onClick={async () => {
                const data = incoming;
                setIncoming(null);
                const result = await actions.importData(data, "backup_file");
                if (result) toast.success(describe(result));
              }}
            >
              <Merge />
              Add to my account
            </Button>
          </div>
        </Modal>
      )}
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
            <div className="form-actions">
              <Button type="button" variant="outline" onClick={() => setPassword(null)}>
                Cancel
              </Button>
              <Button type="submit">Change password</Button>
            </div>
          </form>
        </Modal>
      )}
      {confirm && (
        <Confirm
          title={confirm.title}
          description={confirm.description}
          label={confirm.label}
          open
          onClose={() => setConfirm(null)}
          onConfirm={confirm.run}
        />
      )}
    </>
  );
}
