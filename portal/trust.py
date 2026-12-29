"""Export an unassessed TRUST.md v0.4 declaration for a curated index or standalone source report."""
from __future__ import annotations

from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1] / "vendor" / "trust-md"
PINS = {
    "tools/validate.py": "8bc6deff6c284e4af7eac8a5529caaa2085a7c67982efebe6d5ba5615783c3af",
    "schema/v0.4/trust.schema.json": "49620eb0bb3a96c1462fcb6759ae5cb54dd6490a7db9b5cdccb6bbfe1acf83bf",
}
BANDS = [
    ("speculative", "A possibility with no confirming observation."),
    ("tentative", "One clue with major questions open."),
    ("moderate", "Evidence covers part of the described behavior."),
    ("high", "Evidence covers the stated scope with little inference."),
    ("very-high", "Direct, repeatable evidence covers the full stated scope."),
]
PROFILE_FIELDS = ("base_url", "license", "last_reviewed", "produced_by", "governance")
GOVERNANCE_FIELDS = ("source_of_truth", "no_fabricated_citations", "review_policy",
                     "correction_policy", "conflict_of_interest")
_MARKER = re.compile(
    r"(?i)(?:^replace(?:$|[ _-])|(?:^|[\W_])(?:placeholder|todo|tbd|change[-_ ]?me|"
    r"your[-_ ]?(?:name|domain|org|publisher|username|company|site|license))(?:$|[\W_])"
    r"|\breplace[-_ ](?:me|with)\b|\bexample\.(?:invalid|com|org|net)\b|\$\{|\{\{|<[^>]+>)"
)


def _fields(obj, names, context):
    if not isinstance(obj, dict) or obj.keys() != set(names):
        raise ValueError(f"{context} requires exactly {', '.join(sorted(names))}")


def _text(value, field):
    if (not isinstance(value, str) or not value.strip() or not value.isprintable()
            or _MARKER.search(value.strip())):
        raise ValueError(f"Provide a real single-line value for {field}")


def validate_profile(profile):
    _fields(profile, PROFILE_FIELDS, "Publisher profile")
    for key in ("base_url", "license", "last_reviewed"):
        _text(profile[key], key)
    base = profile["base_url"]
    if (not re.fullmatch(r"https://(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+"
                         r"[a-zA-Z]{2,63}(?:/[a-zA-Z0-9_~-][a-zA-Z0-9._~-]*)*/?", base)
            or urlsplit(base).hostname.endswith((".invalid", ".test", ".example", ".localhost"))):
        raise ValueError("base_url must be a real HTTPS site URL above the project directory")
    reviewed = profile["last_reviewed"]
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", reviewed) or date.fromisoformat(reviewed).isoformat() != reviewed:
        raise ValueError("last_reviewed requires YYYY-MM-DD")
    producers = profile["produced_by"]
    _fields(producers, ("humans", "agents"), "produced_by")
    for kind in ("humans", "agents"):
        if not isinstance(producers[kind], list) or (kind == "humans" and not producers[kind]):
            raise ValueError("List at least one human publisher and an array of agents")
        for entry in producers[kind]:
            keys = ("name", "role", "oversight") if kind == "agents" else ("name", "role")
            _fields(entry, keys, kind)
            for key in keys:
                _text(entry[key], f"{kind}.{key}")
            if kind == "agents" and entry["oversight"] not in (
                    "none", "automated", "human-in-the-loop", "human-reviewed"):
                raise ValueError("Invalid agent oversight")
    policy = profile["governance"]
    _fields(policy, GOVERNANCE_FIELDS, "governance")
    if policy["no_fabricated_citations"] is not True:
        raise ValueError("Confirm no_fabricated_citations with true")
    for key in policy:
        if key != "no_fabricated_citations":
            _text(policy[key], key)


def _yaml(value, pad=""):
    """Emit only fixed mapping keys, lists and JSON-quoted scalars. No YAML dependency."""
    if isinstance(value, dict):
        items = sorted(value.items()) if pad else value.items()
    else:
        items = ((None, x) for x in value)
    for key, child in items:
        prefix = pad + (key + ":" if key is not None else "-")
        if isinstance(child, (dict, list)) and child:
            yield prefix
            yield from _yaml(child, pad + "  ")
        else:
            yield prefix + " " + json.dumps(child, ensure_ascii=False)


