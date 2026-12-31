import type { Ended, Entry, Line, Scene, Timed } from "./types";

export type Tell = (line: Line) => void;

/** Somebody who can sit at the night desk: the recording, or the real desk. The page doesn't notice the difference. */
export interface Desk {
  answer(scene: Scene, tell: Tell): Promise<Ended>;
  /** Another computer goes on after this one has died. */
  goOn(tell: Tell): Promise<Ended>;
  farahSays(text: string, tell: Tell): Promise<Ended>;
  pullThePlug(): void;
}

/** What is written while a step is still at work, for everybody who watches. A step without a title stays quiet. */
export const TITLES: Record<string, string> = {
  who: "Who is writing?",
  danger: "Is anybody in danger?",
  read: "What do they want?",
  sort: "What kind of request is it?",
  "look up": "Look it up",
  choose: "Which note answers it?",
  compare: "Does the book help them?",
  calendar: "Look into the calendar",
  decide: "Decide",
  write: "Write the answer",
  check: "Check it before it goes out",
  send: "Send it",
  "pass on": "Pass it on",
};
const WRITES: Record<string, Entry["step"]> = { "look twice": "danger", "look up": "look", calendar: "look", errands: "list", "wait for Farah": "farah", "pass on": "send" };

/** Plays what the desk once did, at the speed of that night, with a moment to read each line. It needs no download, so it is there from the first second. */
export class Recording implements Desk {
  private rest: Timed[] = [];
  private ends: Ended = "done";
  private scene?: Scene;
  private stop?: () => void;

  answer(scene: Scene, tell: Tell): Promise<Ended> {
    this.scene = scene;
    this.ends = scene.ended;
    this.rest = scene.play;
    return this.play(tell);
  }

  goOn(tell: Tell): Promise<Ended> {
    return this.play(tell);
  }

  farahSays(text: string, tell: Tell): Promise<Ended> {
    this.ends = "done";
    this.rest = this.scene!.endings.find((ending) => ending.farah === text)!.play;
    return this.play(tell);
  }

  pullThePlug() {
    this.stop?.();
  }

  private play(tell: Tell): Promise<Ended> {
    const lines = this.rest;
    const began = lines[0]?.ms ?? 0;
    return new Promise((end) => {
      let timer: ReturnType<typeof setTimeout>;
      let next = 0;
      let dead = false;
      const start = performance.now();
      this.stop = () => {
        dead = true;
        clearTimeout(timer);
        this.rest = [...unfinished(lines.slice(0, next)), ...lines.slice(next)];
        end("dead");
      };
      const go = () => {
        while (!dead && next < lines.length && lines[next]!.ms - began <= performance.now() - start) tell(lines[next++]!);
        if (dead) return;
        if (next === lines.length) end(this.ends);
        else timer = setTimeout(go, lines[next]!.ms - began - (performance.now() - start));
      };
      go();
    });
  }
}

/** The steps that had begun, but hadn't said anything yet. Whoever takes over begins them again. */
export function unfinished(lines: Timed[]): Timed[] {
  const last = lines.findLastIndex((line) => line.begins);
  const first = lines.slice(0, last + 1).findLastIndex((line) => !line.begins) + 1;
  const now = lines.at(-1)?.ms ?? 0;
  return lines
    .slice(first, last + 1)
    .filter(({ begins }) => !lines.slice(last).some((line) => line.log?.step === (WRITES[begins!] ?? begins)))
    .map((line) => ({ ...line, ms: now }));
}

/** The real desk: the same Python code as on the server, in a web worker. Only the AI's answers are recorded. */
export class RealDesk implements Desk {
  private calls = 0;
  private open = new Map<number, { tell: (line: never) => void; end: (ended: never) => void; fail: (why: Error) => void }>();

  private constructor(private worker: Worker) {
    worker.onmessage = ({ data }: MessageEvent<{ call: number; line?: never; ended?: never; failed?: string }>) => {
      const call = this.open.get(data.call);
      if (!call) return;
      if (data.line) return call.tell(data.line);
      this.open.delete(data.call);
      if (data.failed) call.fail(new Error(data.failed));
      else call.end(data.ended as never);
    };
  }

  /** Loads Python and the desk. That takes some seconds, and nobody has to wait for it. */
  static async open(): Promise<RealDesk> {
    const desk = new RealDesk(new Worker(new URL("./python.ts", import.meta.url), { type: "module" }));
    await desk.ask("open", new URL("python/", document.baseURI).href);
    return desk;
  }

  answer(scene: Scene, tell: Tell): Promise<Ended> {
    return this.ask("answer", scene.id, tell);
  }

  goOn(tell: Tell): Promise<Ended> {
    return this.ask("go on", "", tell);
  }

  farahSays(text: string, tell: Tell): Promise<Ended> {
    return this.ask("farah says", text, tell);
  }

  pullThePlug() {
    void this.ask("pull the plug", "");
  }

  /** The whole exam once more, with every answer graded here. */
  sitTheExam(tell: (result: { id: string; right: boolean }) => void): Promise<number> {
    return this.ask("sit the exam", "", tell);
  }

  private ask<Said, Result>(what: string, about: string, tell: (line: Said) => void = () => {}): Promise<Result> {
    const call = ++this.calls;
    return new Promise((end, fail) => {
      this.open.set(call, { tell: tell as (line: never) => void, end: end as (ended: never) => void, fail });
      this.worker.postMessage({ call, what, about });
    });
  }
}
