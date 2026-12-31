import { expect, test, vi } from "vitest";
import scenes from "../src/data/scenes.json";
import { Recording, unfinished } from "../src/night/desk";
import type { Line, Scene } from "../src/night/types";

const all = scenes as Scene[];
const titles = (lines: Line[]) => lines.flatMap((line) => (line.log ? [line.log.title] : []));

test.each(all.map((scene) => [scene.id, scene] as const))("%s: a dead computer loses no line, and none comes twice", async (_, scene) => {
  vi.useFakeTimers();
  for (let cut = 0; cut <= scene.play.at(-1)!.ms; cut += 400) {
    const desk = new Recording();
    const heard: Line[] = [];
    const first = desk.answer(scene, (line) => heard.push(line));
    await vi.advanceTimersByTimeAsync(cut);
    desk.pullThePlug();
    if ((await first) === "dead") {
      const second = desk.goOn((line) => heard.push(line));
      await vi.runAllTimersAsync();
      expect(await second).toBe(scene.ended);
    }
    expect(titles(heard)).toEqual(titles(scene.play));
  }
  vi.useRealTimers();
});

test("the computer can die in the very moment in which a step begins", async () => {
  vi.useFakeTimers();
  const scene = all.find((one) => one.dies)!;
  const desk = new Recording();
  const heard: Line[] = [];
  const first = desk.answer(scene, (line) => {
    heard.push(line);
    if (line.begins === scene.dies) desk.pullThePlug();
  });
  await vi.runAllTimersAsync();
  expect(await first).toBe("dead");
  expect(heard.at(-1)!.begins).toBe(scene.dies);
  const second = desk.goOn((line) => heard.push(line));
  await vi.runAllTimersAsync();
  expect(await second).toBe("done");
  expect(titles(heard)).toEqual(titles(scene.play));
  vi.useRealTimers();
});

test("whoever takes over begins the interrupted steps again, and only those", () => {
  const lines = [
    { ms: 0, begins: "who" },
    { ms: 5, log: { step: "who" as const, title: "Who is writing?", by: "code" as const, lines: [] } },
    { ms: 6, begins: "danger" },
    { ms: 6, begins: "read" },
    { ms: 900, log: { step: "danger" as const, title: "Is anybody in danger?", by: "ai" as const, lines: [] } },
  ];
  expect(unfinished(lines).map((line) => line.begins)).toEqual(["read"]);
});
