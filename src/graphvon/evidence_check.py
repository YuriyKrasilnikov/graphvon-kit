"""Check supplied evidence and manage explicit local reservations without deciding acceptance."""

from __future__ import annotations

import argparse
from collections.abc import Iterator
from contextlib import contextmanager
import json
import os
from os import environ
from pathlib import Path
import sys
import unicodedata

from .contracts import Refusal, parse_json
from .evidence_contracts import (assessment, completion_delivery, completion_subject, fields,
                                 identity, root, string, strings)
from .evidence_sources import (_file_version, completion_sources, current, git_change, historical, receipt,
                               reconciliation_inputs, select)


_INVENTORY = "GRAPHVON_COMPLETION_INVENTORY"
_INVENTORY_SHA256 = "GRAPHVON_COMPLETION_INVENTORY_SHA256"
_INPUT = "GRAPHVON_COMPLETION_INPUT"
_TARGET = "GRAPHVON_COMPLETION_TARGET"


def _selection(row, reader):
    fields(row, {"id", "original", "retained_text", "current", "continuity"})
    sid = string(row["id"]); retained = string(row["retained_text"], empty=True)
    for name in ("original", "current"):
        ref = fields(row[name], {"locator", "selector", "provenance"})
        string(ref["locator"]); string(ref["provenance"])
        if not Path(ref["locator"]).is_absolute() or not isinstance(ref["selector"], dict):
            raise Refusal("Invalid selection reference.")
        # Validate the original selector even when its historical file is absent.
        if ref["selector"].get("kind") == "whole":
            fields(ref["selector"], {"kind"})
        elif ref["selector"].get("kind") == "exact":
            fields(ref["selector"], {"kind", "start", "end"})
            a, b = ref["selector"]["start"], ref["selector"]["end"]
            if type(a) is not int or type(b) is not int or not 0 <= a <= b:
                raise Refusal("Invalid range.")
        elif ref["selector"].get("kind") == "markdown_section":
            fields(ref["selector"], {"kind", "heading"}); string(ref["selector"]["heading"])
        else:
            raise Refusal("Invalid selector.")
    original = identity("original_selection", {"id": sid, "reference": row["original"], "text": retained})
    declared = {"original": row["original"], "current": row["current"], "retained_text": retained}
    target_id = identity("current_selection", {"reference": row["current"], "text": retained})
    continuity_subject = identity("continuity", {"original": original, "current": target_id})
    same_reference = row["original"] == row["current"]
    try:
        text = reader(row["current"]["locator"])
    except (Refusal, OSError, ValueError, UnicodeError):
        return {"id": sid, "status": "unavailable", "original_identity": original, "current_identity": None,
                "target_identity": target_id, "reference_changed": not same_reference,
                "declared": declared, "continuity": assessment(row["continuity"], continuity_subject), "usable": False}
    try:
        selected = select(text, row["current"]["selector"])
    except (Refusal, ValueError, TypeError):
        return {"id": sid, "status": "selection_invalid", "original_identity": original, "current_identity": None,
                "target_identity": target_id, "reference_changed": not same_reference,
                "declared": declared, "continuity": assessment(row["continuity"], continuity_subject), "usable": False}
    current_id = identity("current_selection", {"reference": row["current"], "text": selected})
    continuity = assessment(row["continuity"], continuity_subject)
    status = "changed" if selected != retained else "matches"
    usable = status == "matches" and (same_reference or (continuity["status"] == "applicable" and row["continuity"]["result"] == "supported"))
    return {"id": sid, "status": status, "original_identity": original, "current_identity": current_id, "target_identity": target_id,
            "declared": declared, "current_text": selected,
            "reference_changed": not same_reference, "continuity": continuity, "usable": usable}


