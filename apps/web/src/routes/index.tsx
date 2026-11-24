import { createFileRoute } from "@tanstack/react-router";
import { OverviewPage } from "@/features/studylab/overview";
import { Ready, pageHead } from "@/features/studylab/shared";
export const Route = createFileRoute("/")({
  head: () =>
    pageHead(
      "Overview",
      "Your courses, flashcards, review progress, and recent learning activity in Xstarf StudyLab.",
    ),
  component: Index,
});
function Index() {
  return (
    <Ready>
      <OverviewPage />
    </Ready>
  );
}
