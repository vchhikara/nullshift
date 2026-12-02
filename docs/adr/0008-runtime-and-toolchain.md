# ADR-0008: Python 3.14 toolchain with uv, no container runtime

Requirements: QA-03, SEC-05, SRE-05

## Context

Python 3.14.4 and uv 0.12.9 exist. No Docker, no Podman, no root.

## Decision

Use uv with a lockfile. Use pytest, Hypothesis, Ruff and mypy. Run PostgreSQL and services as user processes. Provide start/stop scripts that refuse root. OCI packaging stays conditional on a rootless runtime.

## Rejected alternatives

- System Python packages: not reproducible.
- Install Docker: needs root.

## Conditions that would change this decision

A rootless container runtime becomes available.
