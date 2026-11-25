import { createFileRoute } from "@tanstack/react-router";
import { TermsPage } from "@/features/studylab/legal";
import { pageHead } from "@/features/studylab/shared";

export const Route = createFileRoute("/terms")({
  head: () => pageHead("Terms of Service", "Terms for using Xstarf StudyLab."),
  component: TermsPage,
});