def check(value, current_reader=current, receipt_reader=receipt, git_reader=git_change):
    root(value)
    result = {"supplied": {"status": "unvalidated", "upstream": value["upstream"], "change": value["change"],
                           "selections": value["selections"], "observations": value["observations"],
                           "correspondence": value["correspondence"], "claim": value["claim"],
                           "joint_assessment": value["joint_assessment"], "decision": value["decision"]},
              "historical_upstream": {"status": "unavailable"},
              "current_applicability": {"status": "unavailable", "assessment": assessment(value["upstream"].get("applicability"), None)},
              "selections": [], "git_changes": {"status": "unavailable"}, "evidence": [],
              "correspondence": {"status": "unavailable", "declared": value["correspondence"]},
              "claim": {"status": "unavailable", "current_usability": "unavailable", "declared": value["claim"],
                        "joint_assessment": {"status": "unavailable", "declared": value["joint_assessment"]}},
              "decision": ({"status": "not_assessed"} if value["decision"] is None else
                           {"status": "unavailable", "current_usability": "unavailable", "declared": value["decision"]}),
              "findings": [],
              "graph_edges": [],
              "limits": ["Supplied assessments are not performed by this checker.",
                         "Declared provenance is not authenticated; concealed authority changes may be undetectable.",
                         "A report or exit status does not grant acceptance or permission."]}
    hist = None; change = None
    try:
        hist = historical(value["upstream"], receipt_reader)
        result["historical_upstream"] = {"status": "available", "subjects": hist["subjects"],
                                         "bindings": hist["bindings"], "identity": hist["identity"],
                                         "binding_details": hist.get("binding_details", {}),
                                         "assessments": [record["assessment"] for record in hist["records"]],
                                         "declarations": {"obligations": hist["records"][1]["obligations"],
                                                          "constraints": hist["records"][1]["shared_constraints"],
                                                          "conditions": hist["records"][1]["conditions"],
                                                          "effects": hist["records"][2]["trace"]["effects"]}}
    except (Refusal, OSError, ValueError, TypeError, KeyError):
        result["findings"].append({"code": "historical_unavailable"})
    if hist is not None:
        try:
            observed = current_reader(hist, value["upstream"]["current_source_mode"])
            current_id = identity("current_sources", observed)
            complete = observed.get("native") is not None and all(
                entry.get("status") != "unavailable" for entry in observed.get("sources", {}).values())
            subject = identity("upstream_applicability", {"historical": hist["identity"], "current": current_id, "scope": value["scope"]}) if complete else None
            result["current_applicability"] = {"status": "available" if complete else "partial", "identity": current_id,
                                                "sources": observed.get("sources", {}),
                                                "native": "available" if observed.get("native") is not None else "unavailable",
                                                "assessment": assessment(value["upstream"]["applicability"], subject)}
        except (Refusal, OSError, ValueError, TypeError, KeyError):
            result["findings"].append({"code": "current_sources_unavailable"})
    try:
        change = git_reader(value["change"])
        result["git_changes"] = {"status": "available", **change}
    except (Refusal, OSError, ValueError, TypeError, KeyError):
        result["findings"].append({"code": "git_unavailable"})
    selections = {}; selection_records = {}; cache = {}
    def once(path):
        if path not in cache:
            try: cache[path] = (True, receipt_reader(path))
            except (Refusal, OSError, ValueError, UnicodeError): cache[path] = (False, None)
        if not cache[path][0]: raise Refusal("Receipt unavailable.")
        return cache[path][1]
    for row in value["selections"]:
        try:
            item = _selection(row, once); sid = item["id"]
            if sid in selections: raise Refusal("Duplicate selection.")
            selections[sid] = item; selection_records[sid] = row; result["selections"].append(item)
        except (Refusal, TypeError, KeyError, ValueError):
            result["findings"].append({"code": "invalid_selection"})
    observations = {}; observation_records = {}
    for row in value["observations"]:
        try:
            base_keys = {"id", "selection_id", "kind", "original_subject", "result", "conditions", "limits"}
            if not isinstance(row, dict) or base_keys - row.keys() or row.keys() - base_keys - {"applications"}:
                raise Refusal("Invalid observation fields.")
            oid = string(row["id"]); sid = string(row["selection_id"])
            if oid in observations or sid not in selections or row["kind"] not in {"planned", "reported_execution", "native_observation", "assessment"}:
                raise Refusal("Invalid observation.")
            subj = row["original_subject"]
            if not isinstance(subj, dict) or subj.get("kind") not in {"commit", "retained"}:
                raise Refusal("Invalid original subject.")
            if subj["kind"] == "commit":
                import re
                fields(subj, {"kind", "commit"})
                if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", string(subj["commit"])): raise Refusal("Invalid commit.")
            else: fields(subj, {"kind", "description"}); string(subj["description"])
            string(row["result"]); strings(row["conditions"]); strings(row["limits"])
            selected = selections[sid]
            original = identity("observation", {"selection": selected["original_identity"], **{k: row[k] for k in ("kind", "original_subject", "result", "conditions", "limits")}})
            selection_record = selection_records[sid]
            use = identity("current_use", {"observation": original, "current": selected["target_identity"], "continuity": selection_record["continuity"] if selected.get("reference_changed") else None})
            apps = []
            container_valid = isinstance(row.get("applications"), list)
            if not container_valid:
                result["findings"].append({"code": "invalid_applications", "id": oid})
            for index, app in enumerate(row["applications"] if container_valid else []):
                try:
                    fields(app, {"scope", "current_conditions", "assessment"}); scope = fields(app["scope"], {"obligation_ids", "constraint_ids", "property"})
                    strings(scope["obligation_ids"]); strings(scope["constraint_ids"]); string(scope["property"]); strings(app["current_conditions"])
                    target = None if change is None else identity("application", {"current_use": use, "change": change["identity"], "scope": scope, "conditions": app["current_conditions"]})
                    apps.append({"status": "valid", "scope": scope, "current_conditions": app["current_conditions"],
                                 "assessment": assessment(app["assessment"], target), "usable": selected["usable"]})
                except (Refusal, TypeError, KeyError, ValueError):
                    apps.append({"status": "invalid", "declared": app})
                    result["findings"].append({"code": "invalid_application", "id": oid, "index": index})
            item = {"id": oid, "kind": row["kind"], "original_identity": original, "current_use": use, "applications": apps,
                    "selection_status": selected["status"], "selection_usable": selected["usable"], "applications_valid": container_valid,
                    "declared": {key: row[key] for key in ("selection_id", "original_subject", "result", "conditions", "limits")}}
            observations[oid] = item; observation_records[oid] = row; result["evidence"].append(item)
            result["graph_edges"].append({"type": "observation_selection", "from": {"kind": "observation", "id": oid}, "to": {"kind": "selection", "id": sid}})
            for index, app in enumerate(apps):
                if app["status"] == "valid":
                    result["graph_edges"].append({"type": "application_observation", "from": {"kind": "application", "id": oid, "index": index}, "to": {"kind": "observation", "id": oid}})
        except (Refusal, TypeError, KeyError, ValueError, StopIteration):
            result["findings"].append({"code": "invalid_observation"})
    _relations(value, hist, change, observations, observation_records, result)
    return result


def _support_state(report):
    """Reduce supplied assessment applicability without making a judgment."""
    state = report["status"]
    if state == "applicable":
        return {"supported": "usable", "discrepancy": "discrepancy", "unknown": "unknown"}[report["declared"]["result"]]
    return state


def _summary(causes):
    if not causes:
        return "usable"
    # Keep all causes in the report; the scalar is only a convenience.
    priority = ("invalid", "inconsistent", "historical_unbound", "discrepancy",
                "unavailable", "stale", "unknown", "not_assessed")
    return next((state for state in priority if any(x["state"] == state for x in causes)), "unknown")


