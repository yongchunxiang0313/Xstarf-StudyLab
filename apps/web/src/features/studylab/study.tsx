import { useState, useEffect } from "react";
import { Link } from "@tanstack/react-router";
import {
  Brain,
  ArrowRight,
  ArrowLeft,
  RotateCcw,
  Check,
  CircleCheck,
  Clock3,
  ClipboardCheck,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { useLab } from "./store";
import { isDue, percent, nextStudyQueue } from "./model";
import {
  PageHeading,
  Field,
  CourseSelect,
  Empty,
  Badge,
  Verification,
  ProgressBar,
} from "./shared";

type Session = {
  id: string;
  queue: string[];
  index: number;
  graded: number[];
  learned: string[];
  missed: string[];
  hardRepeated: string[];
  initial: number;
  finished: boolean;
  decisions: number;
};
export function StudyPage({ initialCourse }: { initialCourse?: string }) {
  const { data, actions } = useLab();
  const [busy, setBusy] = useState(false);
  const [course, setCourse] = useState(
    initialCourse && data.courses.some((c) => c.id === initialCourse)
      ? initialCourse
      : (data.courses[0]?.id ?? ""),
  );
  const [scope, setScope] = useState("due");
  const [session, setSession] = useState<Session | null>(null);
  const [flipped, setFlipped] = useState(false);
  useEffect(() => {
    if (initialCourse && data.courses.some((c) => c.id === initialCourse)) {
      setCourse(initialCourse);
      setSession(null);
    }
  }, [initialCourse]);
  const courseCards = data.cards.filter((c) => c.courseId === course);
  const selected = courseCards.filter(
    (c) => scope === "all" || isDue(data, c.id) || c.difficulty === "Hard",
  );
  async function start(ids = selected.map((c) => c.id), missedOnly = false) {
    if (!ids.length) return;
    const started = await actions.startStudy(
      course,
      missedOnly ? "missed" : scope === "all" ? "all" : "due",
      ids,
    );
    if (!started) return;
    setSession({
      id: started.id,
      queue: ids,
      index: 0,
      graded: [],
      learned: [],
      missed: [],
      hardRepeated: [],
      initial: ids.length,
      finished: false,
      decisions: 0,
    });
    setFlipped(false);
  }
  const card = data.cards.find((c) => c.id === session?.queue[session.index]);
  async function grade(correct: boolean) {
    if (!session || !card || busy || session.graded.includes(session.index)) return;
    setBusy(true);
    const review = await actions.recordReview(card.id, correct, session.id);
    setBusy(false);
    if (!review) return;
    const repeatHard = card.difficulty === "Hard" && !session.hardRepeated.includes(card.id);
    const next = nextStudyQueue(
      session.queue,
      session.index,
      card.id,
      correct,
      repeatHard,
      session.graded,
    );
    const learned = correct
      ? [...new Set([...session.learned, card.id])]
      : session.learned.filter((id) => id !== card.id);
    const missed = correct
      ? session.missed.filter((id) => id !== card.id)
      : [...new Set([...session.missed, card.id])];
    setSession({
      ...session,
      queue: next.queue,
      index: next.index,
      graded: [...session.graded, session.index],
      learned,
      missed,
      hardRepeated: repeatHard ? [...session.hardRepeated, card.id] : session.hardRepeated,
      finished: next.finished,
      decisions: session.decisions + 1,
    });
    if (next.finished) void actions.finishStudy(session.id);
    setFlipped(false);
  }
  function move(step: number) {
    if (!session) return;
    const index = Math.max(0, Math.min(session.queue.length - 1, session.index + step));
    setSession({ ...session, index });
    setFlipped(false);
  }
  return (
    <>
      <PageHeading
        title="Study Mode"
        description="Recall it. Check it. Come back to what needs another look."
      />
      {!data.cards.length ? (
        <Empty
          title="Your study deck is waiting"
          description="Create flashcards from your material to begin a study session."
          action={
            <Button asChild>
              <Link to="/materials">
                Add material <ArrowRight />
              </Link>
            </Button>
          }
        />
      ) : !session ? (
        <section className="study-setup">
          <span className="setup-icon">
            <Brain size={30} />
          </span>
          <h2>A focused moment for your knowledge.</h2>
          <p>Choose your course and settle into a review session.</p>
          <Field label="Course">
            <CourseSelect value={course} onChange={setCourse} />
          </Field>
          <Field label="Review set">
            <select value={scope} onChange={(e) => setScope(e.target.value)}>
              <option value="due">Due for review & difficult cards</option>
              <option value="all">All flashcards</option>
            </select>
          </Field>
          <div className="setup-summary">
            <span>
              <strong>{selected.length}</strong> cards in this session
            </span>
            <span>
              <strong>{courseCards.filter((c) => c.difficulty === "Hard").length}</strong> difficult
              cards
            </span>
          </div>
          <Button size="lg" disabled={!selected.length} onClick={() => void start()}>
            <Brain />
            Start session <ArrowRight />
          </Button>
          {!selected.length && (
            <p className="page-description">
              No cards due right now. Choose all flashcards to keep studying.
            </p>
          )}
        </section>
      ) : session.finished ? (
        <section className="summary">
          <span className="summary-icon">
            <CircleCheck size={32} />
          </span>
          <h2>That’s progress worth keeping.</h2>
          <p>
            Your review history is saved.{" "}
            {session.missed.length
              ? "Give the missed cards another pass when you’re ready."
              : "A little more knowledge, a little more confidence."}
          </p>
          <div className="summary-stats">
            <div>
              <strong>{session.decisions}</strong>
              <small>Reviews recorded</small>
            </div>
            <div>
              <strong>{session.learned.length}</strong>
              <small>Got it</small>
            </div>
            <div>
              <strong>{session.missed.length}</strong>
              <small>Need review</small>
            </div>
          </div>
          <div className="summary-actions">
            {session.missed.length > 0 && (
              <Button onClick={() => void start(session.missed, true)}>
                <RotateCcw />
                Review missed cards
              </Button>
            )}
            <Button variant="outline" onClick={() => setSession(null)}>
              New session
            </Button>
            <Button asChild>
              <Link to="/quiz">
                <ClipboardCheck />
                Take a quiz
              </Link>
            </Button>
          </div>
        </section>
      ) : card ? (
        <section className="study-workspace">
          <div className="session-top">
            <span>
              {data.courses.find((c) => c.id === course)?.code || "Study session"} · {card.topic}
            </span>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                void actions.finishStudy(session.id);
                setSession({ ...session, finished: true });
              }}
            >
              End session
            </Button>
          </div>
          <div className="session-progress">
            <div className="session-top">
              <span>
                Card {session.index + 1} of {session.queue.length}
              </span>
              <span>
                {session.learned.length} learned · {session.missed.length} to review
              </span>
            </div>
            <ProgressBar value={percent(session.graded.length, session.queue.length)} />
          </div>
          <Button
            variant="ghost"
            className="flip-card"
            aria-label={flipped ? "Show question" : "Flip to answer"}
            aria-pressed={flipped}
            onClick={() => setFlipped((v) => !v)}
          >
            <Badge tone="blue">{flipped ? "ANSWER" : "QUESTION"}</Badge>
            <h2 className={flipped ? "card-answer-text" : ""}>
              {flipped ? card.answer : card.question}
            </h2>
            <RotateCcw className="flip-icon" />
          </Button>
          {flipped && (
            <div className="source-excerpt study-source">
              <strong>Original source · {card.verified ? "Verified" : "Unverified"}</strong>
              {card.source || "No source provided."}
            </div>
          )}
          <div className="study-controls">
            <Button
              variant="outline"
              disabled={!flipped || busy || session.graded.includes(session.index)}
              onClick={() => void grade(false)}
            >
              <RotateCcw />
              Need Review
            </Button>
            <Button
              variant="success"
              disabled={!flipped || busy || session.graded.includes(session.index)}
              onClick={() => void grade(true)}
            >
              <Check />
              Got It
            </Button>
          </div>
          <div className="study-navigation">
            <Button variant="ghost" disabled={session.index === 0} onClick={() => move(-1)}>
              <ArrowLeft />
              Previous
            </Button>
            <span>
              {session.graded.includes(session.index)
                ? "Review recorded"
                : card.difficulty === "Hard"
                  ? "Difficult card · returns once for reinforcement"
                  : `${session.missed.length} cards in the missed-card queue`}
            </span>
            <Button
              variant="ghost"
              disabled={session.index >= session.queue.length - 1}
              onClick={() => move(1)}
            >
              Next
              <ArrowRight />
            </Button>
          </div>
        </section>
      ) : (
        <Empty
          title="This card is no longer available"
          description="Start another session with your current deck."
          action={<Button onClick={() => setSession(null)}>New session</Button>}
        />
      )}
    </>
  );
}
