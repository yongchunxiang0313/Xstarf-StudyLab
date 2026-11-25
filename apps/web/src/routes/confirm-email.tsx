import { createFileRoute } from "@tanstack/react-router";
import { ConfirmEmailPage } from "@/features/studylab/token-pages";
import { pageHead } from "@/features/studylab/shared";

export const Route = createFileRoute("/confirm-email")({
  head: () => pageHead("Confirm email", "Confirm a new email address for a StudyLab account."),
  component: ConfirmEmailPage,
});
