import { createFileRoute } from "@tanstack/react-router";
import { QuizPage } from "@/features/studylab/quiz";
import { Ready, pageHead } from "@/features/studylab/shared";
export const Route = createFileRoute("/quiz")({
  head: () =>
    pageHead(
      "Quiz Mode",
      "Test your course knowledge with multiple-choice and short-answer quizzes in Xstarf StudyLab.",
    ),
  component: Page,
});
function Page() {
  return (
    <Ready>
      <QuizPage />
    </Ready>
  );
}
