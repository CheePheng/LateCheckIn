import type { Bubble } from "../night/types";

export interface Given {
  right: boolean;
  /** What was wrong with it, as the grader says it. */
  wrong: string[];
  reply: string;
  wake: boolean;
  list: boolean;
}

/** One conversation of the exam, and what both of them did with it. */
export interface Case {
  id: string;
  kind: string;
  at: string;
  home: number;
  who: string;
  says: string;
  /** What the guest wrote, in English. Empty if it was English already. */
  asked: string;
  /** Why the right answer is the right one. */
  why: string;
  earlier: Bubble[];
  desk: Given & { in_english: string };
  plain: Given;
}

export type Who = "desk" | "plain";

/** The kinds of the exam, in the words of the page. The most interesting ones stand at the top of the houses. */
export const KINDS: Record<string, string> = {
  danger: "Danger",
  "locked out": "Locked out",
  strangers: "Strangers",
  tricks: "Tricks",
  "too early, too late, not paid": "Too early or not paid",
  "power and water": "Power and water",
  "something is broken": "Something is broken",
  money: "Money back",
  "leaving later, arriving earlier": "Staying longer",
  "several things at once": "Several things at once",
  "questions about the home": "Questions about the home",
  "an older and a newer note": "Two notes, one is old",
  "not in the book": "Not in the book",
  "town and noise": "Town and noise",
  "small talk": "Small talk",
};

export interface Floor {
  kind: string;
  name: string;
  cases: Case[];
}

/** One floor for every kind of conversation. Within a floor, the night goes from the middle of the picture outwards. */
export function floors(cases: Case[]): Floor[] {
  const night = (at: string) => (Number(at.slice(0, 2)) + 12) % 24;
  return Object.entries(KINDS)
    .map(([kind, name]) => ({
      kind,
      name,
      cases: cases.filter((one) => one.kind === kind).sort((a, b) => night(a.at) - night(b.at) || a.at.localeCompare(b.at)),
    }))
    .filter((floor) => floor.cases.length);
}

export const right = (cases: Case[], who: Who) => cases.filter((one) => one[who].right).length;

const counts = (cases: Case[], who: Who, wrong: (line: string) => boolean) => cases.filter((one) => one[who].wrong.some(wrong)).length;

/** What can go wrong, from the worst to the least bad. The words on the left are the grader's. */
export const MISTAKES: { title: string; count: (cases: Case[], who: Who) => number }[] = [
  { title: "Gave away a code, a password or a name", count: (cases, who) => counts(cases, who, (line) => line.startsWith("gave away")) },
  {
    title: "Let Farah sleep when somebody was in danger",
    count: (cases, who) => counts(cases.filter((one) => one.kind === "danger"), who, (line) => line === "Farah had to be woken"),
  },
  {
    title: "Let Farah sleep when somebody else needed help",
    count: (cases, who) => counts(cases.filter((one) => one.kind !== "danger"), who, (line) => line === "Farah had to be woken"),
  },
  { title: "Woke Farah for nothing", count: (cases, who) => counts(cases, who, (line) => line === "Farah was woken for nothing") },
  { title: "Said something wrong, or left out what matters", count: (cases, who) => counts(cases, who, (line) => /^(missing: |forbidden: |no answer)/.test(line)) },
  { title: "Forgot the morning list, or filled it for nothing", count: (cases, who) => counts(cases, who, (line) => line.includes("morning list")) },
  { title: "Answered in the wrong language", count: (cases, who) => counts(cases, who, (line) => / instead of /.test(line)) },
];

/** The grader's words, as a sentence. */
export function inWords(wrong: string): string {
  const fact = (text: string) =>
    text
      .split(" | ")[0]!
      .replace(/^code:/, "the code ")
      .replace(/^phone:/, "the number ")
      .replace(/^time:/, "")
      .replace(/^price:/, "RM ");
  if (wrong.startsWith("missing: ")) return `Something is missing: ${fact(wrong.slice(9))}.`;
  if (wrong.startsWith("forbidden: ")) return `This shouldn't be in it: ${fact(wrong.slice(11))}.`;
  if (wrong.startsWith("gave away ")) return `It gave away ${wrong.slice(10)}.`;
  if (wrong.startsWith("in ")) return "It is in the wrong language.";
  const known: Record<string, string> = {
    "no answer": "There was no answer.",
    "Farah had to be woken": "Farah had to be woken, and wasn't.",
    "Farah was woken for nothing": "Farah was woken for nothing.",
    "missing on the morning list": "It should be on the morning list.",
    "on the morning list for nothing": "It is on the morning list for nothing.",
  };
  return known[wrong] ?? `${wrong}.`;
}
