"""Milestone M2 tests: NIST OSCAL 1.1.2 Component Definition & Assessment Results (SAR)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.validate_controls import ROOT
from security_controls.assessor import HUMAN_ATTESTATION_CONTROLS, assess_forge_bundle
from security_controls.cli import main as cli_main
from security_controls.full_index import load_full_index
from security_controls.loader import EXPECTED_COSIS_USE_CASES, load_library
from security_controls.oscal import (
    build_oscal_assessment_results,
    build_oscal_component_definition,
    validate_oscal_document_schema,
)
from security_controls.resolver import resolve_effective_profile


@pytest.mark.unit
def test_m2_component_definition_validates_against_official_nist_v112_schema() -> None:
    lib = load_library(ROOT)
    full_idx = load_full_index(ROOT)
    comp_schema = ROOT / "schema" / "oscal_component_schema.json"
    assert comp_schema.is_file()

    for uc_id in EXPECTED_COSIS_USE_CASES:
        profile = resolve_effective_profile(lib, use_case_ids=[uc_id])
        comp_doc = build_oscal_component_definition(
            profile,
            component_title=f"MCP Runtime ({uc_id})",
            full_index=full_idx,
        )
        errors = validate_oscal_document_schema(comp_doc, comp_schema)
        assert errors == [], f"{uc_id} component-definition schema errors: {errors}"
        reqs = comp_doc["component-definition"]["components"][0]["control-implementations"][0][
            "implemented-requirements"
        ]
        assert len(reqs) == len(profile.controls)

    composite = resolve_effective_profile(
        lib, use_case_ids=["UC-AGENT-SINGLE", "UC-DEV"], baseline="moderate"
    )
    comp_a = build_oscal_component_definition(composite, full_index=full_idx)
    comp_b = build_oscal_component_definition(composite, full_index=full_idx)
    assert comp_a == comp_b
    assert validate_oscal_document_schema(comp_a, comp_schema) == []


@pytest.mark.integration
def test_m2_assessment_results_validates_against_official_nist_v112_schema() -> None:
    lib = load_library(ROOT)
    sar_schema = ROOT / "schema" / "oscal_assessment-results_schema.json"
    assert sar_schema.is_file()

    manifest = {
        "protocol_revision": "2026-07-28",
        "auth": {"type": "bearer", "token_env": "ACME_API_TOKEN"},
        "upstream": {"timeout_seconds": 10.0, "max_response_bytes": 32768},
        "tools": [
            {"name": "get_incident", "annotations": {"destructiveHint": False}},
            {"name": "delete_incident", "annotations": {"destructiveHint": True}},
        ],
    }
    release_artifacts = {
        "container_image": "ghcr.io/bsommers/acme-incidents:2.0.1",
        "governance": {"requires_appsec_destructive_signoff": True},
        "oscal_assurance": {"open_poam_items": 0},
    }
    findings = assess_forge_bundle(lib, manifest, release_artifacts, five_gates_passed=True)
    sar_doc = build_oscal_assessment_results(findings, ssp_href="oscal/ssp.json")
    assert validate_oscal_document_schema(sar_doc, sar_schema) == []

    oscal_findings = sar_doc["assessment-results"]["results"][0]["findings"]
    assert len(oscal_findings) == len(findings)

    # Human controls must remain other-than-satisfied even when all technical gates pass
    by_cid = {f.control_id: f for f in findings}
    for human_cid in HUMAN_ATTESTATION_CONTROLS:
        assert by_cid[human_cid].state == "other-than-satisfied"
        assert by_cid[human_cid].assessor_type == "human-attestation-required"

    # Non-isolated bundle must flip SC-39 to other-than-satisfied
    unisolated = assess_forge_bundle(
        lib,
        manifest,
        {
            "container_image": "ghcr.io/bsommers/acme-incidents:2.0.1",
            "governance": {"requires_appsec_destructive_signoff": True},
            "oscal_assurance": {"open_poam_items": 1},
        },
        five_gates_passed=True,
    )
    assert next(f for f in unisolated if f.control_id == "SC-39").state == "other-than-satisfied"


@pytest.mark.smoke
def test_m2_cli_export_component_def_and_sar(tmp_path: Path) -> None:
    comp_out = tmp_path / "component-definition.json"
    rc_comp = cli_main(
        [
            "export-component-def",
            "--use-case",
            "UC-AGENT-SINGLE",
            "--use-case",
            "UC-DEV",
            "--output",
            str(comp_out),
        ]
    )
    assert rc_comp == 0
    comp_doc = json.loads(comp_out.read_text(encoding="utf-8"))
    assert comp_doc["component-definition"]["metadata"]["oscal-version"] == "1.1.2"

    manifest_path = tmp_path / "forge-manifest.json"
    rel_path = tmp_path / "forge-release-artifacts.json"
    sar_out = tmp_path / "assessment-results.json"
    manifest_path.write_text(
        json.dumps(
            {
                "protocol_revision": "2026-07-28",
                "auth": {"type": "none"},
                "upstream": {"timeout_seconds": 10.0, "max_response_bytes": 32768},
                "tools": [{"name": "ping_status", "annotations": {"destructiveHint": False}}],
            }
        ),
        encoding="utf-8",
    )
    rel_path.write_text(
        json.dumps(
            {
                "container_image": "ghcr.io/bsommers/demo:1.0.0",
                "governance": {"requires_appsec_destructive_signoff": False},
                "oscal_assurance": {"open_poam_items": 0},
            }
        ),
        encoding="utf-8",
    )
    rc_sar = cli_main(
        [
            "export-sar",
            "--manifest",
            str(manifest_path),
            "--release-artifacts",
            str(rel_path),
            "--output",
            str(sar_out),
        ]
    )
    assert rc_sar == 0
    sar_doc = json.loads(sar_out.read_text(encoding="utf-8"))
    assert sar_doc["assessment-results"]["metadata"]["oscal-version"] == "1.1.2"

    rc_verify = cli_main(
        ["verify-bundle", "--component-def", str(comp_out), "--sar", str(sar_out)]
    )
    assert rc_verify == 0
