# Deploy notes (storage and audit)

## Encrypted artifacts (G5)

- Set `NS_ARTIFACT_ENCRYPT=1` in the environment of every service that opens the artifact store (worker, review, gateway, training, backup tools). The store reads the key `artifact_key` from `NS_SECRETS` (default `var/secrets`) through the same reader as all secrets (mode 0600 is required). Create the key once with `uv run python scripts/make_artifact_key.py`. A service never creates a key by itself, and a missing key stops it.
- Files get a header `NSENC1`. Plain files from before still read. New files are encrypted. Digests stay the digests of the plain bytes.
- A backup copies the encrypted files. A restore needs the key. Back up `artifact_key` apart from the data (see `runbooks/backup-restore.md`).
- Rotating the key needs a re-write of every file. It has no tool yet.

## Audit chain (G5)

`scripts/export_audit.py OUT.ndjson` writes `audit_log`, `decision` and `model_event` as a hash chain and prints the head hash. `scripts/verify_audit_chain.py OUT.ndjson --head <hash>` checks it. Store the head hash on a system the database operator cannot write.

## Residual (stays open)

- KMS or HSM key custody and WORM or object-lock storage for artifacts and the audit trail are platform services. This repository does not provide them. A person with the key file and the host can still read and rewrite the data. The chain finds an edit only if the head hash was kept elsewhere.
