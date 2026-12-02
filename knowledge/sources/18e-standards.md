# NullShift | Source section 18.5

### 18.5 Standards and infrastructure references

| ID | Publisher / author | Document and canonical URL | Publication / version | Evidence scope / limitation |
|---|---|---|---|---|
| S01 | IETF | [SCIM Core Schema][S01] | RFC 7643; Sep 2015 | Identity schema standard; custom HR extensions required. |
| S02 | IETF | [SCIM Protocol][S02] | RFC 7644; Sep 2015 | Protocol and optional Bulk semantics, not atomic commit guarantee. |
| S03 | PostgreSQL | [Transactions][S03] | Current manual; living docs | Local transaction atomicity; not external IGA exactly-once. |
| S04 | OpenAPI Initiative | [OpenAPI Specification][S04] | Latest living specification | Interface description standard, not business safety or interoperability test. |
| S05 | CNCF CloudEvents | [CloudEvents specification][S05] | Living repository | Event envelope interoperability; not application ordering, completeness or transaction semantics. |
| S06 | NIST | [Zero Trust Architecture][S06] | SP 800-207; Aug 2020 | Security guidance; not evidence of compliance. |
| S07 | NIST | [AI Risk Management Framework][S07] | AI RMF 1.0; Jan 2023 | Governance and risk guidance; not certification. |
| S08 | JSON Schema | [Draft 2020-12 specification][S08] | Draft 2020-12 | Structural validation; identity business invariants remain custom. |
| S09 | IETF | [JSON Canonicalization Scheme][S09] | RFC 8785; Jun 2020 | Canonicalization for reproducible bytes/digests; does not authenticate origin by itself. |
| S10 | PostgreSQL | [PostgreSQL license][S10] | Living license text | Permissive core license; extensions separately licensed. |

[S01]: https://www.rfc-editor.org/rfc/rfc7643
[S02]: https://www.rfc-editor.org/rfc/rfc7644
[S03]: https://www.postgresql.org/docs/current/tutorial-transactions.html
[S04]: https://spec.openapis.org/oas/latest.html
[S05]: https://github.com/cloudevents/spec
[S06]: https://csrc.nist.gov/pubs/sp/800/207/final
[S07]: https://www.nist.gov/itl/ai-risk-management-framework
[S08]: https://json-schema.org/draft/2020-12
[S09]: https://www.rfc-editor.org/rfc/rfc8785
[S10]: https://www.postgresql.org/about/licence/
