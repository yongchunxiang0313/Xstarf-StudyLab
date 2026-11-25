import { createFileRoute } from "@tanstack/react-router";
import { VerifyEmailPage } from "@/features/studylab/token-pages";
import { pageHead } from "@/features/studylab/shared";

export const Route = createFileRoute("/verify-email")({
  head: () => pageHead("Verify email", "Confirm the email address for a StudyLab account."),
  component: VerifyEmailPage,
});
