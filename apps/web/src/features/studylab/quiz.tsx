import { useState } from "react";
import { Link } from "@tanstack/react-router";
import { ClipboardCheck, ArrowRight, ArrowLeft, Trophy, RotateCcw, Brain } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useLab } from "./store";
import {
  uid,
  quizChoices,
  shuffle,
  answerMatches,
  recordReview,
  percent,
  type Flashcard,
  type Quiz,
} from "./model";
import { PageHeading, Field, CourseSelect, Empty, Badge, ProgressBar } from "./shared";

type Question = { card: Flashcard; options: string[] };
export function QuizPage() {
  const { data, setData } = useLab();
  const [course, setCourse] = useState(data.courses[0]?.id ?? "");
  const [length, setLength] = useState(5);
  const [mode, setMode] = useState("mixed");
  const [questions, setQuestions] = useState<Question[]>([]);
  const [index, setIndex] = useState(0);
  const [responses, setResponses] = useState<Record<string, string>>({});
  const [result, setResult] = useState<Quiz | null>(null);
  const [missedOnly, setMissedOnly] = useState(false);
  const available = data.cards.filter((c) => c.courseId === course);
  const current = questions[index];
  const response = current ? (responses[current.card.id] ?? "") : "";
  function start(cards = available) {
    setQuestions(
      shuffle(cards)
        .slice(0, Math.min(length, cards.length))
        .map((card) => ({ card, options: mode === "short" ? [] : quizChoices(card, cards) })),
    );
    setIndex(0);
    setResponses({});
    setResult(null);
    setMissedOnly(false);
  }
  function finish() {
    const attempt: Quiz = {
      id: uid(),
      courseId: course,
      date: new Date().toISOString(),
      results: questions.map(({ card }) => ({
        cardId: card.id,
        question: card.question,
        answer: card.answer,
        source: card.source,
        response: responses[card.id] ?? "",
        correct: answerMatches(responses[card.id] ?? "", card.answer),
      })),
    };
    setData((d) => {
      let next = { ...d, quizzes: [...d.quizzes, attempt] };
      for (const r of attempt.results) next = recordReview(next, r.cardId, r.correct);
      return next;
    });
    setResult(attempt);
    setQuestions([]);
  }
  const correct = result?.results.filter((r) => r.correct).length ?? 0;
  const missed = result?.results.filter((r) => !r.correct) ?? [];
  return (
    <>
      <PageHeading
        title="Quiz Mode"
        description="Put your knowledge to the test. Find out what’s sticking."
      />
      {!data.cards.length ? (
        <Empty
          title="A quiz needs a few good questions"
          description="Add flashcards to a course before taking your first quiz."
          action={
            <Button asChild>
              <Link to="/materials">
                Add material <ArrowRight />
              </Link>
            </Button>
          }
        />
      ) : result ? (
        <section className="summary">
          <span className="summary-icon">
            <Trophy size={31} />
          </span>
          <h2>
            {percent(correct, result.results.length)}% ·{" "}
            {correct === result.results.length
              ? "You know your stuff."
              : "A clearer picture of your progress."}
          </h2>
          <p>{data.courses.find((c) => c.id === result.courseId)?.name} · Results saved locally</p>
          <div className="summary-stats">
            <div>
              <strong>{correct}</strong>
              <small>Correct answers</small>
            </div>
            <div>
              <strong>{missed.length}</strong>
              <small>Missed questions</small>
            </div>
            <div>
              <strong>{result.results.length}</strong>
              <small>Total questions</small>
            </div>
          </div>
          <div className="summary-actions">
            {missed.length > 0 && (
              <Button onClick={() => setMissedOnly((v) => !v)}>
                <RotateCcw />
                {missedOnly ? "Show all answers" : "Review incorrect answers"}
              </Button>
            )}
            <Button
              variant="outline"
              onClick={() => {
                setResult(null);
                setQuestions([]);
              }}
            >
              New quiz
            </Button>
            <Button asChild>
              <Link to="/study" search={{ course: result.courseId }}>
                <Brain />
                Study course
              </Link>
            </Button>
          </div>
          <div className="quiz-result-list">
            {(missedOnly ? missed : result.results).map((r, i) => (
              <article className="quiz-result" key={r.cardId}>
                <Badge tone={r.correct ? "green" : "amber"}>
                  {r.correct ? "Correct" : "Needs review"}
                </Badge>
                <h3>
                  {i + 1}. {r.question}
                </h3>
                <p>
                  <strong>Your answer:</strong> {r.response || "Not answered"}
                </p>
                <p>
                  <strong>Correct answer & explanation:</strong> {r.answer}
                </p>
                <div className="source-excerpt">
                  <strong>Source reference</strong>
                  {r.source || "No source provided."}
                </div>
              </article>
            ))}
          </div>
        </section>
      ) : questions.length && current ? (
        <section className="study-workspace">
          <div className="session-top">
            <span>
              Question {index + 1} of {questions.length}
            </span>
            <Badge>{current.options.length ? "Multiple choice" : "Short answer"}</Badge>
          </div>
          <ProgressBar value={percent(index, questions.length)} />
          <div className="quiz-question">
            <Badge tone="blue">{current.card.topic}</Badge>
            <h2>{current.card.question}</h2>
            {current.options.length ? (
              <div className="quiz-options" role="radiogroup" aria-label="Answer choices">
                {current.options.map((option, i) => (
                  <Button
                    role="radio"
                    aria-checked={response === option}
                    key={option}
                    variant="outline"
                    className={`quiz-option ${response === option ? "selected" : ""}`}
                    onClick={() => setResponses({ ...responses, [current.card.id]: option })}
                  >
                    <span className="option-letter">{String.fromCharCode(65 + i)}</span>
                    <span>{option}</span>
                  </Button>
                ))}
              </div>
            ) : (
              <Field
                label="Your answer"
                hint="Short answers are compared with the saved answer, ignoring capitalization, punctuation, and spacing."
              >
                <textarea
                  autoFocus
                  value={response}
                  onChange={(e) =>
                    setResponses({ ...responses, [current.card.id]: e.target.value })
                  }
                  placeholder="Write your answer…"
                />
              </Field>
            )}
          </div>
          <div className="study-navigation">
            <Button variant="outline" disabled={!index} onClick={() => setIndex(index - 1)}>
              <ArrowLeft />
              Previous
            </Button>
            {index === questions.length - 1 ? (
              <Button disabled={!response.trim()} onClick={finish}>
                <ClipboardCheck />
                Finish quiz
              </Button>
            ) : (
              <Button disabled={!response.trim()} onClick={() => setIndex(index + 1)}>
                Next question
                <ArrowRight />
              </Button>
            )}
          </div>
        </section>
      ) : (
        <section className="study-setup">
          <span className="setup-icon">
            <ClipboardCheck size={30} />
          </span>
          <h2>Let’s see what you know.</h2>
          <p>A fresh set of questions, drawn from your own flashcards.</p>
          <Field label="Course">
            <CourseSelect value={course} onChange={setCourse} />
          </Field>
          <div className="form-grid">
            <Field label="Quiz length">
              <input
                type="number"
                aria-label="Quiz length"
                min={1}
                max={Math.max(1, available.length)}
                value={length}
                onChange={(e) =>
                  setLength(
                    Math.max(1, Math.min(available.length || 1, Number(e.target.value) || 1)),
                  )
                }
              />
            </Field>
            <Field label="Question format">
              <select value={mode} onChange={(e) => setMode(e.target.value)}>
                <option value="mixed">Mixed · multiple choice where available</option>
                <option value="short">Short answer</option>
              </select>
            </Field>
          </div>
          <div className="setup-summary">
            <span>
              <strong>{available.length}</strong> cards available
            </span>
            <span>
              <strong>{Math.min(length, available.length)}</strong> questions selected
            </span>
          </div>
          <p className="material-hint">
            Multiple-choice distractors come from other cards in the same course and topic. When
            fewer than two distinct alternatives exist, the question uses short answer.
          </p>
          <Button size="lg" disabled={!available.length} onClick={() => start()}>
            <ClipboardCheck />
            Start quiz <ArrowRight />
          </Button>
        </section>
      )}
    </>
  );
}
