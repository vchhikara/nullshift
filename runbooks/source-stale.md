# Source stale (alert SourceStale)

Meaning: no batch was sealed for more than 2 hours. The approved snapshot stays unchanged. No effect reaches the IGA.

1. Check the HR source. Run `curl` against its `/openapi.json` or the source status page.
2. Check the ingestion service error output for the last seal attempt. The pipeline code does not write stage log lines yet (see `telemetry.md`).
3. If the source is down, wait. NullShift never releases on a missing source.
4. If the source is up, fetch again and seal again. A repeat of the same generation is safe (the same raw digest returns the same batch).
5. If the seal refuses with `ConflictingGeneration`, the source sent other bytes for a sealed generation. Do not retry. Contact the source owner.
