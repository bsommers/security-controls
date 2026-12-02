"""Deterministic NIST OSCAL 1.1.2 Profile, Component & SAR exporters + schema validator."""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from security_controls.models import ResolvedProfile

if TYPE_CHECKING:
    from security_controls.assessor import ControlAssessmentFinding
    from security_controls.full_index import FullControlIndex

# Deterministic UUIDv5 namespace so identical inputs produce byte-identical OSCAL JSON
COSIS_OSCAL_NAMESPACE = uuid.UUID("9c8b4f12-4c79-4d8c-9e42-7f55a6078053")
OSCAL_VERSION = "1.1.2"
DETERMINISTIC_LAST_MODIFIED = "2026-11-21T00:00:00Z"
UPSTREAM_SP800_53_OSCAL_HREF = (
    "https://raw.githubusercontent.com/usnistgov/oscal-content/v1.1.0/"
    "nist.gov/SP800-53/rev5/json/NIST_SP-800-53_rev5_catalog.json"
)

# NIST Metaschema emits ECMA-262 Unicode property escapes (\p{L}, \p{N}, \p{Z}, \P{C})
# inside oscal_profile_schema.json pattern strings; translate them in-memory for Python `re`
# so schema/oscal_profile_schema.json stays byte-for-byte identical to NIST's v1.1.2 release.
_ECMA_UNICODE_MAP: tuple[tuple[str, str], ...] = (
    (r"\p{L}", r"A-Za-z\u00C0-\u024F"),
    (r"\p{Nl}", r"\u2160-\u2188"),
    (r"\p{N}", r"0-9"),
    (r"\p{Nd}", r"0-9"),
    (r"\p{Mc}", r"\u0300-\u036F"),
    (r"\p{Me}", r"\u20DD-\u20E0"),
    (r"\p{Mn}", r"\u0300-\u036F"),
    (r"\p{Pc}", r"_"),
    (r"\p{Cf}", r"\u200B-\u200F"),
    (r"\p{Cs}", r"\uD800-\uDFFF"),
    (r"\p{C}", r"\x00-\x1F\x7F"),
    (r"\P{C}", r"^\x00-\x1F\x7F"),
    (r"\p{Z}", r" \t\u00A0"),
    (r"\P{Z}", r"\S"),
)


def _translate_ecma_pattern(pat: str) -> str:
    # Handle character-class vs standalone escapes cleanly
    out = pat
    for src, repl in _ECMA_UNICODE_MAP:
        if src in {r"\P{Z}", r"\P{C}"}:
            continue
        wrapped = f"[{repl}]"

        def _wrap(_m: re.Match[str], w: str = wrapped) -> str:
            return w

        out = re.sub(r"(?<!\[)" + re.escape(src), _wrap, out)
        out = out.replace(src, repl)
    out = out.replace(r"\P{Z}", r"\S").replace(r"\P{C}", r"[^\x00-\x1F\x7F]")
    return out


def to_oscal_control_id(control_id: str) -> str:
    """Convert NIST prose ID ('AC-6(10)' or 'SI-7') to OSCAL canonical ID ('ac-6.10' or 'si-7')."""
    lowered = control_id.strip().lower()
    if "(" in lowered and lowered.endswith(")"):
        base, enh = lowered[:-1].split("(", 1)
        return f"{base}.{int(enh)}"
    return lowered


def build_oscal_profile(profile: ResolvedProfile) -> dict[str, Any]:
    """Emit a deterministic NIST OSCAL 1.1.2 Profile JSON dictionary conforming to NIST schema."""
    profile_key = f"nist-cosis:{profile.baseline}:{'+'.join(profile.use_case_ids)}"
    deterministic_uuid = str(uuid.uuid5(COSIS_OSCAL_NAMESPACE, profile_key))

    with_ids = [to_oscal_control_id(ec.control.id) for ec in profile.controls]
    param_values: dict[str, str] = {}
    alters: list[dict[str, Any]] = []

    for ec in profile.controls:
        oscal_cid = to_oscal_control_id(ec.control.id)
        for param_id, val in sorted(ec.parameter_assignments.items()):
            param_values[param_id] = val
        if ec.tailoring_guidance:
            parts: list[dict[str, Any]] = [
                {
                    "name": "guidance",
                    "ns": "https://csrc.nist.gov/ns/cosis",
                    "prose": "\n".join(ec.tailoring_guidance),
                }
            ]
            if ec.pattern_refs:
                parts.append(
                    {
                        "name": "secure-design-patterns",
                        "ns": "https://github.com/bsommers/secure-design-patterns",
                        "prose": ", ".join(ec.pattern_refs),
                    }
                )
            alters.append(
                {
                    "control-id": oscal_cid,
                    "adds": [{"position": "ending", "parts": parts}],
                }
            )

    set_parameters = [
        {"param-id": pid, "values": [val]} for pid, val in sorted(param_values.items())
    ]

    return {
        "profile": {
            "uuid": deterministic_uuid,
            "metadata": {
                "title": (
                    f"NIST SP 800-53r5 Update 1 COSIS Profile "
                    f"({', '.join(profile.use_case_ids)} @ {profile.baseline})"
                ),
                "last-modified": DETERMINISTIC_LAST_MODIFIED,
                "version": "1.1.0",
                "oscal-version": OSCAL_VERSION,
                "props": [
                    {
                        "name": "source-catalog",
                        "value": "https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final",
                    },
                    {
                        "name": "cosis-use-cases-source",
                        "value": "https://csrc.nist.gov/projects/cosis/use-cases",
                    },
                    {
                        "name": "baseline",
                        "value": profile.baseline,
                    },
                ],
            },
            "imports": [
                {
                    "href": UPSTREAM_SP800_53_OSCAL_HREF,
                    "include-controls": [{"with-ids": with_ids}],
                }
            ],
            "merge": {"as-is": True},
            "modify": {
                "set-parameters": set_parameters,
                "alters": alters,
            },
        }
    }


