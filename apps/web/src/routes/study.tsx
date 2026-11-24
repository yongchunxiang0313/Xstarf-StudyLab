import { createFileRoute } from "@tanstack/react-router";
import { StudyPage } from "@/features/studylab/study";
import { Ready, pageHead } from "@/features/studylab/shared";
export const Route = createFileRoute("/study")({
  validateSearch: (search: Record<string, unknown>): { course?: string } =>
    typeof search["course"] === "string" ? { course: search["course"] } : {},
  head: () =>
    pageHead(
      "Study Mode",
      "Review course flashcards, revisit missed and difficult cards, and save your learning progress.",
    ),
  component: Page,
});
function Page() {
  const { course } = Route.useSearch();
  return (
    <Ready>
      <StudyPage {...(course ? { initialCourse: course } : {})} />
    </Ready>
  );
}