def _body(profile, name, url, companion, subjects, description):
    return {
        "trust_md_version": "0.4",
        "title": f"{name} evidence",
        "description": description,
        "canonical": url + "/trust.md",
        "license": profile["license"],
        "companions": {"claim_records": companion},
        "produced_by": profile["produced_by"],
        "governance": profile["governance"],
        "epistemic_model": {
            "categories": [{"id": "behavior", "label": "Software behavior",
                            "definition": "What one version does under stated conditions."}],
            "support_bands": [{"id": key, "label": key.title(), "meaning": meaning}
                              for key, meaning in BANDS],
        },
        "subjects": subjects,
        "assessments": [],
        "last_reviewed": profile["last_reviewed"],
    }


def make_declaration(project: str, index: dict, index_hash: str, profile: dict | None = None) -> bytes:
    """Render only for an explicitly configured publisher. The caller checks record digests."""
    validate_profile(profile)
    if (not isinstance(project, str) or not re.fullmatch(r"[a-z][a-z0-9-]*", project)
            or index.get("project") != project):
        raise ValueError("Mismatched or invalid project")
    name = index.get("name")
    if not isinstance(name, str) or not name.strip() or not name.isprintable():
        raise ValueError("Missing project name")
    if not isinstance(index_hash, str) or not re.fullmatch("[0-9a-f]{64}", index_hash):
        raise ValueError("Invalid index digest")
    if not isinstance(index.get("claims"), list) or not index["claims"]:
        raise ValueError("TRUST.md needs at least one record")
    url = profile["base_url"].rstrip("/") + "/" + project
    companion = f"{urlsplit(url).path}/indexes/{index_hash}.json"
    subjects, seen = [], set()
    for claim in index["claims"]:
        digest = claim.get("digest") if isinstance(claim, dict) else None
        if (not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest)
                or digest in seen):
            raise ValueError("Invalid or duplicate subject digest")
        seen.add(digest)
        subjects.append({
            "id": "s-" + digest, "type": "claim-evidence",
            "identifier": f"{url}/claims/{digest}/",
            "snapshot": {"identifier": f"{url}/records/{digest}.json",
                         "digest": {"algorithm": "sha-256", "value": digest}},
        })
    body = _body(profile, name, url, companion, subjects,
                 "Unassessed evidence records for one software revision.")
    prose = [
        f"# Evidence for {project}", "",
        f"Open the [project index]({companion}) for this revision. Each subject points to a "
        "human-readable page and the JSON record behind it. Compare the SHA-256 of the "
        "downloaded JSON bytes with the digest in the subject.", "",
        "This declaration makes no assessments. A matching digest identifies the record. "
        "You still need to check what the evidence covers and what remains unknown.", "",
    ]
    if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._+-]*', index.get("tag", "")) and re.fullmatch(
            r"[a-zA-Z0-9_-]+/[a-zA-Z0-9._-]+", index.get("repo", "")) and re.fullmatch(
            r"[0-9a-f]{40}", index.get("commit", "")):
        prose[2:2] = [f"Source revision [{index['tag']}](https://github.com/{index['repo']}/tree/{index['commit']}).",
                      "", "See the [latest automated observations](" + profile["base_url"].rstrip("/") +
                      "/snapshot.json) for changes to the cited files and release status.", ""]
        if profile["license"] == "NOASSERTION":
            prose += ["No separate license is specified for this declaration. "
                      "Source excerpts retain their project licenses.", ""]
    return "\n".join(["---", *_yaml(body), "---", "", *prose]).encode("utf-8")


def report_declaration(project, report_bytes, profile):
    """Bind a portable scanner record to its own publisher and deployment prefix."""
    from .projects import pin
    pin(project)
    validate_profile(profile)
    key = project["id"]
    url = profile["base_url"].rstrip("/") + "/" + key
    digest = sha256(report_bytes).hexdigest()
    companion = urlsplit(url).path + "/report.json"
    subject = {
        "id": "s-" + digest, "type": "evidence-record", "identifier": url + "/index.html",
        "snapshot": {"identifier": url + "/report.json",
                     "digest": {"algorithm": "sha-256", "value": digest}},
    }
    body = _body(profile, project["name"], url, companion, [subject],
                 "Unassessed source inventory for a tagged release and a comparison commit.")
    prose = [
        f"# Source evidence for {key}", "",
        f"Open the [source report]({url}/index.html) or [download its JSON]({companion}).",
        f"The [release commit](https://github.com/{project['repo']}/tree/{project['commit']}) "
        "and the comparison commit are recorded separately in the report.", "",
        "Check the SHA-256 of the complete report.json file against the subject digest. "
        "Only the source inventory is a subject. This declaration makes no assessments. "
        "It does not cover separate behavior results or establish that the application is safe.", "",
    ]
    if profile["license"] == "NOASSERTION":
        prose += ["No separate license is specified for this declaration.", ""]
    return "\n".join(["---", *_yaml(body), "---", "", *prose]).encode("utf-8")


