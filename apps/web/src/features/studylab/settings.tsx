import { useRef, useState, useEffect } from "react";
import {
  Download,
  FileUp,
  HardDrive,
  RotateCcw,
  Trash2,
  ShieldCheck,
  BookOpen,
  Check,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { useLab } from "./store";
import {
  BACKUP_KEY,
  parseBackup,
  downloadData,
  removeCourse,
  emptyData,
  demoData,
  type LabData,
} from "./model";
import { PageHeading, Confirm } from "./shared";
type Confirmation = { title: string; description: string; label: string; run: () => void };
export function SettingsPage() {
  const { data, setData, saved } = useLab();
  const fileRef = useRef<HTMLInputElement>(null);
  const [backup, setBackup] = useState<LabData | null>(null);
  const [confirm, setConfirm] = useState<Confirmation | null>(null);
  useEffect(() => {
    try {
      const raw = localStorage.getItem(BACKUP_KEY);
      if (raw) setBackup(parseBackup(raw));
    } catch {
      toast.error("The local backup could not be read. Import a downloaded backup instead.");
    }
  }, []);
  async function importFile(file: File | undefined) {
    if (!file) return;
    if (file.size > 20 * 1024 * 1024) {
      toast.error("Choose a backup smaller than 20 MB.");
      return;
    }
    try {
      const incoming = parseBackup(await file.text());
      setConfirm({
        title: "Restore learning data?",
        description: `This backup contains ${incoming.courses.length} courses, ${incoming.cards.length} flashcards, ${incoming.reviews.length} reviews, and ${incoming.quizzes.length} quizzes. It will replace the current workspace. Export your current data first if you need it.`,
        label: "Restore data",
        run: () => {
          setData(incoming);
          toast.success("Learning data restored");
        },
      });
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
          <strong>Private by default. No account required.</strong>
          <p>
            Your learning data is stored in this browser only. It does not sync across devices.
            Clearing browser data or using private browsing can remove it, so keep a downloaded
            backup.{" "}
            {saved
              ? "Your current changes are saved."
              : "Browser saving is unavailable; export now to protect your data."}
          </p>
        </div>
      </div>
      <section className="settings-section">
        <div>
          <h2>Export your learning data</h2>
          <p>
            Download all courses, materials, flashcards, reviews, and quiz results as a JSON file.
          </p>
        </div>
        <div className="settings-actions">
          <Button
            onClick={() => {
              downloadData(data);
              toast.success("Export downloaded");
            }}
          >
            <Download />
            Export JSON
          </Button>
        </div>
      </section>
      <section className="settings-section">
        <div>
          <h2>Import & restore</h2>
          <p>
            Restore a StudyLab JSON export. You’ll review a summary before any existing data is
            replaced.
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
          <h2>Local backup</h2>
          <p>
            Keep an extra snapshot in this browser. A downloaded export is still the safest option
            if your browser data is cleared.
          </p>
          <p>
            {backup
              ? `Snapshot: ${backup.courses.length} courses · ${backup.cards.length} cards · ${backup.reviews.length} reviews`
              : "No local snapshot saved yet."}
          </p>
        </div>
        <div className="settings-actions">
          <Button
            variant="outline"
            onClick={() => {
              try {
                localStorage.setItem(BACKUP_KEY, JSON.stringify(data));
                setBackup(data);
                toast.success("Local backup saved");
              } catch {
                toast.error("Could not save a local backup. Download a JSON export instead.");
              }
            }}
          >
            <HardDrive />
            Save backup
          </Button>
          <Button
            variant="outline"
            disabled={!backup}
            onClick={() => {
              if (!backup) return;
              setConfirm({
                title: "Restore the local backup?",
                description:
                  "This will replace your current workspace with the saved browser snapshot. Export your current data first if you need it.",
                label: "Restore backup",
                run: () => {
                  setData(backup);
                  toast.success("Local backup restored");
                },
              });
            }}
          >
            <RotateCcw />
            Restore
          </Button>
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
                  run: () => {
                    setData((d) =>
                      d.courses
                        .filter((c) => c.demo)
                        .reduce((acc, c) => removeCourse(acc, c.id), d),
                    );
                    toast.success("Demonstration data removed");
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
              onClick={() => {
                const demo = demoData();
                setData((d) => ({
                  ...d,
                  courses: [...d.courses, ...demo.courses],
                  cards: [...d.cards, ...demo.cards],
                }));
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
            Permanently remove all current learning data and start with an empty workspace. Your
            separate local snapshot is kept.
          </p>
        </div>
        <div className="settings-actions">
          <Button
            variant="destructive"
            onClick={() =>
              setConfirm({
                title: "Reset your entire workspace?",
                description:
                  "All current courses, materials, flashcards, review history, and quiz attempts will be removed. Download an export before continuing. This cannot be undone without a backup.",
                label: "Reset workspace",
                run: () => {
                  setData(emptyData());
                  toast.success("Workspace reset");
                },
              })
            }
          >
            <Trash2 />
            Reset all data
          </Button>
        </div>
      </section>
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
