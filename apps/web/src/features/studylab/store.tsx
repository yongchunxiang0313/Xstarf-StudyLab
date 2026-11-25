import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { toast } from "sonner";
import {
  api,
  ApiError,
  setCsrfToken,
  type CardInput,
  type CourseInput,
  type QuizAnswer,
  type User,
} from "./api";
import { emptyData, removeCourse, type Candidate, type LabData, type Material } from "./model";
import { useRouterState } from "@tanstack/react-router";
import { AuthScreen, ServerUnavailable } from "./auth";
import { PUBLIC_PATHS } from "./public-paths";

type Status = "loading" | "signed-out" | "unavailable" | "ready";

function useActions(
  setData: (update: (d: LabData) => LabData) => void,
  setSaved: (saved: boolean) => void,
  onSignedOut: () => void,
) {
  return useMemo(() => {
    /** Runs a server call. On failure the error is shown and `undefined` returned; local state
     * only changes from successful server responses. */
    async function run<T>(call: () => Promise<T>): Promise<T | undefined> {
      try {
        const result = await call();
        setSaved(true);
        return result;
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) {
          toast.error("Your session has ended. Sign in again.");
          onSignedOut();
          return undefined;
        }
        setSaved(error instanceof ApiError && error.status > 0 && error.status < 500);
        toast.error(error instanceof Error ? error.message : "Something went wrong.");
        return undefined;
      }
    }
    const upsert = <T extends { id: string }>(items: T[], item: T) =>
      items.some((x) => x.id === item.id)
        ? items.map((x) => (x.id === item.id ? item : x))
        : [...items, item];

    return {
      run,
      async saveCourse(input: CourseInput, id?: string) {
        const course = await run(() =>
          id ? api.updateCourse(id, input) : api.createCourse(input),
        );
        if (course) setData((d) => ({ ...d, courses: upsert(d.courses, course) }));
        return course;
      },
      async deleteCourse(id: string) {
        const ok = await run(() => api.deleteCourse(id).then(() => true));
        if (ok) setData((d) => removeCourse(d, id));
        return ok;
      },
      async saveNote(courseId: string, title: string, content: string, id?: string) {
        const material = await run(() =>
          id ? api.updateNote(id, title, content) : api.createNote(courseId, title, content),
        );
        if (material) setData((d) => ({ ...d, materials: upsert(d.materials, material) }));
        return material;
      },
      async uploadFile(courseId: string, file: File, title: string) {
        const material = await run(() => api.uploadFile(courseId, file, title));
        if (material) setData((d) => ({ ...d, materials: upsert(d.materials, material) }));
        return material;
      },
      async reprocessMaterial(id: string) {
        const material = await run(() => api.reprocessMaterial(id));
        if (material) setData((d) => ({ ...d, materials: upsert(d.materials, material) }));
        return material;
      },
      async deleteMaterial(id: string) {
        const ok = await run(() => api.deleteMaterial(id).then(() => true));
        if (ok) setData((d) => ({ ...d, materials: d.materials.filter((m) => m.id !== id) }));
        return ok;
      },
      materialDetail: (id: string) => run(() => api.material(id)),
      candidates: (id: string, topic: string) => run(() => api.candidates(id, topic)),
      async addCards(courseId: string, candidates: Candidate[]) {
        const cards = await run(() => api.addCards(courseId, candidates));
        if (cards) setData((d) => ({ ...d, cards: [...d.cards, ...cards] }));
        return cards;
      },
      async saveCard(input: CardInput, id?: string) {
        const card = await run(() => (id ? api.updateCard(id, input) : api.createCard(input)));
        if (card) setData((d) => ({ ...d, cards: upsert(d.cards, card) }));
        return card;
      },
      async verifyCard(id: string) {
        const card = await run(() => api.verifyCard(id));
        if (card) setData((d) => ({ ...d, cards: upsert(d.cards, card) }));
        return card;
      },
      async deleteCard(id: string) {
        const ok = await run(() => api.deleteCard(id).then(() => true));
        if (ok)
          setData((d) => ({
            ...d,
            cards: d.cards.filter((c) => c.id !== id),
            reviews: d.reviews.filter((r) => r.cardId !== id),
          }));
        return ok;
      },
      startStudy: (courseId: string, scope: "due" | "all" | "missed", cardIds: string[]) =>
        run(() => api.startStudy(courseId, scope, cardIds)),
      finishStudy: (id: string) => run(() => api.finishStudy(id)),
      async recordReview(cardId: string, correct: boolean, studySessionId?: string) {
        const review = await run(() => api.review(cardId, correct, studySessionId));
        if (review) setData((d) => ({ ...d, reviews: [...d.reviews, review] }));
        return review;
      },
      async submitQuiz(courseId: string, answers: QuizAnswer[]) {
        const result = await run(() => api.submitQuiz(courseId, answers));
        if (result)
          setData((d) => ({
            ...d,
            quizzes: [...d.quizzes, result.quiz],
            reviews: [...d.reviews, ...result.reviews],
          }));
        return result?.quiz;
      },
      async importData(data: unknown, source: "browser_storage" | "backup_file") {
        const response = await run(() => api.importData(data, source));
        if (response) setData(() => response.workspace);
        return response?.result;
      },
      async restore(data: unknown) {
        const response = await run(() => api.restore(data));
        if (response) setData(() => response.workspace);
        return response?.result;
      },
      async addDemo() {
        const workspace = await run(() => api.addDemo());
        if (workspace) setData(() => workspace);
        return Boolean(workspace);
      },
      async removeDemo() {
        const ok = await run(() => api.removeDemo().then(() => true));
        if (ok)
          setData((d) =>
            d.courses.filter((c) => c.demo).reduce((acc, c) => removeCourse(acc, c.id), d),
          );
        return ok;
      },
      async resetWorkspace() {
        const ok = await run(() => api.resetWorkspace().then(() => true));
        if (ok) setData(() => emptyData());
        return ok;
      },
      changePassword: (current: string, next: string) =>
        run(() => api.changePassword(current, next).then(() => true)),
      updateProfile: (profile: { displayName: string; username: string; phone: string }) =>
        run(() => api.updateProfile(profile)),
      changeEmail: (email: string, password: string) =>
        run(() => api.changeEmail(email, password).then(() => true)),
      revokeOtherSessions: () => run(() => api.revokeOtherSessions()),
      deleteAccount: async (password: string, confirmation: string) => {
        const ok = await run(() => api.deleteAccount(password, confirmation).then(() => true));
        if (ok) onSignedOut();
        return ok;
      },
    };
  }, [setData, setSaved, onSignedOut]);
}

