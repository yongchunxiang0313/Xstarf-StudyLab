import type { Candidate, Course, Flashcard, LabData, Material, Quiz, Review } from "./model";

export type User = {
  email: string;
  username: string | null;
  displayName: string;
  phone: string | null;
  emailVerified: boolean;
  createdAt: string | null;
  passwordChangedAt: string | null;
};
export type Session = { user: User; csrfToken: string };
export type AuthConfig = {
  registrationOpen: boolean;
  emailEnabled: boolean;
  termsVersion: string;
  privacyVersion: string;
  minPasswordLength: number;
};
export type Registration = {
  displayName: string;
  username: string;
  email: string;
  phone: string;
  password: string;
  acceptTerms: boolean;
};
export type Profile = { displayName: string; username: string; phone: string };
export type AccountSession = {
  id: string;
  current: boolean;
  createdAt: string;
  lastSeenAt: string;
  expiresAt: string;
  userAgent: string;
  ipAddress: string;
};
export type SecurityEvent = {
  kind: string;
  createdAt: string;
  ipAddress: string;
  userAgent: string;
};
export type Chunk = { id: string; ordinal: number; locator: string; text: string };
export type ImportCounts = Record<
  "courses" | "materials" | "cards" | "reviews" | "quizzes",
  number
>;
export type ImportResult = {
  created: ImportCounts;
  skipped: ImportCounts;
  verification_reset: number;
};
export type UploadPolicy = {
  extensions: string[];
  maxUploadBytes: number;
  quotaBytes: number;
  usedBytes: number;
  ocr: boolean;
};
export type CourseInput = Pick<Course, "name" | "code" | "semester" | "description">;
export type CardInput = Pick<
  Flashcard,
  "courseId" | "question" | "answer" | "topic" | "source" | "difficulty"
>;
export type QuizAnswer = {
  cardId: string;
  response: string;
  format: "multiple_choice" | "short_answer";
};

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

let csrfToken = "";
export function setCsrfToken(token: string) {
  csrfToken = token;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (method !== "GET") headers["X-CSRF-Token"] = csrfToken;
  let payload: BodyInit | null = null;
  if (body instanceof Blob) {
    headers["Content-Type"] = "application/octet-stream";
    payload = body;
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      body: payload,
      credentials: "same-origin",
    });
  } catch {
    throw new ApiError(0, "network_error", "The StudyLab server could not be reached.");
  }
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  let json: unknown = undefined;
  try {
    json = text ? JSON.parse(text) : undefined;
  } catch {
    // Non-JSON bodies come from proxies (e.g. 502 pages); handled below.
  }
  if (!response.ok) {
    const error = (json as { error?: { code?: string; message?: string } } | undefined)?.error;
    throw new ApiError(
      response.status,
      error?.code ?? "http_error",
      error?.message ??
        (response.status >= 500
          ? "The StudyLab server is unavailable. Try again shortly."
          : `Request failed (${response.status}).`),
    );
  }
  return json as T;
}

const get = <T>(path: string) => request<T>("GET", path);
const post = <T>(path: string, body?: unknown) => request<T>("POST", path, body ?? {});
const put = <T>(path: string, body: unknown) => request<T>("PUT", path, body);
const del = (path: string) => request<void>("DELETE", path);

