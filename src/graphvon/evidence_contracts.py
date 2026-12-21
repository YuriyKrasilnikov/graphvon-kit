"""Identity and validation helpers for retained evidence reports."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .contracts import Refusal, content_digest


def root(value: Any) -> dict:
    """Validate only the envelope; independent records are checked later."""
    keys = {"version", "scope", "upstream", "change", "selections", "observations",
            "correspondence", "claim", "joint_assessment", "decision"}
    if not isinstance(value, dict) or set(value) != keys or type(value["version"]) is not int or value["version"] != 1:
        raise Refusal("Invalid report envelope.")
    if not isinstance(value["scope"], str) or not value["scope"].strip():
        raise Refusal("Invalid report scope.")
    for name in ("upstream", "change", "correspondence", "claim"):
        if not isinstance(value[name], dict):
            raise Refusal("Invalid report component.")
    for name in ("selections", "observations"):
        if not isinstance(value[name], list):
            raise Refusal("Invalid report collection.")
    return value


def fields(value: Any, required: set[str]) -> dict:
    if not isinstance(value, dict) or set(value) != required:
        raise Refusal("Invalid record fields.")
    return value


def string(value: Any, *, empty: bool = False) -> str:
    if not isinstance(value, str) or "\x00" in value or (not empty and not value.strip()):
        raise Refusal("Invalid text.")
    return value


def strings(value: Any) -> list[str]:
    if not isinstance(value, list):
        raise Refusal("Invalid text list.")
    return [string(x) for x in value]


def assessment(value: Any, subject: str | None) -> dict:
    if value is None:
        return {"status": "not_assessed", "subject": subject}
    try:
        fields(value, {"subject", "result", "provenance", "reasons", "limits"})
        if not re.fullmatch(r"[0-9a-f]{64}", string(value["subject"])):
            raise Refusal("Invalid subject.")
        if not isinstance(value["result"], str) or value["result"] not in {"supported", "discrepancy", "unknown"}:
            raise Refusal("Invalid result.")
        string(value["provenance"]); strings(value["reasons"]); strings(value["limits"])
    except Refusal:
        return {"status": "invalid", "subject": subject, "declared": value}
    status = "unavailable" if subject is None else ("applicable" if value["subject"] == subject else "stale")
    return {"status": status, "subject": subject, "declared": value}


def identity(domain: str, value: Any) -> str:
    return content_digest({"domain": domain, "value": value})


def completion_delivery(value: Any) -> dict:
    """Version 2 adds project-selected current sources to the legacy inventory.

    References are absolute local files with exact UTF-8 digests. Selection and
    ownership remain the project's responsibility; a digest is not authority.
    """
    fields(value, {"outcome", "recipient", "scope_revision", "project_root",
                   "sources", "policy", "acceptance", "residuals"})
    for key in ("outcome", "recipient", "scope_revision", "project_root"):
        string(value[key])
    if not Path(value["project_root"]).is_absolute():
        raise Refusal("Expected an absolute completion project root.")
    if not isinstance(value["sources"], dict) or not value["sources"]:
        raise Refusal("Select independent current requirement sources.")
    for key in value["sources"]:
        string(key)
    for ref in [*value["sources"].values(), value["policy"], value["acceptance"]]:
        fields(ref, {"path", "sha256"})
        if not Path(string(ref["path"])).is_absolute():
            raise Refusal("Expected an absolute completion source.")
        if not re.fullmatch(r"[0-9a-f]{64}", string(ref["sha256"])):
            raise Refusal("Expected a completion source SHA-256.")
    if not isinstance(value["residuals"], dict):
        raise Refusal("Expected the remaining whole-delivery obligations.")
    for key, basis in value["residuals"].items():
        string(key); string(basis)
    return value


def completion_policy(value: Any) -> dict:
    """A separately selected current policy, including bounded continuation."""
    fields(value, {"version", "status", "scope_revision", "coordinator", "authors", "continuation"})
    if type(value["version"]) is not int or value["version"] != 1:
        raise Refusal("Unsupported completion policy version.")
    if value["status"] not in ("active", "withdrawn"):
        raise Refusal("Invalid completion policy status.")
    string(value["scope_revision"]); string(value["coordinator"])
    authors = strings(value["authors"])
    if not authors or len(set(authors)) != len(authors):
        raise Refusal("Identify the completion authors separately.")
    continuation = fields(value["continuation"], {"status", "reason", "owner", "next", "retry"})
    if continuation["status"] not in ("authorized", "held"):
        raise Refusal("Invalid continuation disposition.")
    for item in continuation.values():
        string(item)
    return value


def completion_subject(expected: dict, observed: dict) -> str:
    """Bind coordinator acceptance to this result without a circular digest.

    The acceptance reference itself is excluded; requirements, policy, all
    criteria, actual observations, recipient and scope remain in the subject.
    """
    delivery = {key: value for key, value in expected["delivery"].items() if key != "acceptance"}
    return identity("completion_acceptance", {
        "expected": {**expected, "delivery": delivery}, "observed": observed,
    })
