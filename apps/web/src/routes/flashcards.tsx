import { createFileRoute } from "@tanstack/react-router";
import { FlashcardsPage } from "@/features/studylab/flashcards";
import { Ready, pageHead } from "@/features/studylab/shared";
export const Route = createFileRoute("/flashcards")({
  head: () =>
    pageHead(
      "Flashcards",
      "Create, search, edit, and verify course flashcards against their original source.",
    ),
  component: Page,
});
function Page() {
  return (
    <Ready>
      <FlashcardsPage />
    </Ready>
  );
}
