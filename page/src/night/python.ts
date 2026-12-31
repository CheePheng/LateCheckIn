/// <reference lib="webworker" />
/** The real desk runs in here. Python for browsers is WebAssembly, and the desk's code is the same as on the server. */

const START = `
import browser
import json
from exam import run
from nightdesk import model, show, vectors

_small = vectors.Recorded(show.RECORDINGS / "vectors.jsonl")
the_show = show.Show(model.Recorded(model.load(show.RECORDINGS / "desk-scenes.jsonl"), pace=1), _small, show.TIME_TO_READ)

async def begin(scene):
    await the_show.begin(show.SCENES[scene])

async def sit_the_exam(tell):
    return await browser.sit_the_exam(run, model, _small, tell)
`;

interface Python {
  runPython(code: string): string;
  runPythonAsync(code: string): Promise<unknown>;
  unpackArchive(archive: ArrayBuffer, kind: string, options: { extractDir: string }): void;
  globals: { get(name: string): never };
}
interface Show {
  answer(tell: (line: string) => void): Promise<string>;
  go_on(tell: (line: string) => void): Promise<string>;
  farah_says(text: string, tell: (line: string) => void): Promise<string>;
  pull_the_plug(): void;
}

let python: Python;

async function open(folder: string) {
  const { loadPyodide } = (await import(/* @vite-ignore */ `${folder}pyodide.mjs`)) as { loadPyodide(options: object): Promise<Python> };
  const [started, archive] = await Promise.all([loadPyodide({ indexURL: folder }), fetch(`${folder}desk.zip`).then((answer) => answer.arrayBuffer())]);
  python = started;
  const site = python.runPython("import site; site.getsitepackages()[0]");
  python.unpackArchive(archive, "zip", { extractDir: site });
  await python.runPythonAsync(START);
}

const show = () => python.globals.get("the_show") as Show;

self.onmessage = async ({ data }: MessageEvent<{ call: number; what: string; about: string }>) => {
  const { call, what, about } = data;
  const tell = (line: string) => self.postMessage({ call, line: JSON.parse(line) });
  const doing: Record<string, () => unknown> = {
    open: () => open(about),
    answer: async () => {
      await (python.globals.get("begin") as (scene: string) => Promise<void>)(about);
      return show().answer(tell);
    },
    "go on": () => show().go_on(tell),
    "farah says": () => show().farah_says(about, tell),
    "pull the plug": () => show().pull_the_plug(),
    "sit the exam": () => (python.globals.get("sit_the_exam") as (tell: (line: string) => void) => Promise<number>)(tell),
  };
  try {
    self.postMessage({ call, ended: (await doing[what]!()) ?? "done" });
  } catch (error) {
    self.postMessage({ call, failed: String(error) });
  }
};
