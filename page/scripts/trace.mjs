// Plays every situation with a packed desk, in the same Python that visitors get, and checks that everything ends as it does on a server.
//
//   node scripts/trace.mjs public/python/desk.zip                    plays and checks
//   node scripts/trace.mjs .build/everything.zip .build/used.json    also notes which files Python has opened
import { readFileSync, writeFileSync } from "node:fs";
import { loadPyodide } from "pyodide";

const [archive, notes] = process.argv.slice(2);
const read = (name) => readFileSync(new URL(name, import.meta.url), "utf8");
const seconds = (since) => ((performance.now() - since) / 1000).toFixed(1);

const began = performance.now();
const python = await loadPyodide();
const site = python.runPython("import site; site.getsitepackages()[0]");
python.unpackArchive(new Uint8Array(readFileSync(archive)), "zip", { extractDir: site });
await python.runPythonAsync("import browser\nfrom nightdesk import show");
console.log(`The desk is open after ${seconds(began)} s.`);

const played = performance.now();
const { used, scenes } = JSON.parse(await python.runPythonAsync(read("./play.py")));
console.log(`${scenes.length} situations played in ${seconds(played)} s.`);
if (notes) writeFileSync(notes, JSON.stringify(used));
else {
  const expected = JSON.parse(read("../src/data/scenes.json"));
  const wrong = scenes.filter((scene) => {
    const { replies } = expected.find((other) => other.id === scene.id).endings.find((ending) => ending.farah === scene.farah);
    return JSON.stringify(replies) !== JSON.stringify(scene.replies);
  });
  if (wrong.length) throw new Error(`Other answers than on a server: ${wrong.map((scene) => scene.id)}`);
  console.log("Every guest gets the same answer as on a server.");
}
process.exit(0);
