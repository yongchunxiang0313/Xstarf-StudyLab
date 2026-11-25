"""Illustrative demonstration course, identical to the browser edition's ``demoData()``."""

DEMO_COURSE_LEGACY_ID = "demo-algorithms"
DEMO_COURSE = {
    "code": "CMPS 512",
    "name": "Design & Analysis of Algorithms",
    "semester": "Demonstration",
    "description": (
        "Illustrative foundational algorithm concepts. Not verified university course content."
    ),
}

DEMO_CARDS: list[tuple[str, str, str]] = [
    (
        "What does Big-O notation describe?",
        "An asymptotic upper bound on how an algorithm’s time or space requirements grow with input size.",
        "Complexity",
    ),
    (
        "What is constant time complexity?",
        "O(1): the number of operations remains bounded independently of the input size.",
        "Complexity",
    ),
    (
        "What is linear time complexity?",
        "O(n): the work grows proportionally to the number of input elements.",
        "Complexity",
    ),
    (
        "What is logarithmic time complexity?",
        "O(log n): the work grows with the logarithm of input size, often by repeatedly halving the problem.",
        "Complexity",
    ),
    (
        "What does space complexity measure?",
        "The memory required by an algorithm as a function of input size.",
        "Complexity",
    ),
    (
        "What prerequisite does binary search require?",
        "The input must be sorted according to the comparison used by the search.",
        "Searching",
    ),
    (
        "What is the worst-case time complexity of binary search?",
        "O(log n), because each comparison eliminates approximately half of the remaining candidates.",
        "Searching",
    ),
    (
        "How does linear search find an element?",
        "It checks elements sequentially until a match is found or the collection is exhausted.",
        "Searching",
    ),
    (
        "What is the worst-case time complexity of merge sort?",
        "O(n log n): there are logarithmically many levels with linear work at each level.",
        "Sorting",
    ),
    (
        "How does merge sort use divide and conquer?",
        "It splits the input into halves, recursively sorts each half, then merges the sorted halves.",
        "Sorting",
    ),
    (
        "Is standard merge sort stable?",
        "Yes, when equal elements are taken from the left half first during merging, their original order is preserved.",
        "Sorting",
    ),
    (
        "What is a base case in recursion?",
        "A condition that returns a result without another recursive call and stops the recursion.",
        "Recursion",
    ),
    (
        "What is a recursive case?",
        "A step that reduces the problem and calls the same function on a smaller instance.",
        "Recursion",
    ),
    (
        "Why can recursion cause a stack overflow?",
        "Each active recursive call uses stack space; too many calls can exhaust the call stack.",
        "Recursion",
    ),
    (
        "What is a recurrence relation in algorithm analysis?",
        "An equation expressing the cost of a problem in terms of the cost of smaller subproblems.",
        "Recursion",
    ),
]


def demo_card_source(topic: str, answer: str) -> str:
    return f"Illustrative demonstration notes — {topic}: {answer}"