def _relations(value, hist, change, observations, observation_records, result):
    findings = result["findings"]
    if hist is None or change is None:
        return
    _, issue, draft = hist["records"]
    known = {"obligations": {x["id"] for x in issue["obligations"]},
             "constraints": {x["id"] for x in issue["shared_constraints"]},
             "conditions": {x["id"] for x in issue["conditions"]},
             "effects": {x["id"] for x in draft["trace"]["effects"]},
             "changes": {x["id"] for x in change["entries"]}}
    for effect in draft["trace"]["effects"]:
        for obligation in effect.get("issue_obligations", []):
            if obligation in known["obligations"]:
                result["graph_edges"].append({"type": "effect_obligation", "from": {"kind": "effect", "id": effect["id"]}, "to": {"kind": "obligations", "id": obligation}})
    for oid, obs in observations.items():
        for index, app in enumerate(obs["applications"]):
            if app["status"] == "valid" and (set(app["scope"]["obligation_ids"]) - known["obligations"] or set(app["scope"]["constraint_ids"]) - known["constraints"]):
                findings.append({"code": "unknown_application_scope", "id": oid, "index": index})

    def selection_causes(oid):
        obs = observations[oid]
        causes = []
        if obs["selection_status"] == "unavailable":
            causes.append(("selection", "unavailable"))
        elif obs["selection_status"] == "selection_invalid":
            causes.append(("selection", "invalid"))
        elif obs["selection_status"] == "changed":
            causes.append(("selection", "stale"))
        selected = next(x for x in result["selections"] if x["id"] == obs["declared"]["selection_id"])
        if selected["reference_changed"]:
            state = _support_state(selected["continuity"])
            if state != "usable":
                causes.append(("continuity", state))
        return causes

    corr = value["correspondence"]
    corr_causes = []
    corr_subject = None
    corr_ids = set()
    corr_valid = False
    try:
        fields(corr, {"effects", "changes", "assessment"})
        if not isinstance(corr["effects"], list) or not isinstance(corr["changes"], list):
            raise Refusal("Invalid mappings.")
        seen_effects = set(); seen_changes = set()
        for row in corr["effects"]:
            fields(row, {"effect_id", "disposition", "change_ids", "observation_ids", "reason"})
            eid = string(row["effect_id"]); string(row["reason"])
            changes = strings(row["change_ids"]); obs = strings(row["observation_ids"])
            if eid in seen_effects or eid not in known["effects"] or set(changes) - known["changes"] or set(obs) - observations.keys() or row["disposition"] not in {"realized", "partial", "not_realized", "not_applicable", "unknown"}:
                raise Refusal("Invalid effect mapping.")
            seen_effects.add(eid); corr_ids.update(obs)
        for row in corr["changes"]:
            fields(row, {"change_id", "effect_ids", "justification"})
            cid = string(row["change_id"]); string(row["justification"]); effects = strings(row["effect_ids"])
            if cid in seen_changes or cid not in known["changes"] or set(effects) - known["effects"]:
                raise Refusal("Invalid change mapping.")
            seen_changes.add(cid)
        missing_effects = sorted(known["effects"] - seen_effects)
        missing_changes = sorted(known["changes"] - seen_changes)
        projection = {oid: {"original": observations[oid]["original_identity"], "target_current_use": observations[oid]["current_use"]} for oid in sorted(corr_ids)}
        corr_subject = identity("correspondence", {"historical": hist["identity"], "change": change["identity"],
                                                    "effects": corr["effects"], "changes": corr["changes"], "observations": projection})
        corr_assessment = assessment(corr["assessment"], corr_subject)
        if missing_effects or missing_changes:
            corr_causes.append({"component": "mappings", "state": "inconsistent"})
        for oid in sorted(corr_ids):
            for component, state in selection_causes(oid):
                corr_causes.append({"component": component, "id": oid, "state": state})
        state = _support_state(corr_assessment)
        if state != "usable":
            corr_causes.append({"component": "correspondence_assessment", "state": state})
        result["correspondence"] = {"status": "incomplete" if missing_effects or missing_changes else "complete",
                                    "missing_effects": missing_effects, "missing_changes": missing_changes,
                                    "assessment": corr_assessment, "declared": {"effects": corr["effects"], "changes": corr["changes"]},
                                    "current_usability": _summary(corr_causes), "causes": corr_causes}
        corr_valid = True
        for row in corr["effects"]:
            for cid in row["change_ids"]:
                result["graph_edges"].append({"type": "effect_change", "from": {"kind": "effect", "id": row["effect_id"]}, "to": {"kind": "change", "id": cid}})
            for oid in row["observation_ids"]:
                result["graph_edges"].append({"type": "effect_observation", "from": {"kind": "effect", "id": row["effect_id"]}, "to": {"kind": "observation", "id": oid}})
        for row in corr["changes"]:
            for eid in row["effect_ids"]:
                result["graph_edges"].append({"type": "change_effect", "from": {"kind": "change", "id": row["change_id"]}, "to": {"kind": "effect", "id": eid}})
    except (Refusal, TypeError, KeyError, ValueError):
        corr_causes.append({"component": "correspondence", "state": "invalid"})
        result["correspondence"] = {"status": "invalid", "declared": corr, "current_usability": "invalid", "causes": corr_causes}
        findings.append({"code": "invalid_correspondence"})

    try:
        claim = fields(value["claim"], {"conclusion", "obligations", "constraints", "conditions", "remainder", "limits"})
        if claim["conclusion"] not in {"complete", "partial", "unresolved"}: raise Refusal("Invalid claim.")
        strings(claim["remainder"]); strings(claim["limits"])
        inconsistent = bool(claim["remainder"]); missing = {}; direct = set(); application_causes = []
        claim_edges = []
        for name in ("obligations", "constraints", "conditions"):
            if not isinstance(claim[name], list): raise Refusal("Invalid dispositions.")
            seen = set()
            for row in claim[name]:
                required = {"id", "disposition", "observation_ids", "reason"} | (set() if name == "conditions" else {"remainder"})
                fields(row, required); rid = string(row["id"]); string(row["reason"])
                if name != "conditions": string(row["remainder"], empty=True)
                allowed = {"satisfied", "not_applicable", "unsatisfied", "unknown"} if name == "conditions" else {"supported", "partial", "discrepancy", "unknown", "outside"}
                if rid in seen or rid not in known[name] or row["disposition"] not in allowed or not isinstance(row["observation_ids"], list):
                    raise Refusal("Invalid disposition.")
                seen.add(rid)
                if row["disposition"] not in ({"satisfied", "not_applicable"} if name == "conditions" else {"supported", "outside"}) or row.get("remainder"):
                    inconsistent = True
                for ref in row["observation_ids"]:
                    fields(ref, {"id", "application"}); oid = string(ref["id"]); index = ref["application"]
                    if oid not in observations or type(index) is not int or not 0 <= index < len(observations[oid]["applications"]):
                        raise Refusal("Invalid observation reference.")
                    app = observations[oid]["applications"][index]
                    if app["status"] != "valid":
                        raise Refusal("Invalid application reference.")
                    direct.add((oid, index))
                    scope = app["scope"]
                    scope_valid = not (set(scope["obligation_ids"]) - known["obligations"] or set(scope["constraint_ids"]) - known["constraints"] or (name == "obligations" and rid not in scope["obligation_ids"]) or (name == "constraints" and rid not in scope["constraint_ids"]))
                    if not scope_valid:
                        application_causes.append({"component": "application_scope", "id": oid, "index": index, "state": "invalid"})
                    for component, state in selection_causes(oid):
                        application_causes.append({"component": "application_" + component, "id": oid, "index": index, "state": state})
                    state = _support_state(app["assessment"])
                    if state != "usable":
                        application_causes.append({"component": "application_assessment", "id": oid, "index": index, "state": state})
                    if scope_valid:
                        claim_edges.append({"type": "disposition_application", "from": {"kind": name, "id": rid}, "to": {"kind": "application", "id": oid, "index": index}})
            missing[name] = sorted(known[name] - seen)
            if missing[name]: inconsistent = True
        if corr_valid and any(row["disposition"] in {"partial", "not_realized", "unknown"} for row in corr["effects"]):
            inconsistent = True
        projection = []
        for oid, index in sorted(direct):
            obs = observations[oid]; app = obs["applications"][index]
            projection.append({"id": oid, "application": index, "original": obs["original_identity"],
                               "target_current_use": obs["current_use"], "scope": app["scope"],
                               "current_conditions": app["current_conditions"], "assessment_subject": app["assessment"]["subject"],
                               "assessment": observation_records[oid]["applications"][index]["assessment"]})
        subject = None if corr_subject is None else identity("claim", {"scope": value["scope"], "historical": hist["identity"],
            "change": change["identity"], "correspondence_subject": corr_subject, "correspondence_assessment": corr["assessment"],
            "applications": projection, "upstream_applicability": value["upstream"]["applicability"], "claim": claim})
        joint = assessment(value["joint_assessment"], subject)
        causes = []
        if hist["bindings"] and not all(hist["bindings"].values()):
            causes.append({"component": "historical_bindings", "state": "historical_unbound"})
        current = result["current_applicability"]
        if current["status"] != "available":
            causes.append({"component": "current_sources", "state": "unavailable"})
        else:
            state = _support_state(current["assessment"])
            if state != "usable": causes.append({"component": "upstream_assessment", "state": state})
        causes.extend(corr_causes); causes.extend(application_causes)
        if any(missing.values()):
            causes.append({"component": "claim_enumeration", "state": "inconsistent"})
        if claim["conclusion"] == "complete" and inconsistent:
            causes.append({"component": "claim_consistency", "state": "inconsistent"})
        usability = _summary(causes)
        joint_causes = list(causes)
        state = _support_state(joint)
        if state != "usable": joint_causes.append({"component": "joint_assessment", "state": state})
        joint["current_usability"] = _summary(joint_causes); joint["causes"] = joint_causes
        result["claim"] = {"status": "inconsistent" if claim["conclusion"] == "complete" and inconsistent else "consistent",
                           "subject": subject, "missing": missing, "joint_assessment": joint, "declared": claim,
                           "current_usability": usability, "causes": causes}
        result["graph_edges"].extend(claim_edges)
        if subject is not None:
            result["graph_edges"].extend([
                {"type": "claim_historical_upstream", "from": {"kind": "claim", "id": subject}, "to": {"kind": "historical_upstream", "id": hist["identity"]}},
                {"type": "claim_change", "from": {"kind": "claim", "id": subject}, "to": {"kind": "git_change", "id": change["identity"]}},
            ])
    except (Refusal, TypeError, KeyError, ValueError):
        result["claim"] = {"status": "invalid", "declared": value["claim"], "current_usability": "invalid",
                           "joint_assessment": assessment(value["joint_assessment"], None)}
        findings.append({"code": "invalid_claim"})
        return
    try:
        decision = value["decision"]
        if decision is not None:
            fields(decision, {"claim_subject", "joint_assessment_subject", "outcome", "authority", "provenance", "reasons", "limits"})
            for key in ("claim_subject", "joint_assessment_subject", "authority", "provenance"): string(decision[key])
            strings(decision["reasons"]); strings(decision["limits"])
            if decision["outcome"] not in {"accepted", "not_accepted", "deferred"}: raise Refusal("Invalid decision.")
            joint_id = None if value["joint_assessment"] is None else identity("joint_assessment", value["joint_assessment"])
            binding = "unavailable" if subject is None else ("matches" if decision["claim_subject"] == subject and decision["joint_assessment_subject"] == joint_id else "stale")
            decision_causes = list(joint_causes)
            if binding != "matches": decision_causes.append({"component": "decision_binding", "state": binding})
            result["decision"] = {"status": binding, "current_usability": _summary(decision_causes), "causes": decision_causes, "declared": decision}
    except (Refusal, TypeError, KeyError, ValueError):
        result["decision"] = {"status": "invalid", "declared": value["decision"], "current_usability": "invalid"}
        findings.append({"code": "invalid_decision"})


