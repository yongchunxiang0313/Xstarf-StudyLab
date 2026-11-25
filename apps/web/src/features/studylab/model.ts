import { z } from "zod";
import Papa from "papaparse";

export const STORAGE_KEY = "xstarf-studylab-v1";
export const BACKUP_KEY = "xstarf-studylab-backup-v1";
export const UNREADABLE_KEY = "xstarf-studylab-v1-unreadable";
const CourseSchema = z.object({
  id: z.string(),
  name: z.string().min(1),
  code: z.string(),
  semester: z.string(),
  description: z.string(),
  demo: z.boolean(),
});
const ExtractionStatus = z.enum(["not_applicable", "pending", "processing", "succeeded", "failed"]);
const MaterialSchema = z.object({
  id: z.string(),
  courseId: z.string(),
  title: z.string(),
  content: z.string(),
  createdAt: z.string(),
  // Server edition only: uploaded documents and their extraction state.
  kind: z.enum(["note", "file"]).optional(),
  fileName: z.string().nullable().optional(),
  mediaType: z.string().nullable().optional(),
  sizeBytes: z.number().optional(),
  status: ExtractionStatus.optional(),
  statusMessage: z.string().nullable().optional(),
  extractedChars: z.number().optional(),
  pageCount: z.number().nullable().optional(),
});
const ReviewSchema = z.object({
  id: z.string(),
  cardId: z.string(),
  correct: z.boolean(),
  date: z.string(),
});
const CardSchema = z.object({
  id: z.string(),
  courseId: z.string(),
  question: z.string().min(1),
  answer: z.string().min(1),
  topic: z.string(),
  source: z.string(),
  verified: z.boolean(),
  difficulty: z.enum(["Easy", "Medium", "Hard"]),
  createdAt: z.string(),
  sourceMaterialId: z.string().nullable().optional(),
  sourceLocator: z.string().optional(),
});
const QuizSchema = z.object({
  id: z.string(),
  courseId: z.string(),
  date: z.string(),
  results: z.array(
    z.object({
      cardId: z.string(),
      question: z.string(),
      answer: z.string(),
      source: z.string(),
      response: z.string(),
      correct: z.boolean(),
    }),
  ),
});
export const DataSchema = z.object({
  version: z.literal(1),
  courses: z.array(CourseSchema),
  materials: z.array(MaterialSchema),
  cards: z.array(CardSchema),
  reviews: z.array(ReviewSchema),
  quizzes: z.array(QuizSchema),
});
export type Course = z.infer<typeof CourseSchema>;
export type Material = z.infer<typeof MaterialSchema>;
export type Flashcard = z.infer<typeof CardSchema>;
export type Review = z.infer<typeof ReviewSchema>;
export type Quiz = z.infer<typeof QuizSchema>;
export type LabData = z.infer<typeof DataSchema>;
export type Candidate = Pick<Flashcard, "question" | "answer" | "topic" | "source"> & {
  sourceMaterialId?: string | null;
  sourceChunkId?: string | null;
  sourceLocator?: string;
};
export const uid = () => crypto.randomUUID();
export const emptyData = (): LabData => ({
  version: 1,
  courses: [],
  materials: [],
  cards: [],
  reviews: [],
  quizzes: [],
});
const sample: [string, string, string][] = [
  [
    "What does Big-O notation describe?",
    "An asymptotic upper bound on how an algorithm’s time or space requirements grow with input size.",
    "Complexity",
  ],
  [
    "What is constant time complexity?",
    "O(1): the number of operations remains bounded independently of the input size.",
    "Complexity",
  ],
  [
    "What is linear time complexity?",
    "O(n): the work grows proportionally to the number of input elements.",
    "Complexity",
  ],
  [
    "What is logarithmic time complexity?",
    "O(log n): the work grows with the logarithm of input size, often by repeatedly halving the problem.",
    "Complexity",
  ],
  [
    "What does space complexity measure?",
    "The memory required by an algorithm as a function of input size.",
    "Complexity",
  ],
  [
    "What prerequisite does binary search require?",
    "The input must be sorted according to the comparison used by the search.",
    "Searching",
  ],
  [
    "What is the worst-case time complexity of binary search?",
    "O(log n), because each comparison eliminates approximately half of the remaining candidates.",
    "Searching",
  ],
  [
    "How does linear search find an element?",
    "It checks elements sequentially until a match is found or the collection is exhausted.",
    "Searching",
  ],
  [
    "What is the worst-case time complexity of merge sort?",
    "O(n log n): there are logarithmically many levels with linear work at each level.",
    "Sorting",
  ],
  [
    "How does merge sort use divide and conquer?",
    "It splits the input into halves, recursively sorts each half, then merges the sorted halves.",
    "Sorting",
  ],
  [
    "Is standard merge sort stable?",
    "Yes, when equal elements are taken from the left half first during merging, their original order is preserved.",
    "Sorting",
  ],
  [
    "What is a base case in recursion?",
    "A condition that returns a result without another recursive call and stops the recursion.",
    "Recursion",
  ],
  [
    "What is a recursive case?",
    "A step that reduces the problem and calls the same function on a smaller instance.",
    "Recursion",
  ],
  [
    "Why can recursion cause a stack overflow?",
    "Each active recursive call uses stack space; too many calls can exhaust the call stack.",
    "Recursion",
  ],
  [
    "What is a recurrence relation in algorithm analysis?",
    "An equation expressing the cost of a problem in terms of the cost of smaller subproblems.",
    "Recursion",
  ],
];
export function demoData(): LabData {
  const data = emptyData();
  data.courses = [
    {
      id: "demo-algorithms",
      code: "CMPS 512",
      name: "Design & Analysis of Algorithms",
      semester: "Demonstration",
      description:
        "Illustrative foundational algorithm concepts. Not verified university course content.",
      demo: true,
    },
  ];
  data.cards = sample.map(([question, answer, topic], index) => ({
    id: `demo-card-${index + 1}`,
    courseId: "demo-algorithms",
    question,
    answer,
    topic,
    source: `Illustrative demonstration notes — ${topic}: ${answer}`,
    verified: false,
    difficulty: "Medium",
    createdAt: "2026-01-01T00:00:00.000Z",
  }));
  return data;
}
export function parseBackup(text: string): LabData {
  const data = DataSchema.parse(JSON.parse(text));
  const courses = new Set(data.courses.map((c) => c.id));
  const cards = new Set(data.cards.map((c) => c.id));
  if (courses.size !== data.courses.length || cards.size !== data.cards.length)
    throw new Error("Backup contains duplicate identifiers.");
  if (
    data.cards.some((c) => !courses.has(c.courseId)) ||
    data.materials.some((m) => !courses.has(m.courseId)) ||
    data.quizzes.some((q) => !courses.has(q.courseId))
  )
    throw new Error("Backup refers to a missing course.");
  if (data.reviews.some((r) => !cards.has(r.cardId)))
    throw new Error("Backup refers to a missing flashcard.");
  return data;
}
export function removeCourse(data: LabData, id: string): LabData {
  const removed = new Set(data.cards.filter((c) => c.courseId === id).map((c) => c.id));
  return {
    ...data,
    courses: data.courses.filter((c) => c.id !== id),
    cards: data.cards.filter((c) => c.courseId !== id),
    materials: data.materials.filter((m) => m.courseId !== id),
    reviews: data.reviews.filter((r) => !removed.has(r.cardId)),
    quizzes: data.quizzes.filter((q) => q.courseId !== id),
  };
}
export function lastReview(data: LabData, cardId: string) {
  return data.reviews.filter((r) => r.cardId === cardId).at(-1);
}
export function isMastered(data: LabData, cardId: string) {
  return lastReview(data, cardId)?.correct === true;
}
export function isDue(data: LabData, cardId: string, now = Date.now()) {
  const last = lastReview(data, cardId);
  return !last || !last.correct || now - new Date(last.date).getTime() >= 86400000;
}
export function stats(data: LabData) {
  const mastered = data.cards.filter((c) => isMastered(data, c.id)).length;
  return {
    courses: data.courses.length,
    cards: data.cards.length,
    due: data.cards.filter((c) => isDue(data, c.id)).length,
    mastered,
    mastery: data.cards.length ? Math.round((mastered / data.cards.length) * 100) : 0,
    reviews: data.reviews.length,
  };
}
export function extractCandidates(content: string, topic: string): Candidate[] {
  const result: Candidate[] = [];
  const lines = content
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (!line) continue;
    const q = line.match(/^Q(?:uestion)?\s*:\s*(.+)/i);
    const next = lines[i + 1];
    if (q?.[1] && next) {
      const a = next.match(/^A(?:nswer)?\s*:\s*(.+)/i);
      if (a?.[1]) {
        result.push({ question: q[1], answer: a[1], topic, source: `${line}\n${next}` });
        i++;
        continue;
      }
    }
    const definition = line.match(/^(?:[-*•]\s*)?([^:]{2,100})\s*:\s*(.{5,})$/);
    if (definition?.[1] && definition[2] && !/^(question|answer|q|a)$/i.test(definition[1])) {
      const term = definition[1].trim();
      result.push({
        question: term.endsWith("?") ? term : `What is ${term}?`,
        answer: definition[2].trim(),
        topic,
        source: line,
      });
    }
  }
  return result;
}
export function importCards(text: string, format: "json" | "csv"): Candidate[] {
  let rows: unknown;
  if (format === "json") rows = JSON.parse(text);
  else {
    const parsed = Papa.parse(text, {
      header: true,
      skipEmptyLines: "greedy",
      transformHeader: (h) => h.trim().toLowerCase(),
    });
    if (parsed.errors.length) throw new Error(parsed.errors[0]?.message ?? "Invalid CSV");
    rows = parsed.data;
  }
  return z
    .array(
      z.object({
        question: z.string().trim().min(1),
        answer: z.string().trim().min(1),
        topic: z.string().default("General"),
        source: z.string().default("Imported flashcard — source not supplied"),
      }),
    )
    .min(1)
    .parse(rows);
}
export function normalizeAnswer(value: string) {
  return value
    .toLowerCase()
    .normalize("NFKC")
    .replace(/[^\p{L}\p{N}]/gu, "");
}
export function answerMatches(response: string, answer: string) {
  return (
    normalizeAnswer(response).length > 0 && normalizeAnswer(response) === normalizeAnswer(answer)
  );
}
export function shuffle<T>(values: T[]): T[] {
  const result = [...values];
  for (let i = result.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    const a = result[i];
    const b = result[j];
    if (a !== undefined && b !== undefined) {
      result[i] = b;
      result[j] = a;
    }
  }
  return result;
}
export function quizChoices(card: Flashcard, cards: Flashcard[]): string[] {
  const distractors = [
    ...new Set(
      cards
        .filter(
          (c) =>
            c.id !== card.id &&
            c.courseId === card.courseId &&
            c.topic === card.topic &&
            c.answer !== card.answer,
        )
        .map((c) => c.answer),
    ),
  ];
  return distractors.length >= 2 ? shuffle([card.answer, ...shuffle(distractors).slice(0, 3)]) : [];
}
export function recordReview(data: LabData, cardId: string, correct: boolean): LabData {
  return {
    ...data,
    reviews: [...data.reviews, { id: uid(), cardId, correct, date: new Date().toISOString() }],
  };
}
export function downloadData(data: LabData, filename = "xstarf-studylab-backup.json") {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
export function percent(correct: number, total: number) {
  return total ? Math.round((correct / total) * 100) : 0;
}
export function nextStudyQueue(
  queue: string[],
  index: number,
  cardId: string,
  correct: boolean,
  repeatHard: boolean,
  graded: number[] = [],
) {
  const next = !correct || repeatHard ? [...queue, cardId] : [...queue];
  const remaining = next.map((_, i) => i).filter((i) => i !== index && !graded.includes(i));
  const nextIndex = remaining.find((i) => i > index) ?? remaining[0];
  return { queue: next, index: nextIndex ?? index, finished: nextIndex === undefined };
}