export type Actions = ReturnType<typeof useActions>;
type Store = {
  data: LabData;
  ready: boolean;
  saved: boolean;
  user: User;
  actions: Actions;
  setUser: (user: User) => void;
  signOut: () => Promise<void>;
};

const EMPTY_USER: User = {
  email: "",
  username: null,
  displayName: "",
  phone: null,
  emailVerified: false,
  createdAt: null,
  passwordChangedAt: null,
};
const Context = createContext<Store | null>(null);

const isProcessing = (m: Material) => m.status === "pending" || m.status === "processing";

export function LabProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [problem, setProblem] = useState("");
  const [user, setUser] = useState<User | null>(null);
  const [data, setDataState] = useState<LabData>(emptyData);
  const [saved, setSaved] = useState(true);
  const generation = useRef(0);

  const setData = useCallback((update: (d: LabData) => LabData) => setDataState(update), []);
  const signedOut = useCallback(() => {
    generation.current += 1;
    setCsrfToken("");
    setUser(null);
    setDataState(emptyData());
    setStatus("signed-out");
  }, []);

  const load = useCallback(async () => {
    const current = ++generation.current;
    setStatus("loading");
    try {
      const session = await api.me();
      setCsrfToken(session.csrfToken);
      const workspace = await api.workspace();
      if (current !== generation.current) return;
      setUser(session.user);
      setDataState(workspace);
      setSaved(true);
      setStatus("ready");
    } catch (error) {
      if (current !== generation.current) return;
      if (error instanceof ApiError && error.status === 401) signedOut();
      else {
        setProblem(error instanceof Error ? error.message : "The server could not be reached.");
        setStatus("unavailable");
      }
    }
  }, [signedOut]);

  useEffect(() => {
    void load();
  }, [load]);

  const processing = data.materials.some(isProcessing);
  useEffect(() => {
    if (status !== "ready" || !processing) return;
    const timer = window.setInterval(() => {
      api
        .workspace()
        .then((workspace) => setDataState((d) => ({ ...d, materials: workspace.materials })))
        .catch(() => undefined);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [status, processing]);

  const actions = useActions(setData, setSaved, signedOut);
  const signOut = useCallback(async () => {
    try {
      await api.logout();
    } catch {
      // The session is discarded locally either way.
    }
    signedOut();
  }, [signedOut]);
  const path = useRouterState({ select: (state) => state.location.pathname });
  const isPublic = PUBLIC_PATHS.includes(path);
  const value: Store = {
    data,
    ready: status === "ready",
    saved,
    user: user ?? EMPTY_USER,
    actions,
    setUser,
    signOut,
  };

  if (!isPublic && status === "signed-out") return <AuthScreen onSignedIn={() => void load()} />;
  if (!isPublic && status === "unavailable")
    return <ServerUnavailable message={problem} onRetry={() => void load()} />;
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useLab() {
  const value = useContext(Context);
  if (!value) throw new Error("StudyLab provider is missing.");
  return value;
}