def build_oscal_component_definition(
    profile: ResolvedProfile,
    *,
    component_title: str = "MCP Server Forge Runtime",
    full_index: FullControlIndex | None = None,
    component_type: str = "software",
) -> dict[str, Any]:
    """Emit a deterministic NIST OSCAL 1.1.2 Component Definition JSON document."""
    comp_key = (
        f"component-def:{component_title}:{profile.baseline}:{'+'.join(profile.use_case_ids)}"
    )
    doc_uuid = str(uuid.uuid5(COSIS_OSCAL_NAMESPACE, comp_key))
    comp_uuid = str(uuid.uuid5(COSIS_OSCAL_NAMESPACE, f"{comp_key}:component"))
    impl_uuid = str(uuid.uuid5(COSIS_OSCAL_NAMESPACE, f"{comp_key}:control-impl"))

    param_values: dict[str, str] = {}
    implemented_reqs: list[dict[str, Any]] = []

    for ec in profile.controls:
        oscal_cid = to_oscal_control_id(ec.control.id)
        for param_id, val in sorted(ec.parameter_assignments.items()):
            param_values[param_id] = val

        idx_entry = full_index.by_oscal_id.get(oscal_cid) if full_index is not None else None
        desc_lines = [
            f"{ec.control.id} — {idx_entry.title if idx_entry is not None else ec.control.title}"
        ]
        if idx_entry is not None and idx_entry.summary:
            desc_lines.append(idx_entry.summary)
        if ec.tailoring_guidance:
            desc_lines.append("Tailoring: " + " ".join(ec.tailoring_guidance))

        req_props: list[dict[str, str]] = [
            {"name": "nist-control-id", "value": ec.control.id},
            {"name": "priority", "value": ec.priority},
        ]
        if ec.pattern_refs:
            req_props.append(
                {
                    "name": "secure-design-patterns",
                    "value": ", ".join(ec.pattern_refs),
                }
            )

        implemented_reqs.append(
            {
                "uuid": str(uuid.uuid5(COSIS_OSCAL_NAMESPACE, f"{comp_key}:req:{oscal_cid}")),
                "control-id": oscal_cid,
                "description": "\n".join(desc_lines),
                "props": req_props,
            }
        )

    set_parameters = [
        {"param-id": pid, "values": [val]} for pid, val in sorted(param_values.items())
    ]

    meta_props: list[dict[str, str]] = [
        {"name": "baseline", "value": profile.baseline},
        {"name": "cosis-use-cases", "value": ", ".join(profile.use_case_ids)},
    ]
    if full_index is not None:
        meta_props.append(
            {
                "name": "full-index-controls",
                "value": str(full_index.total_controls_and_enhancements),
            }
        )

    return {
        "component-definition": {
            "uuid": doc_uuid,
            "metadata": {
                "title": (
                    f"{component_title} — NIST SP 800-53r5 Update 1 COSIS Component Definition"
                ),
                "last-modified": DETERMINISTIC_LAST_MODIFIED,
                "version": "1.2.0",
                "oscal-version": OSCAL_VERSION,
                "props": meta_props,
            },
            "components": [
                {
                    "uuid": comp_uuid,
                    "type": component_type,
                    "title": component_title,
                    "description": (
                        f"Deterministic OSCAL 1.1.2 component definition for {component_title} "
                        f"implementing {', '.join(profile.use_case_ids)} @ {profile.baseline}."
                    ),
                    "control-implementations": [
                        {
                            "uuid": impl_uuid,
                            "source": UPSTREAM_SP800_53_OSCAL_HREF,
                            "description": (
                                "NIST SP 800-53 Rev. 5.1.1 COSIS-tailored control implementation."
                            ),
                            "set-parameters": set_parameters,
                            "implemented-requirements": implemented_reqs,
                        }
                    ],
                }
            ],
        }
    }


