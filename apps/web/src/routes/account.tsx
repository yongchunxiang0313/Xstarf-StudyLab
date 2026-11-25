import { createFileRoute } from "@tanstack/react-router";
import { AccountPage } from "@/features/studylab/account";
import { Ready, pageHead } from "@/features/studylab/shared";

export const Route = createFileRoute("/account")({
  head: () =>
    pageHead("Account", "Profile, sessions, and security activity for your StudyLab account."),
  component: Page,
});
function Page() {
  return (
    <Ready>
      <AccountPage />
    </Ready>
  );
}
