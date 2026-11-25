import { createFileRoute } from "@tanstack/react-router";
import { PrivacyPage } from "@/features/studylab/legal";
import { pageHead } from "@/features/studylab/shared";

export const Route = createFileRoute("/privacy")({
  head: () => pageHead("Privacy Notice", "What Xstarf StudyLab stores about an account."),
  component: PrivacyPage,
});
