#!/usr/bin/env python3
"""Validate reusable workflows and optional caller repositories."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import yaml

UNSAFE_EXPR_RE = re.compile(r"\$\{\{\s*(inputs|github\.event\.)")


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: top-level YAML must be a mapping")
    return data


def get_on_block(doc: dict[str, Any]) -> Any:
    # PyYAML 1.1 parses bare `on:` as boolean True.
    if "on" in doc:
        return doc["on"]
    if True in doc:
        return doc[True]
    return None


def validate_reusable_repo(repo_root: Path) -> list[str]:
    errors: list[str] = []
    workflows_dir = repo_root / ".github" / "workflows"
    if not workflows_dir.is_dir():
        return [f"Missing workflows directory: {workflows_dir}"]

    for wf_path in sorted(workflows_dir.glob("*.yml")):
        try:
            doc = load_yaml(wf_path)
        except Exception as exc:
            errors.append(f"{wf_path}: invalid YAML ({exc})")
            continue

        on_block = get_on_block(doc)
        if not on_block:
            errors.append(f"{wf_path}: missing 'on' trigger")
            continue

        jobs = doc.get("jobs")
        if not isinstance(jobs, dict) or not jobs:
            errors.append(f"{wf_path}: missing or empty 'jobs'")
            continue

        for job_id, job in jobs.items():
            if not isinstance(job, dict):
                errors.append(f"{wf_path}: job '{job_id}' must be a mapping")
                continue
            for step in job.get("steps") or []:
                if not isinstance(step, dict):
                    continue
                run_cmd = step.get("run")
                if isinstance(run_cmd, str) and UNSAFE_EXPR_RE.search(run_cmd):
                    errors.append(
                        f"{wf_path}: job '{job_id}' step '{step.get('name', '?')}' "
                        "interpolates inputs or github.event.* directly in run:; pass via env:"
                    )

    return errors


def validate_caller_repo(reusable_root: Path, caller_root: Path) -> list[str]:
    errors: list[str] = []
    reusable_dir = reusable_root / ".github" / "workflows"
    caller_dir = caller_root / ".github" / "workflows"

    reusable_specs: dict[str, dict[str, Any]] = {}
    for wf_path in reusable_dir.glob("*.yml"):
        doc = load_yaml(wf_path)
        on_block = get_on_block(doc)
        if isinstance(on_block, dict) and "workflow_call" in on_block:
            reusable_specs[wf_path.name] = doc

    for caller_path in sorted(caller_dir.glob("*.yml")):
        try:
            doc = load_yaml(caller_path)
        except Exception as exc:
            errors.append(f"{caller_path}: invalid YAML ({exc})")
            continue

        caller_perms = doc.get("permissions") or {}
        jobs = doc.get("jobs") or {}
        for job_id, job in jobs.items():
            if not isinstance(job, dict) or "uses" not in job:
                continue
            uses = str(job["uses"])
            if "/.github/workflows/" not in uses:
                continue
            target_part = uses.split("/.github/workflows/", 1)[1]
            wf_name = target_part.split("@", 1)[0]
            if wf_name not in reusable_specs:
                errors.append(
                    f"{caller_path}: job '{job_id}' references unknown reusable workflow '{wf_name}'"
                )
                continue

            callee = reusable_specs[wf_name]
            wf_call = get_on_block(callee).get("workflow_call") or {}
            allowed_inputs = wf_call.get("inputs") or {}
            callee_secrets = wf_call.get("secrets") or {}
            callee_perms = callee.get("permissions") or {}

            # Check caller inputs exist on callee
            caller_with = job.get("with") or {}
            for key in caller_with:
                if key not in allowed_inputs:
                    errors.append(
                        f"{caller_path}: job '{job_id}' passes unknown input '{key}' to '{wf_name}'"
                    )

            # Check required secrets are passed
            caller_secrets = job.get("secrets")
            if caller_secrets != "inherit":
                passed = caller_secrets if isinstance(caller_secrets, dict) else {}
                for sec_name, sec_spec in callee_secrets.items():
                    if isinstance(sec_spec, dict) and sec_spec.get("required") and sec_name not in passed:
                        errors.append(
                            f"{caller_path}: job '{job_id}' missing required secret '{sec_name}' for '{wf_name}'"
                        )

            # Check caller grants all permissions required by callee
            job_perms = job.get("permissions") or caller_perms
            for perm, level in callee_perms.items():
                if job_perms.get(perm) != level:
                    errors.append(
                        f"{caller_path}: job '{job_id}' permission '{perm}' is "
                        f"'{job_perms.get(perm)}', expected '{level}' for '{wf_name}'"
                    )

    return errors


def main(argv: list[str]) -> int:
    reusable_root = Path(__file__).resolve().parent.parent
    errors = validate_reusable_repo(reusable_root)

    for caller_arg in argv[1:]:
        errors.extend(validate_caller_repo(reusable_root, Path(caller_arg).resolve()))

    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    print("OK: all workflow contracts valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
