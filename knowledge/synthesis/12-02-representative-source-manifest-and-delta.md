### 12.2 Representative source manifest and delta

```json
{
  "source_generation": "export-2026-12-03-001",
  "sequence": 152,
  "kind": "delta",
  "source_base": "export-2026-12-02-001",
  "scope": "workforce-authority-v2",
  "source_contract": "hr-v4",
  "mapping_version": "map-17",
  "schema_version": "delta-2",
  "expected_parts": 2,
  "expected_records": 1000,
  "end_marker": "source-attested-token",
  "source_manifest_digest": "sha256:...",
  "effective_interval": {"start": "2026-12-02T00:00:00Z", "end": "2026-12-03T00:00:00Z"}
}
```

```json
{
  "source_event_id": "event-152-77",
  "source_subject_id": "employee-opaque-77",
  "attribute": "designation",
  "old_value": {"kind": "value", "id": "job-3"},
  "new_value": {"kind": "value", "id": "job-4"},
  "source_object_version_before": "v15",
  "source_object_version_after": "v16",
  "effective_time": "2026-12-02T11:00:00Z",
  "sequence_within_generation": 77
}
```

These are representative schemas, not actual source payloads. Tenant/source scope comes from authenticated connector binding; do not trust JSON to choose tenant. Seal adds locally verified manifest/root digest, observed counts, all part hashes, completeness status, canonicalization version, exposure reference, candidate lineage and immutable normalized artifact. If source does not supply old values, derive them from verified source base and explicitly record that fact. Event order/version and type distinguish `unset`, `null`, `delete`, `create`, `unchanged`; a full snapshot has separate schema and absence semantics. Use [JSON Schema 2020-12](https://json-schema.org/draft/2020-12) for structural validation plus domain validation. Reject unbounded fields, unsafe numbers, unexpected types and malicious path/URI; source object reference must be configured internal storage rather than arbitrary caller URL.