def _inventory(value: dict) -> dict:
    """Use exact, nonempty identities. parse_json already rejects repeated keys."""
    if not isinstance(value, dict):
        raise Refusal("Expected an inventory.")
    for key in value:
        if string(key) != key.strip() or not key.isprintable():
            raise Refusal("Invalid inventory key.")
    return value


def _record(value: dict, allowed: set[str]) -> dict:
    # Missing observations are reportable even when a whole handoff was lost.
    if not isinstance(value, dict) or value.keys() - allowed:
        raise Refusal("Invalid completion record.")
    return value


def _require_visible(value: str) -> None:
    # Marks and formatting need a base. Hangul fillers and braille blank
    # are classified as letters or symbols despite their empty appearance.
    if not any(unicodedata.category(ch)[0] in "LNPS" and ch not in "\u115f\u1160\u3164\uffa0\u2800"
               for ch in string(value)):
        raise Refusal("Expected visible completion text.")


def _outcome(row: dict | None, basis: str, results: tuple[str, ...], *,
             current: bool = True, branch: bool = False) -> str:
    if row is None:
        return "missing"
    keys = {"basis", "result", "observation"}
    _record(row, keys | {"hold"} if branch else keys)
    if not keys <= row.keys():
        return "missing"
    try:
        string(row["basis"])
        string(row["result"])
        _require_visible(row["observation"])
    except Refusal:
        return "invalid"
    if row["result"] not in results:
        return "invalid"
    if not current or row["basis"] != basis:
        return "stale"
    return row["result"]


def _disposition(report: dict, hold: dict | None, finished: bool) -> dict:
    """An explained hold is actionable, but still prevents completion."""
    if hold is None:
        if finished:
            return {**report, "status": "complete"}
        return {**report, "status": "incomplete", "hold": "missing"}
    try:
        fields(hold, {"reason", "owner", "next", "retry"})
        for value in hold.values():
            _require_visible(value)
    except Refusal:
        return {**report, "status": "incomplete", "hold": "invalid"}
    return {**report, "status": "held", "hold": hold}


def _expected(value: dict) -> dict:
    """Validate the same scope whether supplied alone or inside a completion record."""
    keys = {"revision", "issues", "branches"}
    fields(value, keys | {"delivery"} if isinstance(value, dict) and "delivery" in value else keys)
    string(value["revision"])
    issues = _inventory(value["issues"])
    if not issues:
        raise Refusal("Expected at least one Issue.")
    for issue in issues.values():
        fields(issue, {"criteria", "personal", "tracker", "target"})
        criteria = _inventory(issue["criteria"])
        if not criteria or issue["target"] not in ("open", "closed"):
            raise Refusal("Expected criteria and an intended tracker state.")
        for basis in criteria.values():
            string(basis)
        if issue["personal"] is not None:
            string(issue["personal"])
        string(issue["tracker"])
    for basis in _inventory(value["branches"]).values():
        string(basis)
    if "delivery" in value:
        completion_delivery(value["delivery"])
        _inventory(value["delivery"]["sources"])
        _inventory(value["delivery"]["residuals"])
    return value


def _submission_scope(value: dict) -> dict:
    fields(value, {"version", "expected", "observed"})
    if type(value["version"]) is not int or value["version"] not in (1, 2):
        raise Refusal("Unsupported completion version.")
    expected = _expected(value["expected"])
    if (value["version"] == 2) != ("delivery" in expected):
        raise Refusal("Version 2 completion requires the delivery inventory.")
    return expected


