import { describe, expect, it } from "vitest";
import {
  demoData,
  stats,
  extractCandidates,
  importCards,
  parseBackup,
  recordReview,
  nextStudyQueue,
  quizChoices,
  answerMatches,
  removeCourse,
  emptyData,
} from "./model";

describe("StudyLab learning rules", () => {
  it("includes exactly 15 clearly labeled illustrative CMPS 512 cards", () => {
    const d = demoData();
    expect(d.courses).toHaveLength(1);
    expect(d.courses[0]?.code).toBe("CMPS 512");
    expect(d.courses[0]?.demo).toBe(true);
    expect(d.cards).toHaveLength(15);
    expect(
      d.cards.every((c) => !c.verified && c.source.startsWith("Illustrative demonstration")),
    ).toBe(true);
  });
  it("calculates initial statistics without fabricated learning activity", () => {
    expect(stats(demoData())).toEqual({
      courses: 1,
      cards: 15,
      due: 15,
      mastered: 0,
      mastery: 0,
      reviews: 0,
    });
    expect(demoData().quizzes).toHaveLength(0);
  });
  it("extracts only structured material and retains the exact original excerpt", () => {
    const text =
      "Q: What is recursion?\nA: A function calling itself.\nBinary search: Halves a sorted range.\nUnstructured prose has no generated answers.";
    const cards = extractCandidates(text, "Algorithms");
    expect(cards).toHaveLength(2);
    expect(cards[0]).toEqual({
      question: "What is recursion?",
      answer: "A function calling itself.",
      topic: "Algorithms",
      source: "Q: What is recursion?\nA: A function calling itself.",
    });
    expect(cards[1]?.source).toBe("Binary search: Halves a sorted range.");
  });
  it("imports JSON flashcards with required question and answer", () => {
    expect(
      importCards('[{"question":"Q?","answer":"A","source":"Reading"}]', "json")[0]?.answer,
    ).toBe("A");
    expect(() => importCards('[{"question":"Q?"}]', "json")).toThrow();
  });
  it("imports CSV correctly with quoted commas and multiline source text", () => {
    const cards = importCards(
      'question,answer,topic,source\n"What is sorting?","Ordering, by key",Sorting,"Line 1\nLine 2"',
      "csv",
    );
    expect(cards[0]?.answer).toBe("Ordering, by key");
    expect(cards[0]?.source).toBe("Line 1\nLine 2");
  });
  it("returns a missed card to the automatic review queue", () => {
    expect(nextStudyQueue(["a", "b"], 0, "a", false, false)).toEqual({
      queue: ["a", "b", "a"],
      index: 1,
      finished: false,
    });
  });
  it("returns a difficult card once even when recalled correctly", () => {
    expect(nextStudyQueue(["a"], 0, "a", true, true)).toEqual({
      queue: ["a", "a"],
      index: 1,
      finished: false,
    });
    expect(nextStudyQueue(["a", "a"], 1, "a", true, false, [0]).finished).toBe(true);
  });
  it("revisits an ungraded card skipped through navigation before ending", () => {
    expect(nextStudyQueue(["a", "b"], 1, "b", true, false).index).toBe(0);
  });
  it("saves review history and calculates mastery from the latest decision", () => {
    let d = recordReview(demoData(), "demo-card-1", true);
    expect(d.reviews[0]?.correct).toBe(true);
    expect(stats(d).mastered).toBe(1);
    d = recordReview(d, "demo-card-1", false);
    expect(d.reviews).toHaveLength(2);
    expect(stats(d).mastered).toBe(0);
  });
  it("restores all learning progress from a JSON backup", () => {
    const d = recordReview(demoData(), "demo-card-1", true);
    expect(parseBackup(JSON.stringify(d))).toEqual(d);
    expect(parseBackup(JSON.stringify(emptyData()))).toEqual(emptyData());
  });
  it("rejects a corrupt or orphaned backup before replacing data", () => {
    const d = demoData();
    d.cards[0] = {
      ...d.cards[0],
      id: "orphan",
      courseId: "missing",
      question: "Question",
      answer: "Answer",
      topic: "Topic",
      source: "Source",
      verified: false,
      difficulty: "Easy",
      createdAt: "",
    };
    expect(() => parseBackup(JSON.stringify(d))).toThrow("missing course");
    expect(() => parseBackup('{"version":2}')).toThrow();
  });
  it("uses only distinct same-course same-topic answers as quiz distractors", () => {
    const d = demoData();
    const card = d.cards[0];
    if (!card) throw new Error("Missing demo");
    const choices = quizChoices(card, d.cards);
    expect(choices).toContain(card.answer);
    expect(choices).toHaveLength(4);
    expect(new Set(choices).size).toBe(4);
    expect(
      choices.every((a) =>
        d.cards.some(
          (c) => c.topic === card.topic && c.courseId === card.courseId && c.answer === a,
        ),
      ),
    ).toBe(true);
  });
  it("falls back to short answer if meaningful distractors are unavailable", () => {
    const d = demoData();
    const card = d.cards[0];
    if (!card) throw new Error("Missing demo");
    expect(quizChoices(card, [card])).toEqual([]);
  });
  it("scores short answers ignoring only case, punctuation, and spacing", () => {
    expect(answerMatches("Constant time!", "constant time")).toBe(true);
    expect(answerMatches("linear time", "constant time")).toBe(false);
    expect(answerMatches("", "Answer")).toBe(false);
  });
  it("removes demonstration course data while preserving personal courses", () => {
    const d = recordReview(demoData(), "demo-card-1", false);
    d.courses.push({
      id: "personal",
      name: "Biology",
      code: "BIO 101",
      semester: "Fall",
      description: "",
      demo: false,
    });
    const next = removeCourse(d, "demo-algorithms");
    expect(next.courses.map((c) => c.id)).toEqual(["personal"]);
    expect(next.cards).toHaveLength(0);
    expect(next.reviews).toHaveLength(0);
  });
});
