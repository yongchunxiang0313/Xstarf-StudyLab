import { createFileRoute } from "@tanstack/react-router";
import { CoursesPage } from "@/features/studylab/courses";
import { Ready, pageHead } from "@/features/studylab/shared";
export const Route = createFileRoute("/courses")({
  head: () =>
    pageHead(
      "My Courses",
      "Organize your subjects, materials, and flashcard topic decks in Xstarf StudyLab.",
    ),
  component: Page,
});
function Page() {
  return (
    <Ready>
      <CoursesPage />
    </Ready>
  );
}