def _issue_completion(expected: dict, observed: dict | None, revision: str,
                      coordinator: dict | None = None) -> dict:
    criteria = expected["criteria"]
    if observed is None:
        observed = {}
    _record(observed, {"revision", "checks", "technical", "personal", "tracker", "hold"})
    actual = observed.get("revision")
    current = actual == revision
    checks = _inventory(observed.get("checks", {}))
    results = {
        key: _outcome(checks.get(key), basis, ("pass", "fail", "unsupported", "unknown"),
                      current=current)
        for key, basis in criteria.items()
    }
    for key in sorted(checks.keys() - criteria.keys()):
        results[key] = "unexpected"

    technical = observed.get("technical", "missing")
    if technical not in ("pass", "partial", "fail", "unknown", "missing"):
        technical = "invalid"
    elif technical != "missing" and not current:
        technical = "stale"
    elif technical == "pass" and any(result != "pass" for result in results.values()):
        technical = "unsupported"

    choice = expected["personal"]
    decision = observed.get("personal")
    if choice is None:
        personal = "not_requested" if decision is None else "unrequested"
    else:
        personal = _outcome(decision, choice, ("accepted", "pending", "declined"),
                            current=current)

    tracker = _outcome(observed.get("tracker"), expected["tracker"],
                       ("open", "closed", "unknown"), current=current)
    if tracker == "closed" and (expected["target"] != "closed" or technical != "pass"
                                or personal not in ("accepted", "not_requested")
                                or (coordinator is not None and any(
                                    state != "accepted" for state in coordinator.values()))):
        tracker = "premature_closure"
    report = {
        "revision": "current" if current else ("missing" if actual is None else "stale"),
        "checks": results, "technical": technical, "personal": personal,
        "target": expected["target"], "tracker": tracker,
    }
    if coordinator is not None:
        report["coordinator"] = coordinator
    return _disposition(report, observed.get("hold"), tracker == "closed")


def _delivery_completion(expected: dict, observed: dict) -> dict:
    delivery = expected["delivery"]
    _record(observed, {"revision", "scope_revision", "outcome", "recipient", "residuals"})
    current = (observed.get("scope_revision") == delivery["scope_revision"]
               and observed.get("revision") == expected["revision"])
    residuals = _inventory(observed.get("residuals", {}))
    reports = {}
    for key, basis in delivery["residuals"].items():
        row = residuals.get(key)
        result = _outcome(row, basis, ("resolved", "pending", "unknown"), current=current, branch=True)
        reports[key] = _disposition({"result": result}, row.get("hold") if row else None,
                                    result == "resolved")
    for key in sorted(residuals.keys() - delivery["residuals"].keys()):
        reports[key] = {"status": "unexpected"}
    return {
        "status": "incomplete", "scope_revision": "current" if current else "stale",
        **{key: _outcome(observed.get(key), delivery[key], ("pass", "fail", "unknown"), current=current)
           for key in ("outcome", "recipient")},
        "residuals": reports, "sources": "unverified", "policy": "unverified",
        "acceptance": "unverified", "project": "unverified",
    }


def _completion_status(report: dict) -> None:
    finished = all(item["status"] == "complete"
                   for group in (report["issues"], report["branches"]) for item in group.values())
    if "delivery" in report:
        finished = finished and report["delivery"]["status"] == "complete"
    report["status"] = "complete" if finished else "incomplete"


def completion(value: dict) -> dict:
    """Reconcile supplied records without consulting Git, a tracker or other files."""
    expected = _submission_scope(value)
    revision = expected["revision"]
    required = "delivery" in expected
    observed = _record(value["observed"], {"issues", "branches", "delivery"} if required else {"issues", "branches"})
    issues = expected["issues"]
    actual = _inventory(observed.get("issues", {}))
    issue_reports = {
        key: _issue_completion(issue, actual.get(key), revision,
                               {cid: "unverified" for cid in issue["criteria"]} if required else None)
        for key, issue in issues.items()
    }
    for key in sorted(actual.keys() - issues.keys()):
        issue_reports[key] = {"status": "unexpected"}

    branches = expected["branches"]
    resources = _inventory(observed.get("branches", {}))
    branch_reports = {}
    for key, basis in branches.items():
        row = resources.get(key)
        result = _outcome(row, basis, ("released", "retained", "unknown"), branch=True)
        hold = row.get("hold") if row is not None else None
        branch_reports[key] = _disposition({"result": result}, hold, result == "released")
    for key in sorted(resources.keys() - branches.keys()):
        branch_reports[key] = {"status": "unexpected"}

    report = {
        "issues": issue_reports, "branches": branch_reports,
        "limits": ["Supplied records only. No live state, evidence or authority was verified.",
                   "This report grants no acceptance or permission."],
    }
    if required:
        report["delivery"] = _delivery_completion(expected, observed.get("delivery", {}))
    _completion_status(report)
    return report


def _scope_differences(inventory: dict, submitted: dict, path: tuple[str, ...] = ()) -> Iterator[dict]:
    """Compare validated scopes by exact keys, including each criterion's owning Issue."""
    for key in sorted(inventory.keys() | submitted.keys()):
        location = (*path, key)
        if key not in submitted:
            status = "missing"
        elif key not in inventory:
            status = "extra"
        elif isinstance(inventory[key], dict):
            yield from _scope_differences(inventory[key], submitted[key], location)
            continue
        elif inventory[key] != submitted[key]:
            status = "changed"
        else:
            continue
        yield {"path": list(location), "status": status}


