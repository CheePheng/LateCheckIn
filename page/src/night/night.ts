import { computed, ref, shallowRef } from "vue";
import { type Desk, Recording, TITLES } from "./desk";
import { real } from "./real";
import type { Bubble, Ended, Entry, Line, Scene } from "./types";

/** One night at the desk: which situation is on, what has been written, and who is awake. */
export function useNight(scenes: Scene[]) {
  const recording = new Recording();
  let desk: Desk = recording;
  /** Counts up with every new start, so that lines of an old run can't get into a new one. */
  let run = 0;

  const scene = shallowRef(scenes[0]!);
  const status = ref<"ready" | "working" | Ended>("ready");
  const entries = ref<Entry[]>([]);
  const working = ref<string[]>([]);
  const list = ref<string[]>([]);
  const ringing = ref("");
  const farah = ref("");
  const written = ref<Bubble[]>([]);
  const asked = ref("");
  const isReal = ref(false);
  let answer = "";
  /** In one of the situations the computer dies by itself, but only once. */
  let died = false;

  const bubbles = computed<Bubble[]>(() => [
    ...scene.value.before,
    { from: "guest", text: scene.value.says, english: asked.value },
    ...written.value,
  ]);

  function choose(id: string) {
    if (status.value === "working") desk.pullThePlug();
    run++;
    scene.value = scenes.find((other) => other.id === id)!;
    status.value = "ready";
    [entries.value, working.value, list.value, written.value] = [[], [], [], []];
    ringing.value = farah.value = asked.value = answer = "";
    died = false;
  }

  function pullThePlug() {
    died = true;
    status.value = "dead";
    desk.pullThePlug();
  }

  function hear(line: Line, together: boolean) {
    if (line.begins) {
      const title = TITLES[line.begins];
      working.value = [...(together ? working.value : []), ...(title ? [title] : [])];
      if (line.begins === scene.value.dies && !died) pullThePlug();
    }
    if (line.asked) asked.value = line.asked;
    if (line.answer) answer = line.answer;
    if (!line.log) return;
    const { step, title, lines } = line.log;
    working.value = working.value.filter((other) => other !== title);
    if (line.again && entries.value.some((entry) => entry.title === title && entry.lines.join() === lines.join())) return;
    entries.value = [...entries.value, line.log];
    if (step === "send") written.value = [...written.value, { from: "desk", text: lines[0]!, english: asked.value && (farah.value || answer) }];
    if (step === "wake") ringing.value = lines[0]!;
    if (step === "list") list.value = lines;
    if (step === "farah") farah.value = lines[0]!;
  }

  async function work(task: (tell: (line: Line) => void) => Promise<Ended>) {
    const mine = ++run;
    status.value = "working";
    /** Steps that begin one right after the other are at work at the same time. */
    let together = false;
    const ended = await task((line) => {
      if (mine !== run) return;
      hear(line, together);
      together = !!line.begins;
    });
    if (mine !== run) return;
    working.value = [];
    status.value = ended;
  }

  return {
    scene, status, entries, working, list, ringing, farah, bubbles, isReal, choose,
    start() {
      choose(scene.value.id);
      desk = real.value ?? recording;
      isReal.value = desk !== recording;
      return work((tell) => desk.answer(scene.value, tell));
    },
    pullThePlug,
    goOn: () => work((tell) => desk.goOn(tell)),
    farahSays: (text: string) => work((tell) => desk.farahSays(text, tell)),
  };
}
