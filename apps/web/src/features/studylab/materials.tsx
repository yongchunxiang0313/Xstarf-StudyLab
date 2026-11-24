import { useRef, useState } from "react";
import { Link } from "@tanstack/react-router";
import {
  FileUp,
  Files,
  Save,
  WandSparkles,
  Trash2,
  Eye,
  Plus,
  Download,
  Check,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { useLab } from "./store";
import { uid, extractCandidates, importCards, type Candidate, type Material } from "./model";
import {
  PageHeading,
  SectionTitle,
  Field,
  CourseSelect,
  Modal,
  Empty,
  Badge,
  Confirm,
  IconAction,
} from "./shared";
export function MaterialsPage() {
  const { data, setData } = useLab();
  const [tab, setTab] = useState<"notes" | "import">("notes");
  const [course, setCourse] = useState(
    data.courses.find((c) => !c.demo)?.id ?? data.courses[0]?.id ?? "",
  );
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [topic, setTopic] = useState("");
  const [importText, setImportText] = useState("");
  const [format, setFormat] = useState<"json" | "csv">("json");
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [view, setView] = useState<Material | null>(null);
  const [deleting, setDeleting] = useState<Material | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const txtInput = useRef<HTMLInputElement>(null);
  const cardsInput = useRef<HTMLInputElement>(null);
  function preview(next: Candidate[]) {
    if (!next.length) {
      toast.info(
        "No structured Q/A pairs or Term: Definition lines found. Your notes can still be saved.",
      );
      return;
    }
    setCandidates(next);
    setSelected(new Set(next.map((_, i) => i)));
  }
  function saveNotes() {
    if (!course || !title.trim() || !content.trim()) {
      toast.error("Choose a course and enter a title and material.");
      return;
    }
    const m: Material = {
      id: editingId ?? uid(),
      courseId: course,
      title: title.trim(),
      content,
      createdAt: new Date().toISOString(),
    };
    setData((d) => ({
      ...d,
      materials: editingId
        ? d.materials.map((x) => (x.id === editingId ? m : x))
        : [...d.materials, m],
    }));
    setEditingId(m.id);
    toast.success("Course material saved");
  }
  async function loadFile(file: File | undefined, kind: "notes" | "cards") {
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) {
      toast.error("Choose a text file smaller than 5 MB.");
      return;
    }
    try {
      const text = await file.text();
      if (kind === "notes") {
        setContent(text);
        setTitle(file.name.replace(/\.txt$/i, ""));
        setEditingId(null);
        toast.success("Text imported. Save it to your course.");
      } else {
        const type = file.name.toLowerCase().endsWith(".csv") ? "csv" : "json";
        setFormat(type);
        setImportText(text);
        toast.success("Flashcard file loaded. Preview before importing.");
      }
    } catch {
      toast.error("This file could not be read.");
    }
  }
  return (
    <>
      <PageHeading
        title="Course Materials"
        description="Turn lecture notes and readings into knowledge you can return to."
      />
      <div className="tabs-row" role="tablist" aria-label="Material entry">
        <Button
          role="tab"
          aria-selected={tab === "notes"}
          className={tab === "notes" ? "tab-active" : ""}
          variant="ghost"
          onClick={() => setTab("notes")}
        >
          <Files />
          Lecture notes
        </Button>
        <Button
          role="tab"
          aria-selected={tab === "import"}
          className={tab === "import" ? "tab-active" : ""}
          variant="ghost"
          onClick={() => setTab("import")}
        >
          <FileUp />
          Import flashcards
        </Button>
      </div>
      {!data.courses.length ? (
        <Empty
          title="Start with a course"
          description="Your material needs a course to call home."
          action={
            <Button asChild>
              <Link to="/courses">
                <Plus />
                Create a course
              </Link>
            </Button>
          }
        />
      ) : (
        <div className="material-layout">
          <section className="material-editor">
            <SectionTitle
              title={tab === "notes" ? "Add course material" : "Import prepared flashcards"}
            />
            <Field label="Course">
              <CourseSelect
                value={course}
                onChange={(v) => {
                  setCourse(v);
                  setEditingId(null);
                }}
              />
            </Field>
            {tab === "notes" ? (
              <>
                <Field label="Material title">
                  <input
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    placeholder="e.g. Week 3 — Divide and conquer"
                  />
                </Field>
                <Field label="Topic / deck">
                  <input
                    value={topic}
                    onChange={(e) => setTopic(e.target.value)}
                    placeholder="e.g. Sorting algorithms"
                  />
                </Field>
                <Field label="Lecture notes, readings, or slide text">
                  <textarea
                    value={content}
                    onChange={(e) => setContent(e.target.value)}
                    placeholder={
                      "Paste your material here…\n\nQ: What is a base case?\nA: A condition that ends the recursion.\n\nBinary search: A search algorithm that repeatedly halves a sorted range."
                    }
                  />
                </Field>
                <input
                  type="file"
                  accept=".txt,text/plain"
                  ref={txtInput}
                  hidden
                  onChange={(e) => {
                    void loadFile(e.target.files?.[0], "notes");
                    e.target.value = "";
                  }}
                />
                <div className="flex flex-wrap gap-2 mb-5">
                  <Button variant="outline" onClick={() => txtInput.current?.click()}>
                    <FileUp />
                    Import TXT
                  </Button>
                  <Button
                    variant="outline"
                    onClick={saveNotes}
                    disabled={!course || !title.trim() || !content.trim()}
                  >
                    <Save />
                    {editingId ? "Update material" : "Save material"}
                  </Button>
                  <Button
                    disabled={!course || !content.trim()}
                    onClick={() => preview(extractCandidates(content, topic.trim() || "General"))}
                  >
                    <WandSparkles />
                    Extract cards
                  </Button>
                </div>
                <div className="material-hint">
                  <strong>Local extraction, not generative AI</strong>Only structured Q: / A: pairs
                  and Term: Definition lines become candidate cards. Check every answer against the
                  source before verifying.
                </div>
              </>
            ) : (
              <>
                <div className="material-hint">
                  <strong>Bring your own questions and answers</strong>Import manually prepared or
                  externally generated cards. Required fields: question and answer. Optional fields:
                  topic and source.
                  <code>
                    {format === "json"
                      ? '[{"question":"What is O(1)?","answer":"Constant time","topic":"Complexity","source":"Lecture 1"}]'
                      : "question,answer,topic,source\nWhat is O(1)?,Constant time,Complexity,Lecture 1"}
                  </code>
                </div>
                <Field label="File format">
                  <select
                    value={format}
                    onChange={(e) => setFormat(e.target.value === "csv" ? "csv" : "json")}
                  >
                    <option value="json">JSON</option>
                    <option value="csv">CSV</option>
                  </select>
                </Field>
                <Field label="Flashcard data">
                  <textarea
                    value={importText}
                    onChange={(e) => setImportText(e.target.value)}
                    placeholder="Paste your JSON array or CSV data here…"
                  />
                </Field>
                <input
                  type="file"
                  accept=".csv,.json,application/json,text/csv"
                  ref={cardsInput}
                  hidden
                  onChange={(e) => {
                    void loadFile(e.target.files?.[0], "cards");
                    e.target.value = "";
                  }}
                />
                <div className="flex gap-2">
                  <Button variant="outline" onClick={() => cardsInput.current?.click()}>
                    <FileUp />
                    Choose file
                  </Button>
                  <Button
                    disabled={!course || !importText.trim()}
                    onClick={() => {
                      try {
                        preview(importCards(importText, format));
                      } catch {
                        toast.error(
                          "Invalid flashcard data. Each row needs a non-empty question and answer. Check the format above.",
                        );
                      }
                    }}
                  >
                    <Eye />
                    Preview cards
                  </Button>
                </div>
              </>
            )}
          </section>
          <section>
            <SectionTitle title="Saved materials">
              <Badge>{data.materials.filter((m) => m.courseId === course).length} materials</Badge>
            </SectionTitle>
            {data.materials.filter((m) => m.courseId === course).length ? (
              data.materials
                .filter((m) => m.courseId === course)
                .map((m) => (
                  <article className="material-record" key={m.id}>
                    <div className="material-record-top">
                      <h3>{m.title}</h3>
                      <div className="flex">
                        <IconAction label={`View ${m.title}`} onClick={() => setView(m)}>
                          <Eye />
                        </IconAction>
                        <IconAction label={`Delete ${m.title}`} onClick={() => setDeleting(m)}>
                          <Trash2 />
                        </IconAction>
                      </div>
                    </div>
                    <p>
                      {m.content.length.toLocaleString()} characters ·{" "}
                      {new Date(m.createdAt).toLocaleDateString()}
                    </p>
                    <p className="card-answer">
                      {m.content.slice(0, 170)}
                      {m.content.length > 170 ? "…" : ""}
                    </p>
                    <div className="flex gap-2 mt-3">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => {
                          setTab("notes");
                          setTitle(m.title);
                          setContent(m.content);
                          setEditingId(m.id);
                        }}
                      >
                        <Files />
                        Edit material
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() =>
                          preview(extractCandidates(m.content, topic.trim() || "General"))
                        }
                      >
                        <WandSparkles />
                        Extract cards
                      </Button>
                    </div>
                  </article>
                ))
            ) : (
              <Empty
                title="Your source library starts here"
                description="Save the original material alongside your study cards for easy verification."
              />
            )}
          </section>
        </div>
      )}
      {candidates.length > 0 && (
        <Modal
          title="Review candidate flashcards"
          description={`${candidates.length} candidates. Select the cards you want to add; all start unverified.`}
          open
          onClose={() => setCandidates([])}
          wide
        >
          <div>
            {candidates.map((c, i) => (
              <div className="candidate-item" key={i}>
                <label className="candidate-header">
                  <input
                    type="checkbox"
                    checked={selected.has(i)}
                    onChange={(e) =>
                      setSelected((s) => {
                        const n = new Set(s);
                        if (e.target.checked) n.add(i);
                        else n.delete(i);
                        return n;
                      })
                    }
                  />
                  <div>
                    <h3>{c.question}</h3>
                    <p>{c.answer}</p>
                  </div>
                </label>
                <div className="source-excerpt">
                  <strong>Original source</strong>
                  {c.source}
                </div>
              </div>
            ))}
          </div>
          <div className="form-actions">
            <Button variant="outline" onClick={() => setCandidates([])}>
              Cancel
            </Button>
            <Button
              disabled={!selected.size || !course}
              onClick={() => {
                const newCards = candidates
                  .filter((_, i) => selected.has(i))
                  .map((c) => ({
                    ...c,
                    id: uid(),
                    courseId: course,
                    verified: false,
                    difficulty: "Medium" as const,
                    createdAt: new Date().toISOString(),
                  }));
                setData((d) => ({ ...d, cards: [...d.cards, ...newCards] }));
                toast.success(`${newCards.length} flashcards added`);
                setCandidates([]);
              }}
            >
              <Check />
              Add {selected.size} cards
            </Button>
          </div>
        </Modal>
      )}
      {view && (
        <Modal
          title={view.title}
          description="Original course material"
          open
          onClose={() => setView(null)}
          wide
        >
          <div className="source-excerpt">{view.content}</div>
          <div className="form-actions">
            <Button
              variant="outline"
              onClick={() => {
                const blob = new Blob([view.content], { type: "text/plain" });
                const url = URL.createObjectURL(blob);
                const a = document.createElement("a");
                a.href = url;
                a.download = `${view.title}.txt`;
                a.click();
                URL.revokeObjectURL(url);
              }}
            >
              <Download />
              Download TXT
            </Button>
          </div>
        </Modal>
      )}
      <Confirm
        title="Delete this material?"
        description="The saved source text will be removed. Source excerpts already copied into flashcards will remain."
        open={Boolean(deleting)}
        onClose={() => setDeleting(null)}
        onConfirm={() => {
          if (!deleting) return;
          setData((d) => ({ ...d, materials: d.materials.filter((m) => m.id !== deleting.id) }));
          if (editingId === deleting.id) setEditingId(null);
          toast.success("Material deleted");
        }}
      />
    </>
  );
}
