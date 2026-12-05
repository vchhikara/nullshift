# Deploy notes (storage and audit)

## Encrypted artifacts (G5)

- Encryption is ON by default. Every service that opens the artifact store (worker, review, gateway, training, backup tools) reads the key `artifact_key` from `NS_SECRETS` (default `var/secrets`) through the same reader as all secrets (mode 0600 is required). Create the key once with `uv run python scripts/make_artifact_key.py`. A service never creates a key by itself, and a missing key stops it (the store never writes plain files by mistake). `scripts/dev.sh start` creates the key for the dev stack. `NS_ARTIFACT_ENCRYPT=0` is the opt-out for tests and for a host that must write plain files. The test suite sets it to 0 in `tests/conftest.py`. Never set it to 0 in a deploy.
- Files get a header `NSENC1`. Plain files from before still read. New files are encrypted. Digests stay the digests of the plain bytes.
- A backup copies the encrypted files. A restore needs the key. Back up `artifact_key` apart from the data (see `runbooks/backup-restore.md`).
- Rotating the key needs a re-write of every file. It has no tool yet.

## Audit chain (G5)

`scripts/export_audit.py OUT.ndjson` writes `audit_log`, `decision` and `model_event` as a hash chain and prints the head hash. `scripts/verify_audit_chain.py OUT.ndjson --head <hash>` checks it. Store the head hash on a system the database operator cannot write.

## Independent audit store (G5)

A small service (`services/audit_store/`) keeps a second copy of the audit rows. It has its own process, its own PostgreSQL database (`nullshift_audit`) and its own login (`ns_audit`).

1. One time, with the `nsadmin` login: `uv run python services/audit_store/main.py --init`. It creates the database, the login `ns_audit` (INSERT and SELECT only), the table `audit_line`, the triggers that block UPDATE, DELETE and TRUNCATE, and two secrets in `NS_SECRETS` (`ns_audit`, `audit_store_token`).
2. Start it: `uv run python services/audit_store/main.py`. It binds 127.0.0.1. `NS_AUDIT_PORT` (8450), `NS_AUDIT_DB`, `NS_PG_PORT` set the place.
3. Send new rows (run it often, for example every minute): `uv run python scripts/ship_audit.py`. It reads with `ns_backup`, sends only rows the store lacks, and prints the head hash. Keep that hash where the database operator cannot write.
4. Check: `uv run python scripts/verify_audit_store.py --head <stored hash>`. Exit 1 means a changed line, a removed line (gap in the line numbers or a hash break) or a cut tail (head differs).

How it works: `POST /append` is compare-and-append. The caller names the head it saw. The service stores the lines only if that is still the head, else it answers 409. The service computes the hashes. A UNIQUE key on the previous hash makes the database refuse two lines on one head. Rows are shipped only when they are older than 5 seconds (`--lag`), because a slow transaction can commit a low id late. A transaction longer than the lag can be missed: compare row counts after a long job.

Tests: `tests/sre/test_audit_store.py` (real PostgreSQL, the service as its own process), `tests/sre/test_backup_encrypted.py`, `tests/sto/test_encrypt_cleanup.py`.

## Residual (stays open)

- KMS or HSM key custody and WORM or object-lock storage for artifacts and the audit trail are platform services. This repository does not provide them. A person with the key file and the host can still read and rewrite the data. The chain finds an edit only if the head hash was kept elsewhere.
- The key file is on the same host as the data. It protects a stolen disk or a copied backup. It does not protect against a person or a process with the same Unix user. It is not a KMS.
- The audit store is a separate process and database, but on the same host and Unix user as the main system. A person who has the `nsadmin` login or the file system can drop the triggers and rewrite the lines. It is not WORM. The hash chain and a head hash kept elsewhere make such an edit visible. For real immutability, run the store on another host with another operator, or write the head hash to object-lock storage.
