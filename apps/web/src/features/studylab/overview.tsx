import { useState } from "react";
import { Link } from "@tanstack/react-router";
import {
  BookOpen,
  Layers,
  Clock3,
  Target,
  Plus,
  ArrowRight,
  Brain,
  ClipboardCheck,
  Sparkles,
  ShieldCheck,
  Check,
  Files,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { useLab } from "./store";
import { stats, percent, type LabData } from "./model";
import { CourseCard, CourseEditor } from "./courses";
import { PageHeading, SectionTitle, Empty } from "./shared";

export function StatsGrid({ analytics = false }: { analytics?: boolean }) {
  const { data } = useLab();
  const s = stats(data);
  const quizCorrect = data.quizzes.reduce(
    (n, q) => n + q.results.filter((r) => r.correct).length,
    0,
  );
  const quizTotal = data.quizzes.reduce((n, q) => n + q.results.length, 0);
  const rows = analytics
    ? [
        {
          name: "Total reviews",
          value: s.reviews,
          caption: "Recorded study decisions",
          icon: Brain,
          tone: "",
        },
        {
          name: "Quizzes completed",
          value: data.quizzes.length,
          caption: "Saved quiz attempts",
          icon: ClipboardCheck,
          tone: "",
        },
        {
          name: "Quiz accuracy",
          value: `${percent(quizCorrect, quizTotal)}%`,
          caption: quizTotal
            ? `${quizCorrect} of ${quizTotal} answers correct`
            : "No quiz answers recorded yet",
          icon: Target,
          tone: "green",
        },
        {
          name: "Overall mastery",
          value: `${s.mastery}%`,
          caption: `${s.mastered} of ${s.cards} cards learned`,
          icon: Check,
          tone: "amber",
        },
      ]
    : [
        {
          name: "Active courses",
          value: s.courses,
          caption: `${data.courses.filter((c) => c.demo).length} demonstration · ${data.courses.filter((c) => !c.demo).length} personal`,
          icon: BookOpen,
          tone: "",
        },
        {
          name: "Total flashcards",
          value: s.cards,
          caption: `Across ${new Set(data.cards.map((c) => c.courseId + ":" + c.topic)).size} topic decks`,
          icon: Layers,
          tone: "",
        },
        {
          name: "Due for review",
          value: s.due,
          caption: s.due ? "Ready for your next study session" : "You’re all caught up",
          icon: Clock3,
          tone: "amber",
        },
        {
          name: "Overall mastery",
          value: `${s.mastery}%`,
          caption: `${s.mastered} of ${s.cards} cards learned`,
          icon: Target,
          tone: "green",
        },
      ];
  return (
    <div className="stats-grid">
      {rows.map((row) => (
        <article className="stat-card" key={row.name}>
          <div className="stat-top">
            <span className="stat-label">{row.name}</span>
            <span className={`stat-icon ${row.tone}`}>
              <row.icon size={17} />
            </span>
          </div>
          <p className="stat-value">{row.value}</p>
          <p className="stat-caption">{row.caption}</p>
        </article>
      ))}
    </div>
  );
}
export function WeeklyChart() {
  const { data } = useLab();
  const days = Array.from({ length: 7 }, (_, i) => {
    const date = new Date();
    date.setHours(0, 0, 0, 0);
    date.setDate(date.getDate() - 6 + i);
    const end = date.getTime() + 86400000;
    return {
      label: date.toLocaleDateString("en-US", { weekday: "short" }),
      count: data.reviews.filter(
        (r) => new Date(r.date).getTime() >= date.getTime() && new Date(r.date).getTime() < end,
      ).length,
    };
  });
  const max = Math.max(1, ...days.map((d) => d.count));
  const total = days.reduce((n, d) => n + d.count, 0);
  return (
    <div className="chart-panel">
      <div className="chart-topline">
        <span>
          <strong>{total}</strong> reviews this week
        </span>
        <span>Last 7 days</span>
      </div>
      <div
        className="chart-bars"
        role="img"
        aria-label={days.map((d) => `${d.label}: ${d.count} reviews`).join(", ")}
      >
        {days.map((d, i) => (
          <div className="chart-column" key={i} title={`${d.label}: ${d.count} reviews`}>
            <div
              className="chart-bar"
              style={{
                height: `${Math.max(2, (d.count / max) * 100)}%`,
                opacity: d.count ? 1 : 0.15,
              }}
            />
          </div>
        ))}
      </div>
      <div className="chart-days">
        {days.map((d, i) => (
          <span key={i}>{d.label}</span>
        ))}
      </div>
    </div>
  );
}
export function activityEntries(data: LabData) {
  return [
    ...data.reviews.map((r) => ({
      id: r.id,
      date: r.date,
      title: r.correct ? "Flashcard marked as learned" : "Flashcard added to review queue",
      detail: data.cards.find((c) => c.id === r.cardId)?.question ?? "Reviewed card",
      icon: Brain,
    })),
    ...data.quizzes.map((q) => ({
      id: q.id,
      date: q.date,
      title: `Quiz completed · ${percent(q.results.filter((r) => r.correct).length, q.results.length)}%`,
      detail: data.courses.find((c) => c.id === q.courseId)?.name ?? "Course quiz",
      icon: ClipboardCheck,
    })),
    ...data.materials.map((m) => ({
      id: m.id,
      date: m.createdAt,
      title: "Course material saved",
      detail: m.title,
      icon: Files,
    })),
    ...data.cards
      .filter((c) => !c.id.startsWith("demo-card-"))
      .map((c) => ({
        id: c.id,
        date: c.createdAt,
        title: "Flashcard created",
        detail: c.question,
        icon: Layers,
      })),
  ].sort((a, b) => new Date(b.date).getTime() - new Date(a.date).getTime());
}
export function OverviewPage() {
  const { data } = useLab();
  const s = stats(data);
  const [create, setCreate] = useState(false);
  const recent = activityEntries(data).slice(0, 3);
  return (
    <>
      <PageHeading
        eyebrow="YOUR LEARNING WORKSPACE"
        title="A little progress, every day."
        description="Welcome to StudyLab. Pick up where you left off, or start something new."
        action={
          <Button onClick={() => setCreate(true)}>
            <Plus />
            New course
          </Button>
        }
      />
      <StatsGrid />
      <section className="study-banner">
        <div className="study-banner-copy">
          <p className="eyebrow">MAKE IT A STUDY DAY</p>
          <h2>
            {s.due
              ? `${s.due} cards. One step closer to mastery.`
              : "Your next learning session starts here."}
          </h2>
          <p>
            {s.due
              ? "A focused review now makes the next lecture feel a little easier."
              : "Build a deck from your course materials and make knowledge stick."}
          </p>
          <div className="banner-actions">
            <Button variant="hero" asChild>
              <Link to="/study" search={{}}>
                <Brain />
                Start studying <ArrowRight />
              </Link>
            </Button>
            <Button variant="heroOutline" asChild>
              <Link to="/quiz">
                <ClipboardCheck />
                Take a quiz
              </Link>
            </Button>
          </div>
        </div>
        <svg className="banner-art" viewBox="0 0 210 155" aria-hidden="true">
          <g fill="none" stroke="currentColor" strokeWidth="1.3">
            <rect x="66" y="13" width="110" height="122" rx="7" transform="rotate(14 120 74)" />
            <rect x="49" y="18" width="110" height="122" rx="7" transform="rotate(6 104 79)" />
            <rect x="32" y="26" width="110" height="122" rx="7" fill="var(--hero)" />
            <path d="M51 96h72M51 105h56M51 114h62" />
            <path d="m158 124 7 7 14-15" stroke="var(--hero-light)" strokeWidth="2" />
          </g>
          <text x="51" y="51" fill="var(--hero-light)" fontSize="8">
            KNOWLEDGE, RETAINED.
          </text>
          <text x="52" y="80" fill="var(--primary-foreground)" fontSize="19" fontWeight="600">
            Q → A
          </text>
          <circle cx="165" cy="125" r="19" fill="var(--hero)" stroke="currentColor" />
          <path d="m157 125 6 6 11-13" fill="none" stroke="var(--hero-light)" strokeWidth="2" />
        </svg>
      </section>
      <div className="dashboard-grid">
        <section>
          <SectionTitle title="Your courses">
            <Link to="/courses">
              View all courses <ArrowRight size={13} />
            </Link>
          </SectionTitle>
          {data.courses.length ? (
            data.courses.slice(0, 2).map((c) => (
              <div key={c.id} className="mb-4">
                <CourseCard course={c} compact />
              </div>
            ))
          ) : (
            <Empty
              title="Make room for a new subject"
              description="Add your first course and begin building your own study library."
            />
          )}
          <Button variant="outline" className="add-course-tile" onClick={() => setCreate(true)}>
            <Plus />
            Add a new course
          </Button>
          <div className="learning-note">
            <ShieldCheck size={19} />
            <div>
              <strong>A private place to make knowledge stick.</strong>
              <p>
                Your notes, decks, and progress are visible only to your account. Export a backup
                whenever you need one.
              </p>
            </div>
          </div>
        </section>
        <div className="dashboard-side">
          <section>
            <SectionTitle title="Recent activity">
              <Link to="/analytics">
                View all <ArrowRight size={13} />
              </Link>
            </SectionTitle>
            <div className="activity-panel">
              {recent.length ? (
                recent.map((item) => (
                  <div className="activity-row" key={item.id}>
                    <span className="activity-icon">
                      <item.icon size={15} />
                    </span>
                    <div>
                      <strong>{item.title}</strong>
                      <p>{item.detail}</p>
                      <time>
                        {new Date(item.date).toLocaleString("en-US", {
                          month: "short",
                          day: "numeric",
                          hour: "numeric",
                          minute: "2-digit",
                        })}
                      </time>
                    </div>
                  </div>
                ))
              ) : (
                <>
                  <div className="activity-row">
                    <span className="activity-icon">
                      <BookOpen size={15} />
                    </span>
                    <div>
                      <strong>Your workspace is ready</strong>
                      <p>
                        {data.courses.some((c) => c.demo)
                          ? "15 illustrative algorithm cards are ready to explore."
                          : "Add a course to begin your learning journey."}
                      </p>
                      <time>No study activity yet</time>
                    </div>
                  </div>
                  <div className="activity-empty">
                    Your study sessions, new cards, and
                    <br />
                    quiz results will appear here.
                  </div>
                </>
              )}
            </div>
          </section>
          <section className="weekly-section">
            <SectionTitle title="Your learning rhythm">
              <span className="text-xs text-muted-foreground">This week</span>
            </SectionTitle>
            <WeeklyChart />
            <div className="learning-note">
              <Sparkles size={17} />
              <div>
                <strong>Consistency over cramming.</strong>
                <p>Even a short review builds a stronger foundation for tomorrow.</p>
              </div>
            </div>
          </section>
        </div>
      </div>
      {create && <CourseEditor open onClose={() => setCreate(false)} />}
    </>
  );
}
