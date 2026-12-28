"""Isolated release checks. Supply the exact policy.py in a private directory."""
from hashlib import sha256
from pathlib import Path
import runpy

POLICY_SHA256 = "927435805b6366f7770417cdb39249fd11113eda82d40e8f36a480d3d5e44ac8"
MARKER = "synthetic-response-marker-8cf123"


def credential_display(module):
    response = module["InteractionResponse"](
        module["InteractionOutcome"].ACCEPTED,
        module["ResponseType"].SECRET,
        secret=MARKER,
        message="public-control",
    )
    return response.secret == MARKER and all(
        "public-control" in text and MARKER not in text
        for text in (str(response), repr(response))
    )


def headless_secret_policy(module):
    request, response = module["InteractionRequest"], module["InteractionResponse"]
    kind, outcome = module["PromptKind"], module["InteractionOutcome"]
    secret = module["ResponseType"].SECRET

    def stored(prompt):
        return request(prompt, metadata={"stored_secret": MARKER})

    # A positive control distinguishes policy decisions from an empty fixture.
    allowed = module["decide_headless"](stored(kind.PASSWORD))
    if (allowed.outcome != outcome.ACCEPTED or allowed.response_type != secret
            or allowed.secret != MARKER or allowed.remember):
        return False
    for prompt in (kind.KEYBOARD_INTERACTIVE, kind.UNKNOWN):
        blocked = module["decide_headless"](stored(prompt))
        if blocked.outcome != outcome.UNAVAILABLE or blocked.secret is not None:
            return False
    typed = response(outcome.ACCEPTED, secret, secret=MARKER, remember=True)
    checked = module["validate_response"](request(kind.KEYBOARD_INTERACTIVE), typed)
    return (checked.outcome == outcome.ACCEPTED and checked.response_type == secret
            and checked.secret == MARKER and checked.remember is False)


def main():
    path = Path.cwd() / "policy.py"
    try:
        if path.is_symlink() or not path.is_file() or sha256(path.read_bytes()).hexdigest() != POLICY_SHA256:
            return 2
        module = runpy.run_path(str(path), run_name="_pinned_interaction_policy")
    except Exception:
        return 2
    passed = True
    for case, check in (("credential-display", credential_display),
                        ("headless-secret-policy", headless_secret_policy)):
        try:
            ok = check(module)
        except Exception:
            ok = False
        print(case, "pass" if ok else "fail")
        passed &= ok
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
