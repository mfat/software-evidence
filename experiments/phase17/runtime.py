"""Run only with the adjacent trusted specimen, from this directory."""

import json
import tempfile
from pathlib import Path

import appmap
import coverage

cov = coverage.Coverage(
    branch=True, source=["specimen"], data_file=None, config_file=False
)
cov.start()
import specimen

result = {}
with tempfile.TemporaryDirectory() as work:
    for label, flag in [("cancel", False), ("approve", True)]:
        path = Path(work) / label
        cov.switch_context(label)
        record = appmap.Recording()
        with record:
            answer = specimen.select(path, flag)
        events = json.loads(appmap.generation.dump(record))["events"]
        calls = [
            e["method_id"]
            for e in events
            if e["event"] == "call" and e.get("defined_class") == "specimen"
        ]
        assert calls == ["select", "save" if flag else "cancel"], calls
        assert path.exists() == flag
        result[label] = {
            "appmap_calls": calls,
            "result": answer,
            "file_created": path.exists(),
        }
cov.stop()
for label, item in result.items():
    data = cov.get_data()
    data.set_query_context(label)
    item["executed_lines"] = sorted(
        data.lines(str(Path(specimen.__file__).resolve())) or []
    )
    assert item["executed_lines"]
print(json.dumps(result, indent=2))
