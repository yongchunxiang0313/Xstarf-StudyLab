import { useState } from "react";
import { Link } from "@tanstack/react-router";
import { ArrowRight, Clock3 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useLab } from "./store";
import { isMastered, percent } from "./model";
import { PageHeading, SectionTitle, ProgressBar, Empty, Badge, CourseSelect } from "./shared";
import { StatsGrid, WeeklyChart, activityEntries } from "./overview";
export function AnalyticsPage() {
  const { data } = useLab();
  const [course, setCourse] = useState("all");
  const courses = data.courses.filter((c) => course === "all" || c.id === course);
  const cards = data.cards.filter((c) => course === "all" || c.courseId === course);
  const ids = new Set(cards.map((c) => c.id));
  const reviews = data.reviews.filter((r) => ids.has(r.cardId));
  const topics = [...new Set(cards.map((c) => c.topic))]
    .map((topic) => {
      const topicCards = cards.filter((c) => c.topic === topic);
      const topicIds = new Set(topicCards.map((c) => c.id));
      const misses = reviews.filter((r) => topicIds.has(r.cardId) && !r.correct).length;
      return {
        topic,
        misses,
        hard: topicCards.filter((c) => c.difficulty === "Hard").length,
        total: topicCards.length,
        mastery: percent(
          topicCards.filter((c) => isMastered(data, c.id)).length,
          topicCards.length,
        ),
      };
    })
    .sort((a, b) => b.misses - a.misses || b.hard - a.hard);
  const quizzes = data.quizzes
    .filter((q) => course === "all" || q.courseId === course)
    .slice()
    .reverse();
  const activity = activityEntries(data).slice(0, 20);
  return (
    <>
      <PageHeading
        title="Analytics"
        description="A clear view of what you’ve learned—and what deserves another look."
      />
      <StatsGrid analytics />
      <div className="toolbar">
        <CourseSelect value={course} onChange={setCourse} all />
        <span className="result-count">{reviews.length} reviews in this selection</span>
      </div>
      <div className="analytics-grid">
        <section>
          <SectionTitle title="Mastery by course" />
          {courses.length ? (
            courses.map((c) => {
              const cc = cards.filter((x) => x.courseId === c.id);
              const learned = cc.filter((x) => isMastered(data, x.id)).length;
              return (
                <div className="mastery-row" key={c.id}>
                  <div className="mastery-row-top">
                    <div>
                      <strong>
                        {c.code ? `${c.code} · ` : ""}
                        {c.name}
                      </strong>
                      <p>
                        {learned} of {cc.length} cards learned {c.demo ? "· Demo course" : ""}
                      </p>
                    </div>
                    <strong>{percent(learned, cc.length)}%</strong>
                  </div>
                  <ProgressBar value={percent(learned, cc.length)} />
                </div>
              );
            })
          ) : (
            <Empty
              title="No courses yet"
              description="Create a course to begin tracking your progress."
            />
          )}
          <div className="weekly-section">
            <SectionTitle title="Review activity · all courses" />
            <WeeklyChart />
          </div>
        </section>
        <section>
          <SectionTitle title="Topics to revisit" />
          {topics.filter((t) => t.misses || t.hard).length ? (
            topics
              .filter((t) => t.misses || t.hard)
              .map((t) => (
                <div className="mastery-row" key={t.topic}>
                  <div className="mastery-row-top">
                    <div>
                      <strong>{t.topic}</strong>
                      <p>
                        {t.misses} missed reviews · {t.hard} difficult cards
                      </p>
                    </div>
                    <Badge tone="amber">{t.mastery}% learned</Badge>
                  </div>
                  <ProgressBar value={t.mastery} />
                </div>
              ))
          ) : (
            <Empty
              title="No difficult topics recorded"
              description="Missed reviews and cards marked Hard will appear here."
            />
          )}
          <div className="learning-note">
            <Clock3 size={18} />
            <div>
              <strong>Mastery follows your latest review.</strong>
              <p>
                A card is learned when its most recent review is correct. Learned cards become due
                again after 24 hours.
              </p>
            </div>
          </div>
        </section>
      </div>
      <section className="weekly-section">
        <SectionTitle title="Quiz history">
          <Button variant="link" asChild>
            <Link to="/quiz">
              Take a quiz <ArrowRight />
            </Link>
          </Button>
        </SectionTitle>
        {quizzes.length ? (
          <div className="table-wrap">
            <table className="lab-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Course</th>
                  <th>Questions</th>
                  <th>Correct</th>
                  <th>Score</th>
                </tr>
              </thead>
              <tbody>
                {quizzes.map((q) => (
                  <tr key={q.id}>
                    <td>{new Date(q.date).toLocaleString()}</td>
                    <td>
                      {data.courses.find((c) => c.id === q.courseId)?.code ||
                        data.courses.find((c) => c.id === q.courseId)?.name}
                    </td>
                    <td>{q.results.length}</td>
                    <td>{q.results.filter((r) => r.correct).length}</td>
                    <td>
                      <Badge
                        tone={
                          percent(q.results.filter((r) => r.correct).length, q.results.length) >= 70
                            ? "green"
                            : "amber"
                        }
                      >
                        {percent(q.results.filter((r) => r.correct).length, q.results.length)}%
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="activity-empty">
            No completed quizzes yet. Your scores will appear after your first quiz.
          </p>
        )}
      </section>
      <section className="weekly-section">
        <SectionTitle title="Learning history · all courses" />
        {activity.length ? (
          <div className="table-wrap">
            <table className="lab-table">
              <thead>
                <tr>
                  <th>Activity</th>
                  <th>Details</th>
                  <th>Recorded</th>
                </tr>
              </thead>
              <tbody>
                {activity.map((a) => (
                  <tr key={a.id}>
                    <td>{a.title}</td>
                    <td>{a.detail}</td>
                    <td>{new Date(a.date).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="activity-empty">
            Your workspace has no learning activity yet. All statistics update from your actual
            reviews and quizzes.
          </p>
        )}
      </section>
    </>
  );
}