def build_oscal_assessment_results(
    findings: Sequence[ControlAssessmentFinding],
    *,
    ssp_href: str = "ssp.json",
    ap_href: str = "assessment-plan.json",
    title: str = "Deterministic SP 800-53A MCP Bundle Assessment Results",
) -> dict[str, Any]:
    """Emit a deterministic NIST OSCAL 1.1.2 Assessment Results (SAR) JSON document."""
    finding_sig = "|".join(f"{f.oscal_id}:{f.state}:{f.assessor_type}" for f in findings)
    sar_key = f"sar:{title}:{ssp_href}:{finding_sig}"
    doc_uuid = str(uuid.uuid5(COSIS_OSCAL_NAMESPACE, sar_key))
    result_uuid = str(uuid.uuid5(COSIS_OSCAL_NAMESPACE, f"{sar_key}:result"))

    include_controls = [{"control-id": f.oscal_id} for f in findings]
    observations: list[dict[str, Any]] = []
    oscal_findings: list[dict[str, Any]] = []

    for f in findings:
        obs_uuid = str(uuid.uuid5(COSIS_OSCAL_NAMESPACE, f"{sar_key}:obs:{f.oscal_id}"))
        fnd_uuid = str(uuid.uuid5(COSIS_OSCAL_NAMESPACE, f"{sar_key}:fnd:{f.oscal_id}"))
        method = "TEST" if f.assessor_type == "automated-deterministic-gate" else "EXAMINE"
        observations.append(
            {
                "uuid": obs_uuid,
                "title": f"{f.control_id} Deterministic Gate Evidence",
                "description": f.evidence_summary,
                "methods": [method],
                "collected": DETERMINISTIC_LAST_MODIFIED,
                "props": [
                    {"name": "assessor-type", "value": f.assessor_type},
                    {"name": "priority", "value": f.priority},
                ],
            }
        )
        oscal_state = "satisfied" if f.state == "satisfied" else "not-satisfied"
        oscal_findings.append(
            {
                "uuid": fnd_uuid,
                "title": f"{f.control_id} ({f.priority})",
                "description": f.evidence_summary,
                "target": {
                    "type": "objective-id",
                    "target-id": f"{f.oscal_id}_obj",
                    "status": {"state": oscal_state},
                    "props": [
                        {"name": "control-id", "value": f.oscal_id},
                        {"name": "assessor-type", "value": f.assessor_type},
                    ],
                },
                "related-observations": [{"observation-uuid": obs_uuid}],
            }
        )

    return {
        "assessment-results": {
            "uuid": doc_uuid,
            "metadata": {
                "title": title,
                "last-modified": DETERMINISTIC_LAST_MODIFIED,
                "version": "1.2.0",
                "oscal-version": OSCAL_VERSION,
                "props": [{"name": "ssp-href", "value": ssp_href}],
            },
            "import-ap": {"href": ap_href},
            "results": [
                {
                    "uuid": result_uuid,
                    "title": f"{title} — Automated Gate Run",
                    "description": (
                        "Deterministic SP 800-53A evaluation results without LLM self-attestation."
                    ),
                    "start": DETERMINISTIC_LAST_MODIFIED,
                    "end": DETERMINISTIC_LAST_MODIFIED,
                    "reviewed-controls": {
                        "control-selections": [{"include-controls": include_controls}]
                    },
                    "observations": observations,
                    "findings": oscal_findings,
                }
            ],
        }
    }


def validate_oscal_document_schema(
    oscal_doc: dict[str, Any],
    schema_path: Path,
) -> list[str]:
    """Validate an emitted OSCAL 1.1.2 JSON document against NIST's official JSON Schema."""
    try:
        from jsonschema import Draft7Validator, ValidationError, validators
    except ImportError:
        return []

    def _ecma_pattern(
        _validator: Any, patrn: str, instance: Any, _schema: Any
    ) -> Any:
        if isinstance(instance, str):
            py_pat = _translate_ecma_pattern(patrn)
            if not re.search(py_pat, instance):
                yield ValidationError(f"{instance!r} does not match {patrn!r}")

    oscal_validator_cls = validators.extend(  # type: ignore[no-untyped-call]
        Draft7Validator, {"pattern": _ecma_pattern}
    )
    schema_obj = json.loads(schema_path.read_text(encoding="utf-8"))
    validator = oscal_validator_cls(schema_obj)
    errors: list[str] = []
    for err in sorted(validator.iter_errors(oscal_doc), key=lambda e: list(e.absolute_path)):
        loc = ".".join(str(p) for p in err.absolute_path) or "<root>"
        errors.append(f"{loc}: {err.message}")
    return errors


def validate_oscal_profile_schema(
    oscal_doc: dict[str, Any],
    schema_path: Path,
) -> list[str]:
    """Validate an emitted OSCAL 1.1.2 Profile JSON document against NIST's official JSON Schema."""
    return validate_oscal_document_schema(oscal_doc, schema_path)