def _reconcile_delivery(project: dict, observed: dict, sources: dict, report: dict, cwd: str) -> None:
    delivery = project["delivery"]
    result = report["delivery"]
    result["sources"] = {key[7:]: "current" if match else "stale"
                         for key, match in sources["matches"].items() if key.startswith("source:")}
    result["project"] = "current" if Path(cwd).resolve(strict=True) == Path(delivery["project_root"]).resolve(strict=True) else "different"
    policy = sources["policy"]
    policy_status = "stale"
    if policy is not None:
        policy_status = policy["status"]
        if policy["scope_revision"] != delivery["scope_revision"]:
            policy_status = "stale"
        elif policy["coordinator"] in policy["authors"]:
            policy_status = "not_independent"
    result["policy"] = policy_status
    authority_current = (policy_status == "active" and result["project"] == "current"
                         and all(state == "current" for state in result["sources"].values()))
    report["continuation"] = policy["continuation"] if authority_current else {
        "status": "held", "reason": "Current project requirements and authority must be reconciled.",
        "owner": "Project coordinator", "next": "Restore the current project inputs and authority.",
        "retry": "The independently selected inputs are current and applicable.",
    }

    accepted = sources["acceptance"]
    acceptance_status = "stale"
    decisions = {}
    if accepted is not None:
        fields(accepted, {"version", "subject", "coordinator", "issues"})
        if type(accepted["version"]) is not int or accepted["version"] != 1:
            raise Refusal("Unsupported coordinator acceptance version.")
        string(accepted["subject"]); string(accepted["coordinator"])
        decisions = _inventory(accepted["issues"])
        for rows in decisions.values():
            _inventory(rows)
        if not authority_current:
            acceptance_status = "unavailable"
        elif accepted["coordinator"] != policy["coordinator"]:
            acceptance_status = "wrong_coordinator"
        elif accepted["subject"] == completion_subject(project, observed):
            acceptance_status = "current"
    result["acceptance"] = acceptance_status
    unexpected = sorted(decisions.keys() - project["issues"].keys())
    result["unexpected_acceptance"] = unexpected
    actual = observed.get("issues", {})
    for key, issue in project["issues"].items():
        rows = decisions.get(key, {})
        coordinator = {
            cid: _outcome(rows.get(cid), basis, ("accepted", "pending", "declined"),
                          current=acceptance_status == "current")
            for cid, basis in issue["criteria"].items()
        }
        for cid in sorted(rows.keys() - issue["criteria"].keys()):
            coordinator[cid] = "unexpected"
        report["issues"][key] = _issue_completion(issue, actual.get(key), project["revision"], coordinator)
    if (authority_current and acceptance_status == "current" and not unexpected
            and result["scope_revision"] == "current" and result["outcome"] == "pass"
            and result["recipient"] == "pass"
            and all(item["status"] == "complete" for item in result["residuals"].values())):
        result["status"] = "complete"
    _completion_status(report)
    report["limits"] = [
        "Selected local sources were reread and checked for changes; no lock or live tracker query was performed.",
        "The project must establish source completeness, ownership and actual coordinator independence.",
        "Acceptance records are compared, not authored or authenticated by this check. No action authority is granted.",
    ]


def reconcile(submission: str, inventory: str, inventory_sha256: str, *,
              required: bool = False, cwd: str | None = None) -> dict:
    """Compare both parts of a submission with the independently selected scope."""
    with reconciliation_inputs(submission, inventory, inventory_sha256) as inputs:
        try:
            project = _expected(inputs.inventory)
        except Refusal:
            raise Refusal("Invalid inventory. Supply the completion expected object.") from None
        if required and "delivery" not in project:
            raise Refusal("Required completion needs a version 2 delivery inventory and independent current inputs.")
        try:
            submitted = _submission_scope(inputs.submission)
            report = completion({**inputs.submission, "version": 2 if "delivery" in project else 1,
                                 "expected": project})
        except Refusal:
            raise Refusal("Invalid submission. Supply a supported completion record.") from None
        if "delivery" in project:
            with completion_sources(project["delivery"], (submission, inventory)) as sources:
                _reconcile_delivery(project, inputs.submission["observed"], sources, report,
                                    str(Path.cwd()) if cwd is None else cwd)
        report["submission_sha256"] = inputs.submission_sha256
        report["inventory_sha256"] = inputs.inventory_sha256
        report["scope_differences"] = list(_scope_differences(project, submitted))
        if report["scope_differences"]:
            report["status"] = "incomplete"
        report["limits"].append("The digests identify the supplied bytes only. The project must verify "
                                "inventory independence, completeness and currency.")
        return report


def completion_decision(submission: str, inventory: str, inventory_sha256: str, *,
                        cwd: str | None = None) -> dict:
    """Reread required completion immediately before an action; never grant authority.

    Callers must withhold the action unless decision is allow. A prior report or
    a parsed submission cannot replace this fresh operation. No files change.
    """
    try:
        report = reconcile(submission, inventory, inventory_sha256, required=True, cwd=cwd)
    except (Refusal, OSError, ValueError, TypeError, RuntimeError):
        return {"decision": "hold", "status": "unavailable", "error": "invalid_input",
                "reason": "Required completion inputs are missing, invalid or changed; reconcile setup before retrying."}
    except Exception:
        return {"decision": "hold", "status": "unavailable", "error": "internal_failure",
                "reason": "The completion check did not finish; the action remains held."}
    return {"decision": "allow" if report["status"] == "complete" else "hold",
            "status": report["status"], "report": report}


def _stop_hold(reason: str) -> dict:
    return {"continue": False, "stopReason": "Graphvon completion held. " + reason,
            "systemMessage": "Completion remains unaccepted. Stop cannot retract a message already delivered."}


def _turn_identity(record: dict) -> tuple[str, str]:
    session, turn = record.get("session_id"), record.get("turn_id")
    _require_visible(session)
    _require_visible(turn)
    if any(item != item.strip() or not item.isprintable() for item in (session, turn)):
        raise Refusal("Invalid native session or turn identity.")
    return session, turn


def _target_version(location: str) -> tuple[int, ...]:
    version = _file_version("completion target", location)
    if os.name == "posix":
        path = Path(location)
        file, parent = path.stat(), path.parent.stat()
        private_parent = parent.st_uid == os.geteuid() and not parent.st_mode & 0o077
        if file.st_uid != os.geteuid() or (file.st_mode & 0o077 and not private_parent):
            raise Refusal("Keep the completion target private.")
    return version


def _completion_target(location: str) -> tuple[tuple[str, str], str]:
    """Validate the selected callback and bind inspection without exposing IDs."""
    version = _target_version(location)
    text = receipt(location)
    target = fields(parse_json(text), {"version", "session_id", "turn_id"})
    if type(target["version"]) is not int or target["version"] != 1:
        raise Refusal("Expected version 1 of the completion target.")
    selected = _turn_identity(target)
    if _target_version(location) != version:
        raise Refusal("The selected completion target changed.")
    return selected, identity("graphvon.completion.target.v1", [location, list(version), text])


@contextmanager
def _stop_selection(event: dict, settings) -> Iterator[bool]:
    """The host can select a delivery turn independently of the emitted text."""
    if _TARGET not in settings:
        yield True
        return
    location = settings[_TARGET]
    selected, binding = _completion_target(location)
    yield _turn_identity(event) == selected
    if settings.get(_TARGET) != location or _completion_target(location)[1] != binding:
        raise Refusal("The selected completion target changed.")


