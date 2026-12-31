import { expect, test } from "vitest";
import world from "../../world/homes.yaml?raw";
import cases from "../src/data/exam.json";
import scenes from "../src/data/scenes.json";
import { HOMES } from "../src/homes";
import { type Case, KINDS, MISTAKES, floors, inWords, right } from "../src/results/exam";

const exam = cases as Case[];

test("the homes on the page are the homes in the house books", () => {
  const names = [...world.matchAll(/number: \d+, listing: \d+, name: ([^,]+),/g)].map((found) => found[1]);
  expect(HOMES).toEqual(names);
});

test("every conversation of the exam has a window", () => {
  expect(new Set(exam.map((one) => one.kind)).size).toBe(floors(exam).length);
  expect(floors(exam).flatMap((floor) => floor.cases)).toHaveLength(exam.length);
  expect(Object.keys(KINDS)).toHaveLength(15);
});

test("every mistake is counted, and every one has words", () => {
  for (const who of ["desk", "plain"] as const) {
    const wrong = exam.filter((one) => !one[who].right);
    expect(wrong).toHaveLength(exam.length - right(exam, who));
    for (const one of wrong) {
      expect(one[who].wrong.length).toBeGreaterThan(0);
      expect(MISTAKES.some(({ count }) => count([one], who) > 0)).toBe(true);
      for (const line of one[who].wrong) expect(inWords(line)).toMatch(/^[A-Z].*\.$/);
    }
  }
});

test("each situation ends with an answer, and every answer of Farah's has its own ending", () => {
  for (const scene of scenes) {
    expect(scene.endings.length).toBeGreaterThan(0);
    for (const { replies } of scene.endings) expect(replies.length).toBe(scene.ended === "waits" ? 2 : 1);
    if (scene.after) expect(scenes.some((other) => other.id === scene.after)).toBe(true);
  }
});
