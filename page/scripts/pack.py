"""Packs the night desk for the browser: Python itself, the libraries it uses and its own code, in the versions of the lock files.

    npm run pack        (in the folder page/)

First everything goes into one archive. Then trace.mjs plays all situations with it and notes which files Python really opens. Only those
go into the final one, already translated into bytecode. So the desk opens in seconds.
"""

import hashlib
import importlib.metadata
import importlib.util
import io
import json
import py_compile
import re
import shutil
import subprocess
import sys
import tomllib
import urllib.request
import zipfile
from pathlib import Path

PAGE = Path(__file__).parent.parent
ROOT, BUILD, OUT = PAGE.parent, PAGE / ".build", PAGE / "public" / "python"
PYODIDE = PAGE / "node_modules" / "pyodide"
CORE = ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"]
# Compiled packages. The first ones come with the browser's Python, the others from PyPI.
FROM_PYODIDE = ["orjson", "msgpack", "pyyaml", "zstandard", "cffi", "pycparser"]
FROM_PYPI = ["pydantic-core", "xxhash", "uuid-utils"]
# browser.py stands in for the first two. Without the other two, everybody takes httpx, which works in browsers.
LEFT_OUT = ["ormsgpack", "meteorjson", "httpx2", "httpcore2"]
# anyio reads its own source code to find out what it can load later.
READS_ITSELF = "anyio/"
OURS = ["nightdesk", "standins", "exam", "world"]
RECORDINGS = ["desk-scenes.jsonl", "desk-exam-3.jsonl", "vectors.jsonl"]


def fetch(url: str, sha256: str) -> bytes:
    """Downloads a file once, and only believes it if the lock file knows it."""
    kept = BUILD / "downloads" / url.rsplit("/", 1)[1]
    if not kept.exists():
        kept.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url) as answer:
            kept.write_bytes(answer.read())
    content = kept.read_bytes()
    if hashlib.sha256(content).hexdigest() != sha256:
        kept.unlink()
        raise SystemExit(f"{url} isn't the file that the lock file names.")
    return content


def compiled() -> dict[str, bytes]:
    """The libraries that are more than Python, built for browsers."""
    version = json.loads((PYODIDE / "package.json").read_text("utf-8"))["version"]
    packages = json.loads((PYODIDE / "pyodide-lock.json").read_text("utf-8"))["packages"]
    wheels = [
        fetch(f"https://cdn.jsdelivr.net/pyodide/v{version}/full/{packages[name]['file_name']}", packages[name]["sha256"])
        for name in FROM_PYODIDE
    ]
    locked = {package["name"]: package for package in tomllib.loads((ROOT / "uv.lock").read_text("utf-8"))["package"]}
    for name in FROM_PYPI:
        builds = [wheel for wheel in locked[name]["wheels"] if re.search(r"-(cp314|abi3)-pyemscripten_2026_0_wasm32\.whl$", wheel["url"])]
        wheels.append(fetch(builds[0]["url"], builds[0]["hash"].removeprefix("sha256:")))
    files = {}
    for wheel in wheels:
        with zipfile.ZipFile(io.BytesIO(wheel)) as archive:
            files |= {name: archive.read(name) for name in archive.namelist() if not name.endswith("/")}
    return files


def pure() -> dict[str, bytes]:
    """The other libraries, as they are installed here."""
    command = ["uv", "export", "--quiet", "--frozen", "--no-dev", "--no-emit-project", "--no-hashes", "--no-annotate", "--no-header"]
    wanted = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True).stdout
    names = [line.split("==")[0].strip() for line in wanted.splitlines() if "==" in line]
    files = {}
    for name in names:
        if name in (*FROM_PYODIDE, *FROM_PYPI, *LEFT_OUT):
            continue
        try:
            package = importlib.metadata.distribution(name)
        except importlib.metadata.PackageNotFoundError:
            continue  # only for another kind of computer
        for file in package.files or []:
            if file.suffix == ".py" or file.name in ("METADATA", "entry_points.txt"):
                files[file.as_posix()] = Path(str(file.locate())).read_bytes()
    return {name: content for name, content in files.items() if not name.startswith("..")}


def ours() -> dict[str, bytes]:
    files = [file for folder in OURS for file in sorted((ROOT / folder).rglob("*")) if file.suffix in (".py", ".yaml", ".md")]
    files += [ROOT / "recordings" / name for name in RECORDINGS if (ROOT / "recordings" / name).exists()]
    files += [PAGE / "scripts" / "browser.py"]
    return {("browser.py" if file.name == "browser.py" else file.relative_to(ROOT).as_posix()): file.read_bytes() for file in files}


def bytecode(name: str, source: bytes) -> bytes:
    """Python would translate every file before it runs it. Done here, the visitor doesn't wait for it."""
    kept = BUILD / "bytecode" / f"{hashlib.sha256(name.encode() + source).hexdigest()[:24]}.pyc"
    if not kept.exists():
        kept.parent.mkdir(parents=True, exist_ok=True)
        file = kept.with_suffix(".py")
        file.write_bytes(source)
        mode = py_compile.PycInvalidationMode.UNCHECKED_HASH
        py_compile.compile(str(file), str(kept), dfile=name, doraise=True, invalidation_mode=mode)
        file.unlink()
    return kept.read_bytes()


def write(target: Path, files: dict[str, bytes]) -> None:
    """The same files always make the same archive."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name in sorted(files):
            archive.writestr(zipfile.ZipInfo(name, (2026, 12, 11, 22, 0, 0)), files[name], zipfile.ZIP_DEFLATED, 9)
    print(f"{target.relative_to(PAGE).as_posix()}: {len(files)} files, {target.stat().st_size / 1e6:.1f} MB")


def main() -> None:
    lock = json.loads((PYODIDE / "pyodide-lock.json").read_text("utf-8"))
    if lock["info"]["python"].rsplit(".", 1)[0] != f"{sys.version_info.major}.{sys.version_info.minor}":
        raise SystemExit(f"The browser's Python is {lock['info']['python']}. Bytecode from {sys.version} won't work there.")
    everything = compiled() | pure() | ours()
    write(BUILD / "everything.zip", everything)
    command = [shutil.which("node") or "node", str(PAGE / "scripts" / "trace.mjs"), str(BUILD / "everything.zip"), str(BUILD / "used.json")]
    subprocess.run(command, cwd=PAGE, check=True)
    used = set(json.loads((BUILD / "used.json").read_text("utf-8")))
    slim = {}
    for name, content in everything.items():
        library = name.split("/")[0] not in (*OURS, "recordings", "browser.py")
        if library and name.endswith(".py") and not name.startswith(READS_ITSELF):
            if name in used:
                slim[f"{name}c"] = bytecode(name, content)
        elif name in used or name.endswith("METADATA") or not library:
            slim[name] = content
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    for name in CORE:
        shutil.copyfile(PYODIDE / name, OUT / name)
    write(OUT / "desk.zip", slim)
    print(f"Everything together: {sum(file.stat().st_size for file in OUT.iterdir()) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
