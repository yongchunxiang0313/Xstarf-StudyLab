import { useState } from "react";
import { Link } from "@tanstack/react-router";
import { Plus, Search, Pencil, Trash2, Check, History, Layers, Brain, FileUp } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { useLab } from "./store";
import { uid, isMastered, type Flashcard } from "./model";
import {
  Modal,
  Field,
  CourseSelect,
  Badge,
  Verification,
  Confirm,
  IconAction,
  Empty,
  PageHeading,
} from "./shared";
export function CardEditor({ card, onClose }: { card?: Flashcard; onClose: () => void }) {
  const { data, setData } = useLab();
  const [courseId, setCourseId] = useState(
    card?.courseId ?? data.courses.find((c) => !c.demo)?.id ?? data.courses[0]?.id ?? "",
  );
  const [question, setQuestion] = useState(card?.question ?? "");
  const [answer, setAnswer] = useState(card?.answer ?? "");
  const [topic, setTopic] = useState(card?.topic ?? "");
  const [source, setSource] = useState(card?.source ?? "");
  const [difficulty, setDifficulty] = useState<Flashcard["difficulty"]>(
    card?.difficulty ?? "Medium",
  );
  return (
    <Modal
      title={card ? "Edit flashcard" : "Create a flashcard"}
      description="Keep each question focused and check the answer against your original material."
      open
      onClose={onClose}
      wide
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!courseId || !question.trim() || !answer.trim()) return;
          const next: Flashcard = {
            id: card?.id ?? uid(),
            courseId,
            question: question.trim(),
            answer: answer.trim(),
            topic: topic.trim() || "General",
            source: source.trim(),
            difficulty,
            verified: false,
            createdAt: card?.createdAt ?? new Date().toISOString(),
          };
          setData((d) => ({
            ...d,
            cards: card ? d.cards.map((c) => (c.id === card.id ? next : c)) : [...d.cards, next],
          }));
          toast.success(card ? "Card saved. Reverify the updated content." : "Flashcard created");
          onClose();
        }}
      >
        <div className="form-grid">
          <Field label="Course">
            <CourseSelect value={courseId} onChange={setCourseId} />
          </Field>
          <Field label="Topic / deck">
            <input
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder="e.g. Recursion"
              maxLength={100}
            />
          </Field>
        </div>
        <Field label="Question">
          <textarea
            required
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="What would you like to remember?"
            maxLength={5000}
          />
        </Field>
        <Field label="Answer">
          <textarea
            required
            value={answer}
            onChange={(e) => setAnswer(e.target.value)}
            placeholder="A clear, accurate answer"
            maxLength={15000}
          />
        </Field>
        <Field
          label="Source excerpt or reference"
          hint="An original excerpt makes it easier to verify this card."
        >
          <textarea
            value={source}
            onChange={(e) => setSource(e.target.value)}
            placeholder="Paste the original notes, page reference, or citation"
            maxLength={20000}
          />
        </Field>
        <Field label="Difficulty">
          <select
            value={difficulty}
            onChange={(e) => {
              const v = e.target.value;
              if (v === "Easy" || v === "Medium" || v === "Hard") setDifficulty(v);
            }}
          >
            <option>Easy</option>
            <option>Medium</option>
            <option>Hard</option>
          </select>
        </Field>
        <div className="form-actions">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" disabled={!courseId}>
            Save flashcard
          </Button>
        </div>
      </form>
    </Modal>
  );
}
export function FlashcardsPage() {
  const { data, setData } = useLab();
  const [search, setSearch] = useState("");
  const [course, setCourse] = useState("all");
  const [filter, setFilter] = useState("all");
  const [topic, setTopic] = useState("all");
  const [create, setCreate] = useState(false);
  const [edit, setEdit] = useState<Flashcard | null>(null);
  const [deleting, setDeleting] = useState<Flashcard | null>(null);
  const [history, setHistory] = useState<Flashcard | null>(null);
  const [verify, setVerify] = useState<Flashcard | null>(null);
  const topics = [
    ...new Set(
      data.cards.filter((c) => course === "all" || c.courseId === course).map((c) => c.topic),
    ),
  ];
  const cards = data.cards.filter(
    (c) =>
      (course === "all" || c.courseId === course) &&
      (topic === "all" || c.topic === topic) &&
      (filter === "all" ||
        (filter === "verified" && c.verified) ||
        (filter === "unverified" && !c.verified) ||
        (filter === "hard" && c.difficulty === "Hard") ||
        (filter === "review" && !isMastered(data, c.id))) &&
      `${c.question} ${c.answer} ${c.topic}`.toLowerCase().includes(search.toLowerCase()),
  );
  return (
    <>
      <PageHeading
        title="Flashcards"
        description="Your knowledge, one focused question at a time."
        action={
          <>
            <Button variant="outline" asChild>
              <Link to="/materials">
                <FileUp />
                Import cards
              </Link>
            </Button>
            <Button onClick={() => setCreate(true)} disabled={!data.courses.length}>
              <Plus />
              New flashcard
            </Button>
          </>
        }
      />
      <div className="toolbar">
        <div className="search-field">
          <Search size={16} />
          <input
            aria-label="Search flashcards"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search questions, answers, or topics…"
          />
        </div>
        <CourseSelect
          value={course}
          onChange={(v) => {
            setCourse(v);
            setTopic("all");
          }}
          all
        />
        <select aria-label="Topic filter" value={topic} onChange={(e) => setTopic(e.target.value)}>
          <option value="all">All topics</option>
          {topics.map((t) => (
            <option key={t}>{t}</option>
          ))}
        </select>
        <select
          aria-label="Status filter"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        >
          <option value="all">All cards</option>
          <option value="verified">Verified</option>
          <option value="unverified">Unverified</option>
          <option value="hard">Hard</option>
          <option value="review">Need review</option>
        </select>
        <span className="result-count">{cards.length} flashcards</span>
      </div>
      {cards.length ? (
        <div className="card-list">
          {cards.map((card) => (
            <article className="flashcard-item" key={card.id}>
              <div className="card-item-top">
                <div className="card-item-badges">
                  <Badge tone="blue">{card.topic}</Badge>
                  <Verification verified={card.verified} />
                  <Badge tone={card.difficulty === "Hard" ? "amber" : "neutral"}>
                    {card.difficulty}
                  </Badge>
                </div>
                <div className="course-action-icons">
                  <IconAction label={`Edit ${card.question}`} onClick={() => setEdit(card)}>
                    <Pencil />
                  </IconAction>
                  <IconAction label={`Delete ${card.question}`} onClick={() => setDeleting(card)}>
                    <Trash2 />
                  </IconAction>
                </div>
              </div>
              <h3>{card.question}</h3>
              <p className="card-answer">{card.answer}</p>
              <div className="source-excerpt">
                <strong>Original source</strong>
                {card.source || "No source provided."}
              </div>
              <div className="card-item-footer">
                <span>
                  {data.courses.find((c) => c.id === card.courseId)?.code || "Course"} ·{" "}
                  {isMastered(data, card.id) ? "Learned" : "Not yet learned"}
                </span>
                <div className="flex gap-1">
                  <IconAction
                    label={`Review history for ${card.question}`}
                    onClick={() => setHistory(card)}
                  >
                    <History />
                  </IconAction>
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={card.verified || !card.source.trim()}
                    title={!card.source.trim() ? "Add a source before verifying" : undefined}
                    onClick={() => setVerify(card)}
                  >
                    <Check />
                    {card.verified ? "Verified" : "Verify"}
                  </Button>
                </div>
              </div>
            </article>
          ))}
        </div>
      ) : (
        <Empty
          title={data.cards.length ? "No matching flashcards" : "A blank slate for new knowledge"}
          description={
            data.cards.length
              ? "Try another search or filter."
              : "Save course material to extract cards, or create one yourself."
          }
          action={
            <Button variant="outline" asChild>
              <Link to={data.courses.length ? "/materials" : "/courses"}>
                <Layers />
                {data.courses.length ? "Add course material" : "Create a course"}
              </Link>
            </Button>
          }
        />
      )}
      {create && <CardEditor onClose={() => setCreate(false)} />}
      {edit && <CardEditor card={edit} onClose={() => setEdit(null)} />}
      <Confirm
        title="Delete this flashcard?"
        description="The card and its review history will be removed. Past quiz results will remain."
        open={Boolean(deleting)}
        onClose={() => setDeleting(null)}
        onConfirm={() => {
          if (!deleting) return;
          setData((d) => ({
            ...d,
            cards: d.cards.filter((c) => c.id !== deleting.id),
            reviews: d.reviews.filter((r) => r.cardId !== deleting.id),
          }));
          toast.success("Flashcard deleted");
        }}
      />
      {verify && (
        <Modal
          title="Verify against the source"
          description="Only confirm after checking the question and answer against the original material."
          open
          onClose={() => setVerify(null)}
          wide
        >
          <h3 className="font-semibold">{verify.question}</h3>
          <p className="card-answer">{verify.answer}</p>
          <div className="source-excerpt">
            <strong>Original source</strong>
            {verify.source}
          </div>
          {data.courses.find((c) => c.id === verify.courseId)?.demo && (
            <p className="demo-note">
              This is illustrative demonstration content, not verified university material.
            </p>
          )}
          <div className="form-actions">
            <Button variant="outline" onClick={() => setVerify(null)}>
              Cancel
            </Button>
            <Button
              onClick={() => {
                setData((d) => ({
                  ...d,
                  cards: d.cards.map((c) => (c.id === verify.id ? { ...c, verified: true } : c)),
                }));
                setVerify(null);
                toast.success("Flashcard verified");
              }}
            >
              <Check />
              Confirm accurate
            </Button>
          </div>
        </Modal>
      )}
      {history && (
        <Modal
          title="Review history"
          description={history.question}
          open
          onClose={() => setHistory(null)}
        >
          {data.reviews.filter((r) => r.cardId === history.id).length ? (
            <div>
              {data.reviews
                .filter((r) => r.cardId === history.id)
                .slice()
                .reverse()
                .map((r) => (
                  <div className="activity-row" key={r.id}>
                    <Badge tone={r.correct ? "green" : "amber"}>
                      {r.correct ? "Got it" : "Need review"}
                    </Badge>
                    <time className="text-xs text-muted-foreground">
                      {new Date(r.date).toLocaleString()}
                    </time>
                  </div>
                ))}
            </div>
          ) : (
            <Empty
              title="No reviews yet"
              description="Study this card to start recording your progress."
              action={
                <Button asChild>
                  <Link to="/study" search={{ course: history.courseId }}>
                    <Brain />
                    Study course
                  </Link>
                </Button>
              }
            />
          )}
        </Modal>
      )}
    </>
  );
}
