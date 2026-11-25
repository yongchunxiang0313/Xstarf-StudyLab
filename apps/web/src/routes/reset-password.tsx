import { createFileRoute } from "@tanstack/react-router";
import { ResetPasswordPage } from "@/features/studylab/token-pages";
import { pageHead } from "@/features/studylab/shared";

export const Route = createFileRoute("/reset-password")({
  head: () => pageHead("Reset password", "Choose a new password for a StudyLab account."),
  component: ResetPasswordPage,
});