def stop(event: dict, settings=None) -> dict:
    """Adapt the native Stop event, allowing at most one authorized continuation.

    Stop runs after an assistant message. Blocking asks for another turn; it
    neither prevents delivery of that message nor replaces a pre-action check.
    """
    settings = environ if settings is None else settings
    try:
        if not isinstance(event, dict) or event.get("hook_event_name") != "Stop":
            raise Refusal("Expected a native Stop event.")
        if type(event.get("stop_hook_active")) is not bool:
            raise Refusal("The Stop event must identify continuation state.")
        string(event.get("session_id"))
        cwd = string(event.get("cwd"))
        if not Path(cwd).is_absolute():
            raise Refusal("The Stop event must identify its checkout.")
        if not any(key in settings for key in (_INPUT, _INVENTORY, _INVENTORY_SHA256, _TARGET)):
            return {}
        selected = [settings.get(key) for key in (_INPUT, _INVENTORY, _INVENTORY_SHA256)]
        if not all(isinstance(item, str) and item.strip() for item in selected):
            return _stop_hold("Configure the input and both independent inventory settings before retrying.")
        try:
            with _stop_selection(event, settings) as applies:
                if not applies:
                    return {}
                decision = completion_decision(*selected, cwd=cwd)
        except Refusal:
            return _stop_hold(
                f"Check the native session and turn IDs and {_TARGET}. Select an absolute private "
                "version 1 target file with session_id and turn_id and keep it stable during the check."
            )
        if decision["decision"] == "allow":
            return {}
        if decision.get("error"):
            return _stop_hold(decision["reason"])
        # Identify pending report sections without broadcasting private records.
        report = decision["report"]
        pending = [f"report.{group}" for group in ("issues", "branches")
                   if any(row["status"] != "complete" for row in report[group].values())]
        if report["scope_differences"]:
            pending.append("report.scope_differences")
        if report["delivery"]["status"] != "complete":
            pending.append("report.delivery")
        guidance = f"Run graphvon-evidence require-completion privately and review {', '.join(pending)}. "
        if report["continuation"]["status"] != "authorized":
            return _stop_hold(
                "No current authority permits continuation. " + guidance +
                "Ask the project coordinator to check report.continuation for the reason, owner, next step "
                "and retry condition. Confirm current authority before resuming."
            )
        if event["stop_hook_active"]:
            return _stop_hold("The authorized continuation did not complete reconciliation. " + guidance +
                              "Coordinator action is required.")
        return {"decision": "block", "reason": (
            "Graphvon completion is incomplete. " + guidance +
            "Continue the authorized work, reconcile every remaining "
            "criterion, resource and whole-delivery obligation, and rerun require-completion before final delivery. "
            "Report partial progress and holds accurately. This continuation does not retract the message already delivered."
        )}
    except Exception:
        return _stop_hold("The Stop event or completion check is unavailable; resolve it before retrying.")


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Argument errors can include private paths and values.
        raise Refusal("Supply an operation and its inputs. Reconcile needs --inventory and --inventory-sha256; Stop reads stdin.")


def _single(values: list[str] | None, option: str) -> str:
    if not values or len(values) != 1:
        raise Refusal(f"Supply {option} exactly once.")
    return values[0]


def _inventory_selection(args: argparse.Namespace) -> tuple[str, str] | None:
    explicit = None
    if args.operation == "reconcile":
        explicit = (_single(args.inventory, "--inventory"),
                    _single(args.inventory_sha256, "--inventory-sha256"))
    elif args.inventory or args.inventory_sha256:
        raise Refusal("Inventory options require the reconcile operation.")
    elif args.operation == "check":
        return None

    path = environ.get(_INVENTORY)
    digest = environ.get(_INVENTORY_SHA256)
    if path is None and digest is None:
        return explicit
    if not path or not path.strip() or not digest or not digest.strip():
        raise Refusal(f"Set both {_INVENTORY} and {_INVENTORY_SHA256} to nonempty values.")
    if explicit is not None and (explicit[0] != path or explicit[1].lower() != digest.lower()):
        raise Refusal("The explicit inventory path and SHA-256 must match the project settings.")
    return path, digest


def _print_completion(result: dict) -> int:
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "complete" else 1


def _coordinate(args):
    from .delivery import basis, coordinate

    if args.input or args.inventory or args.inventory_sha256 or args.basis > 1:
        raise Refusal("Use coordinate with --order, --state and optionally --basis once.")
    try:
        order = parse_json(receipt(_single(args.order, "--order")))
        state = parse_json(receipt(_single(args.state, "--state")))
    except (OSError, ValueError, Refusal):
        raise Refusal("Supply --order and --state once each as absolute paths to readable JSON files.") from None
    if args.basis:
        print(json.dumps({"basis": basis(order, state)}))
        return 0
    return _print_completion(coordinate(order, state))


_PRACTICE = "GRAPHVON_PRACTICE_INVENTORY"
_PRACTICE_HASH = "GRAPHVON_PRACTICE_INVENTORY_SHA256"


def _practice_settings():
    return environ.get(_PRACTICE), environ.get(_PRACTICE_HASH)


def _governed_reservation(path, store, request, *, verify=False):
    """Recheck the owner's independent selection at the actual local operation.

    The host owns the settings and must serialize changes to the input files
    with this call. A claim records selection, not receipt at the destination.
    """
    from dataclasses import replace
    from .claims import Claim, ClaimStore
    from .dispatch import practice_claim, practice_rule

    owner = "Project inventory owner"
    action = None
    try:
        expected = {"version", "source", "claim"}
        fields(request, expected | ({"receipt", "reviewer", "observation"} if verify else {"operation"}))
        if type(request["version"]) is not int or request["version"] != 1:
            raise Refusal("Use a version 1 local reservation or observation.")
        claim = Claim.from_record(request["claim"])
        action = claim.action
        selected = _practice_settings()
        if not all(selected):
            raise Refusal("Supply the independent practice inventory and its approved SHA-256 together.")
        database = ClaimStore(store, string(request["source"]))

        def evaluate():
            nonlocal owner
            if selected != _practice_settings():
                raise Refusal("The selected practice inventory changed. Review the current decision.")
            with reconciliation_inputs(path, *selected) as inputs:
                if inputs.submission != request:
                    raise Refusal("The submitted operation changed during review.")
                rule = practice_rule(inputs.inventory, database.source, claim)
                owner = rule["owner"]
                if rule["requirement"] is None:
                    if verify:
                        raise Refusal("An exemption cannot confirm the use of a practice.")
                    return claim, None, inputs.submission_sha256
                if not rule["receipt"]:
                    raise Refusal("The required practice decision is missing or withdrawn.")
                location = rule["decision"]
                before = _file_version("practice decision", location)
                if before[:2] in (_file_version("inventory", selected[0])[:2], _file_version("input", path)[:2]):
                    raise Refusal("Use separate decision, inventory and submission files.")
                decision = parse_json(receipt(location))
                original = claim
                if verify:
                    basis = fields(parse_json(claim.basis), {"prior", "practice"})
                    original = replace(claim, basis=basis["prior"])
                checked = practice_claim(original, rule, decision)
                if verify and (checked != claim or request["receipt"] != rule["receipt"]
                               or request["reviewer"] != rule["reviewer"] or not string(request["observation"]).strip()):
                    raise Refusal("Match this observation to the original reservation, review and recipient.")
                if before != _file_version("practice decision", location):
                    raise Refusal("The selected decision changed. Review its current contents.")
                return checked, rule["receipt"], inputs.submission_sha256

        approved = evaluate()
        bound, decision, digest = approved

        def recheck():
            if evaluate() != approved:
                raise Refusal("Inputs changed before this operation. Reconcile the original reservation.")

        if verify:
            row = next((r for r in database.inspect() if r["attempt"] == claim.attempt), None)
            if (not row or not row["release"] or row["release"]["outcome"] != "present"
                    or row["release"]["evidence"] != digest
                    or row != dict(bound.record(), release=row["release"])):
                raise Refusal("Confirm the original effect and the digest of the recipient's exact observation.")
            recheck()
            result = dict(status="verified", attempt=claim.attempt, receipt=decision,
                          limits="Record correspondence only. Verify the recipient's observation and benefit separately.")
        else:
            database.claim(bound, recheck=recheck)
            result = dict(status="claimed", source=database.source, attempt=claim.attempt,
                          claim=bound.record(), receipt=decision)
    except Refusal as error:
        result = dict(status="held", action=action, owner=owner, reason=str(error),
                      next="Review the affected action with its owner. Check existing effects before retrying.")
    print(json.dumps(result, indent=2))
    return 1 if result["status"] == "held" else 0