export const api = {
  authConfig: () => get<AuthConfig>("/v1/auth/config"),
  me: () => get<Session>("/v1/auth/me"),
  login: (identifier: string, password: string) =>
    post<Session>("/v1/auth/login", { identifier, password }),
  register: (form: Registration) =>
    post<{ status: string }>("/v1/auth/register", { ...form, phone: form.phone || null }),
  verifyEmail: (token: string) => post<void>("/v1/auth/verify-email", { token }),
  resendVerification: (email: string) =>
    post<{ status: string }>("/v1/auth/resend-verification", { email }),
  requestPasswordReset: (identifier: string) =>
    post<{ status: string }>("/v1/auth/password-reset", { identifier }),
  resetPassword: (token: string, newPassword: string) =>
    post<void>("/v1/auth/password-reset/confirm", { token, newPassword }),
  confirmEmailChange: (token: string) => post<void>("/v1/auth/email-change/confirm", { token }),
  logout: () => post<void>("/v1/auth/logout"),
  changePassword: (currentPassword: string, newPassword: string) =>
    post<void>("/v1/auth/password", { currentPassword, newPassword }),

  updateProfile: (profile: Profile) =>
    put<User>("/v1/account/profile", { ...profile, phone: profile.phone || null }),
  changeEmail: (newEmail: string, password: string) =>
    post<{ status: string }>("/v1/account/email", { newEmail, password }),
  sessions: () => get<AccountSession[]>("/v1/account/sessions"),
  revokeSession: (id: string) => del(`/v1/account/sessions/${id}`),
  revokeOtherSessions: () => post<{ revoked: number }>("/v1/account/sessions/revoke-others"),
  securityEvents: () => get<SecurityEvent[]>("/v1/account/events"),
  accountExportUrl: "/api/v1/account/export",
  deleteAccount: (password: string, confirmation: string) =>
    post<void>("/v1/account/delete", { password, confirmation }),

  workspace: () => get<LabData>("/v1/workspace"),
  resetWorkspace: () => post<void>("/v1/workspace/reset", { confirm: true }),
  addDemo: () => post<LabData>("/v1/workspace/demo"),
  removeDemo: () => del("/v1/workspace/demo"),

  createCourse: (input: CourseInput) => post<Course>("/v1/courses", input),
  updateCourse: (id: string, input: CourseInput) => put<Course>(`/v1/courses/${id}`, input),
  deleteCourse: (id: string) => del(`/v1/courses/${id}`),

  uploadPolicy: () => get<UploadPolicy>("/v1/upload-policy"),
  createNote: (courseId: string, title: string, content: string) =>
    post<Material>("/v1/materials", { courseId, title, content }),
  updateNote: (id: string, title: string, content: string) =>
    put<Material>(`/v1/materials/${id}`, { title, content }),
  uploadFile: (courseId: string, file: File, title: string) =>
    request<Material>(
      "POST",
      `/v1/courses/${courseId}/materials/upload?${new URLSearchParams({ filename: file.name, title })}`,
      file,
    ),
  material: (id: string) => get<{ material: Material; chunks: Chunk[] }>(`/v1/materials/${id}`),
  reprocessMaterial: (id: string) => post<Material>(`/v1/materials/${id}/reprocess`),
  deleteMaterial: (id: string) => del(`/v1/materials/${id}`),
  candidates: (id: string, topic: string) =>
    post<Candidate[]>(`/v1/materials/${id}/candidates`, { topic }),
  fileUrl: (id: string) => `/api/v1/materials/${id}/file`,

  createCard: (input: CardInput) => post<Flashcard>("/v1/flashcards", input),
  updateCard: (id: string, input: CardInput) => put<Flashcard>(`/v1/flashcards/${id}`, input),
  addCards: (courseId: string, cards: Candidate[]) =>
    post<Flashcard[]>("/v1/flashcards/batch", { courseId, cards }),
  verifyCard: (id: string) => post<Flashcard>(`/v1/flashcards/${id}/verify`),
  deleteCard: (id: string) => del(`/v1/flashcards/${id}`),

  startStudy: (courseId: string, scope: "due" | "all" | "missed", cardIds: string[]) =>
    post<{ id: string }>("/v1/study/sessions", { courseId, scope, cardIds }),
  finishStudy: (id: string) => post<void>(`/v1/study/sessions/${id}/finish`),
  review: (cardId: string, correct: boolean, studySessionId?: string) =>
    post<Review>("/v1/reviews", { cardId, correct, studySessionId }),
  submitQuiz: (courseId: string, answers: QuizAnswer[]) =>
    post<{ quiz: Quiz; reviews: Review[] }>("/v1/quizzes", { courseId, answers }),

  exportUrl: "/api/v1/backup/export",
  importData: (data: unknown, source: "browser_storage" | "backup_file") =>
    post<{ result: ImportResult; workspace: LabData }>("/v1/backup/import", { source, data }),
  restore: (data: unknown) =>
    post<{ result: ImportResult; workspace: LabData }>("/v1/backup/restore", {
      confirm: true,
      data,
    }),
};
