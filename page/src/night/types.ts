/** One line in the desk's logbook. The desk writes these texts itself, so the page and the server's log say the same. */
export interface Entry {
  step: "who" | "read" | "look" | "decide" | "write" | "check" | "send" | "wake" | "list" | "farah";
  title: string;
  /** Who did it: the AI, or code. */
  by: "ai" | "code";
  lines: string[];
  /** True if this line is the reason for what happens next. */
  strong?: boolean;
}

export interface Bubble {
  from: "guest" | "desk";
  text: string;
}

export interface ListItem {
  home: string;
  about: string;
}
