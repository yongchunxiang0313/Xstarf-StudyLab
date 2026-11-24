import { createFileRoute } from "@tanstack/react-router";
import { MaterialsPage } from "@/features/studylab/materials";
import { Ready, pageHead } from "@/features/studylab/shared";
export const Route = createFileRoute("/materials")({
  head: () =>
    pageHead(
      "Course Materials",
      "Save notes, import text, and extract source-linked flashcards locally in Xstarf StudyLab.",
    ),
  component: Page,
});
function Page() {
  return (
    <Ready>
      <MaterialsPage />
    </Ready>
  );
}