def _practice(args):
    from .dispatch import practice_basis
    from .learning import practice_decision

    if (args.order or args.state or args.inventory or args.inventory_sha256 or args.write
            or args.basis > 1 or (args.basis and args.store)):
        raise Refusal("Use practice with --input and either --basis or --store for the selected stage.")
    path = _single(args.input, "--input")
    data = parse_json(receipt(path))
    if args.store:
        return _governed_reservation(path, _single(args.store, "--store"), data, verify=True)
    print(json.dumps({"basis": practice_basis(data)} if args.basis else practice_decision(data)))
    return 0


def _reservations(args: argparse.Namespace) -> int:
    from .claims import claim_request

    if args.inventory or args.inventory_sha256 or args.order or args.state or args.basis:
        raise Refusal("Use reservations with --store, --input and optionally --write.")
    store = _single(args.store, "--store")
    if not Path(store).is_absolute():
        raise Refusal("Supply an absolute --store path.")
    path = _single(args.input, "--input")
    operation = _single(args.write, "--write") if args.write else "inspect"
    try:
        request = parse_json(receipt(path))
    except Refusal:
        raise Refusal("Supply --input as an absolute path to a readable JSON reservation request.") from None
    if not isinstance(request, dict) or request.get("operation") != operation:
        raise Refusal("Use inspect without --write. For a change, match --write to the request operation.")
    if operation == "claim" and _practice_settings() != (None, None):
        return _governed_reservation(path, store, request)
    print(json.dumps(claim_request(request, store), indent=2))
    return 0


def main(argv=None):
    parser = _Parser(description="Check evidence and completion or manage local reservations.", allow_abbrev=False,
                     epilog=f"Set {_INVENTORY} and {_INVENTORY_SHA256} together to reconcile "
                            f"completion against the project inventory. For Stop, {_TARGET} can "
                            "select one native session and turn using a private JSON file. "
                            f"Set {_PRACTICE} and {_PRACTICE_HASH} for reviewed reservations. "
                            "Use practice --input with --basis for a scope, alone for a decision, "
                            "or with --store to verify a recorded outcome.")
    parser.add_argument("operation", choices=["check", "completion", "reconcile", "require-completion", "stop",
                                              "coordinate", "reservations", "practice"])
    parser.add_argument("--store", action="append", help="Absolute path to the private reservations database")
    parser.add_argument("--write", action="append", choices=("initialize", "claim", "release"),
                        help="Confirm the matching reservations operation. Omit for inspection only.")
    parser.add_argument("--order", action="append", help="Absolute path to the delivery order")
    parser.add_argument("--state", action="append", help="Absolute path to the delivery snapshot")
    parser.add_argument("--basis", action="count", default=0, help="Print the binding for new observations")
    parser.add_argument("--input", action="append", help="Absolute path to a JSON record")
    parser.add_argument("--inventory", action="append",
                        help="Absolute path to the project inventory, required for reconcile only")
    parser.add_argument("--inventory-sha256", action="append",
                        help="Separately approved SHA-256 of that file, required for reconcile only")
    try:
        args = parser.parse_args(argv)
        if args.operation == "stop":
            try:
                if (args.input or args.inventory or args.inventory_sha256 or args.order or args.state
                        or args.basis or args.store or args.write):
                    raise Refusal("Stop uses project settings.")
                result = stop(parse_json(sys.stdin.read()))
            except Exception:
                result = _stop_hold("The Stop event or configuration is invalid; reconcile setup before retrying.")
            print(json.dumps(result))
            return 0
        if args.operation == "reservations":
            return _reservations(args)
        if args.operation == "practice":
            return _practice(args)
        if args.store or args.write:
            raise Refusal("Use --store with practice or reservations and --write with reservations only.")
        if args.operation == "coordinate":
            return _coordinate(args)
        if args.order or args.state or args.basis:
            raise Refusal("Use --order, --state and --basis with coordinate only.")
        selection = _inventory_selection(args)
        if args.operation == "require-completion":
            if selection is None:
                raise Refusal("Required completion needs both independent inventory settings.")
            selected_input = _single(args.input, "--input") if args.input else string(environ.get(_INPUT))
            result = completion_decision(selected_input, *selection)
            print(json.dumps(result, indent=2))
            return 3 if result.get("error") == "internal_failure" else (2 if result.get("error") else
                    (0 if result["decision"] == "allow" else 1))
        if not args.input:
            raise Refusal("Supply --input.")
        if selection is not None:
            return _print_completion(reconcile(_single(args.input, "--input"), *selection))
    except Refusal as error:
        result = {"error": "invalid_input", "reason": str(error)}
        if "args" in locals() and args.operation == "require-completion":
            result.update(decision="hold", status="unavailable")
        print(json.dumps(result))
        return 2
    try:
        value = parse_json(receipt(args.input[-1]))
        if args.operation == "completion":
            return _print_completion(completion(value))
        root(value)
    except (Refusal, OSError, ValueError, TypeError):
        print(json.dumps({"error": "invalid_input"})); return 2
    try:
        print(json.dumps(check(value), ensure_ascii=False, indent=2)); return 0
    except Exception:
        print(json.dumps({"error": "internal_failure"})); return 3


if __name__ == "__main__":
    raise SystemExit(main())