def check_report_declaration(raw, project, report_bytes, profile):
    """Compare both machine and prose fields with the trusted inputs, without following URLs."""
    from .core import decode, encode
    from .projects import validate
    validate_profile(profile)
    record = validate(decode(report_bytes))
    if encode(record) != report_bytes or record["project"] != project:
        raise ValueError("Declaration targets another release")
    check_declaration(raw)
    import yaml
    doc = yaml.safe_load(raw.split(b"\n---\n", 1)[0])
    url = profile["base_url"].rstrip("/") + "/" + project["id"]
    digest = sha256(report_bytes).hexdigest()
    subject = {"id": "s-" + digest, "type": "evidence-record", "identifier": url + "/index.html",
               "snapshot": {"identifier": url + "/report.json",
                            "digest": {"algorithm": "sha-256", "value": digest}}}
    if (any(doc.get(k) != v for k, v in profile.items() if k != "base_url")
            or doc.get("canonical") != url + "/trust.md"
            or doc.get("companions") != {"claim_records": urlsplit(url).path + "/report.json"}
            or doc.get("subjects") != [subject]
            or raw != report_declaration(project, report_bytes, profile)):
        raise ValueError("Declaration differs from the trusted publisher, URLs or report digest")


def _preflight(raw):
    """Reject ambiguous mappings and limit YAML complexity before invoking the CLI."""
    try:
        import yaml
    except ImportError as exc:
        raise ValueError("Install PyYAML and jsonschema as described in TRUST-SUPPORT.md") from exc
    text = raw.decode("utf-8")
    if not text.startswith("---\n") or "\r" in text:
        raise ValueError("Expected a generated TRUST.md with LF line endings")
    front, marker, _ = text[4:].partition("\n---\n")
    if not marker:
        raise ValueError("Missing closing TRUST.md delimiter")
    try:
        depth = 0
        for event in yaml.parse(front, Loader=yaml.SafeLoader):
            if getattr(event, "anchor", None) or getattr(event, "tag", None):
                raise ValueError("TRUST.md anchors, aliases and custom tags are unsupported")
            if isinstance(event, yaml.events.CollectionStartEvent):
                depth += 1
                if depth > 20:
                    raise ValueError("TRUST.md exceeds allowed nesting")
            if isinstance(event, yaml.events.CollectionEndEvent):
                depth -= 1
        node = yaml.compose(front, Loader=yaml.SafeLoader)
    except yaml.YAMLError as exc:
        raise ValueError("Malformed TRUST.md front matter") from exc
    if not isinstance(node, yaml.MappingNode):
        raise ValueError("Expected a TRUST.md mapping")
    stack = [node]
    while stack:
        item = stack.pop()
        if isinstance(item, yaml.MappingNode):
            keys = set()
            for key, value in item.value:
                if key.tag != "tag:yaml.org,2002:str" or key.value in keys:
                    raise ValueError("TRUST.md keys must be unique strings")
                keys.add(key.value)
                stack.append(value)
        elif isinstance(item, yaml.SequenceNode):
            stack.extend(item.value)
    fields = {k.value: v for k, v in node.value}
    assessments = fields.get("assessments")
    if not isinstance(assessments, yaml.SequenceNode) or assessments.value:
        raise ValueError("Only unassessed declarations are supported")
    version = fields.get("trust_md_version")
    if (not isinstance(version, yaml.ScalarNode) or version.value != "0.4"
            or version.style not in ('"', "'")):
        raise ValueError('Expected trust_md_version "0.4"')


def check_declaration(raw: bytes) -> None:
    """Require a clean run from the bundled reference implementation, including notices."""
    if not isinstance(raw, bytes) or not 0 < len(raw) <= 1_048_576:
        raise ValueError("Expected 1 byte to 1 MiB of TRUST.md data")
    try:
        for filename, expected in PINS.items():
            if sha256((ROOT / filename).read_bytes()).hexdigest() != expected:
                raise ValueError(f"TRUST.md dependency does not match pin: {filename}")
        _preflight(raw)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "TRUST.md"
            path.write_bytes(raw)
            result = subprocess.run(
                [sys.executable, "-I", str(ROOT / "tools/validate.py"), str(path)],
                cwd=tmp, timeout=15, capture_output=True, check=False,
            )
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError("Could not run the bundled TRUST.md validator") from None
    if result.returncode or result.stdout.strip() != b"PASS: 0 warning(s), 0 notice(s)" or result.stderr:
        raise ValueError("TRUST.md reference validation failed or produced a warning or notice")
