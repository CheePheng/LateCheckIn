/** One line in the desk's logbook. The desk writes these texts itself, so the page and the server's log say the same. */
export interface Entry {
  step:
    | "who" | "danger" | "translate" | "read" | "sort" | "look" | "choose" | "compare" | "decide" | "write" | "check" | "send" | "wake"
    | "list" | "farah";
  title: string;
  /** Who did it: the AI, or code. */
  by: "ai" | "code";
  lines: string[];
}

/** What the desk tells the page while it works. The real desk and the recording send the same lines. */
export interface Line {
  /** A step has begun. */
  begins?: string;
  /** A step is done, and this is what it has to say. */
  log?: Entry;
  /** Another computer has taken over, and tells what it found: this line was saved before the first one died. */
  again?: true;
  /** What the guest wrote, in English. Only if it was another language. */
  asked?: string;
  /** What the answer has to say, in English. */
  answer?: string;
}

/** How a run ends: with an answer, waiting for Farah, or because somebody pulled the plug. */
export type Ended = "done" | "waits" | "dead";

export interface Bubble {
  from: "guest" | "desk";
  text: string;
  /** The same in English, if it is written in another language. */
  english?: string;
}

/** One of the situations that visitors can start, as page/scripts/export.py writes them. */
export interface Scene {
  id: string;
  /** What stands on its button. */
  ask: string;
  /** What to look out for. */
  watch: string;
  /** The situation that comes before this one. */
  after: string;
  /** The step at which the computer dies all by itself. */
  dies: string;
  at: string;
  home: number;
  who: string;
  says: string;
  before: Bubble[];
  ended: Ended;
  play: Timed[];
  /** What Farah can answer, and what happens then. Without Farah there is one ending, and it is empty. */
  endings: { farah: string; play: Timed[]; replies: string[] }[];
}

export interface Timed extends Line {
  ms: number;
}
