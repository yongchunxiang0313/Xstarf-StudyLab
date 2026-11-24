import { createFileRoute } from "@tanstack/react-router";
import { SettingsPage } from "@/features/studylab/settings";
import { Ready, pageHead } from "@/features/studylab/shared";
export const Route = createFileRoute("/settings")({
  head: () =>
    pageHead(
      "Settings",
      "Export, back up, restore, and manage your private local StudyLab learning data.",
    ),
  component: Page,
});
function Page() {
  return (
    <Ready>
      <SettingsPage />
    </Ready>
  );
}
