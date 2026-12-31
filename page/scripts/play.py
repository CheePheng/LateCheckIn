import json
import site
import sys

from exam import run
from nightdesk import model, show, vectors

_answers = model.load(show.RECORDINGS / "desk-scenes.jsonl")
_scenes = await show.play_all(model.Recorded(_answers), vectors.Recorded(show.RECORDINGS / "vectors.jsonl"))  # noqa: F704
_here = site.getsitepackages()[0] + "/"
_files = {file for module in [*sys.modules.values()] if (file := getattr(module, "__file__", None)) and file.startswith(_here)}
json.dumps({"used": sorted(file.removeprefix(_here) for file in _files), "scenes": _scenes, "grader": run.__name__})
