import { createFileRoute } from "@tanstack/react-router";
import { AnalyticsPage } from "@/features/studylab/analytics";
import { Ready, pageHead } from "@/features/studylab/shared";
export const Route = createFileRoute("/analytics")({
  head: () =>
    pageHead(
      "Analytics",
      "See actual study reviews, course mastery, difficult topics, and quiz results.",
    ),
  component: Page,
});
function Page() {
  return (
    <Ready>
      <AnalyticsPage />
    </Ready>
  );
}
