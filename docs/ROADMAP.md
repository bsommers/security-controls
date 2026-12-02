# Security Controls Library — Milestone Roadmap

> **Status Legend:** `done` = shipped & verified · `open` = next active milestone · `proposed` = planned follow-on

[← Back to Project README](../README.md) · [Documentation Hub](README.md) · [M1 Research Spike Plan](plans/01-research-spike-oscal-cosis-automated-overlay-compilation.md)

---

## Roadmap Progression

```mermaid
flowchart LR
    M0["M0: v1.0.0 (done)\nSP 800-53r5 Upd1 + 5 COSIS Overlays\n+ OSCAL 1.1.2 Profile Exporter"] --> M1["M1: v1.1.0 (done)\nRESEARCH SPIKE: Upstream OSCAL Full\nIngestion & Automated SP 800-53A Checks"]
    M1 --> M2["M2: v1.2.0 (done)\nExecutable SP 800-53A Control\nAssessors & Component/SAR Gate"]
    M2 --> M3["M3: v1.3.0 (done)\nCI Attestation Action for\nMCP Server Forge & Agent Repos"]
```

---

## Milestone Summary

| Milestone | Target | Status | Focus | Exit Gate Command |
|-----------|--------|:------:|-------|-------------------|
| **M0** | `v1.0.0` | `done` | **Core NIST SP 800-53r5 Update 1 & COSIS Use-Case Library** — All 20 control families, 45 grounded core controls/enhancements, all 5 NIST COSIS use-case overlays (`UC-GEN`, `UC-PRED`, `UC-AGENT-SINGLE`, `UC-AGENT-MULTI`, `UC-DEV`), deterministic multi-overlay resolver, OSCAL 1.1.2 Profile exporter, and `MCP-001..008` crosswalk | `python3 scripts/validate_controls.py && pytest -q` |
| **M1** | `v1.1.0` | `done` | **Research Spike: Upstream NIST OSCAL 5.1.1+ Full-Catalog Sync, Evolving COSIS Draft Tracking & Automated SP 800-53A Assessment Rules** — Time-boxed empirical spike evaluating full 1,189-control `usnistgov/oscal-content` streaming ingestion, NIST COSIS draft publication schema alignment, and deterministic SP 800-53A evidence evaluators against forged MCP servers | `pytest -m "smoke or unit or integration" && python3 scripts/validate_controls.py` |
| **M2** | `v1.2.0` | `done` | **Executable SP 800-53A Assessors & OSCAL Component Definition / SAR Schema Gate** — Emits deterministic NIST OSCAL `1.1.2` `component-definition` & `assessment-results` JSON validated against verbatim NIST `oscal_component_schema.json` & `oscal_assessment-results_schema.json` over the 1,189-control `full-index.json` | `python3 scripts/validate_controls.py && pytest -q` |
| **M3** | `v1.3.0` | `done` | **Cross-Repo Compliance Gate (`forge` + `secure-design-patterns` + `security-controls` + `security-assurance`)** — Added `verify-bundle` NIST OSCAL `1.1.2` schema gate paired with the SHA-pinned `bsommers/security-assurance` `action.yml` ATO Gate | `python3 scripts/validate_controls.py && pytest -q` |

---

## Execution Blueprints (`docs/plans/`)

- **[Plan 01 — Research Spike: Upstream NIST OSCAL Full Ingestion, COSIS Draft Alignment & Automated SP 800-53A Control Assessment (`Milestone M1`)](plans/01-research-spike-oscal-cosis-automated-overlay-compilation.md)** (`status: done`) — Research questions, four falsifiable hypotheses, spike prototypes, non-fabrication guardrails, and Go/No-Go decision gates for `M2`.
- **[ADR-0001 — Upstream NIST OSCAL 5.1.1 Full-Catalog Indexing, Metaschema Validation & Deterministic SP 800-53A Boundary](adr/0001-oscal-ingestion-and-attestation-boundary.md)** (`Accepted`) — Empirical timings (`33.55 ms` compile, `2.26 ms` cold load, `298.91 KiB` index) and `5 / 5` NIST OSCAL `1.1.2` schema validation results.
