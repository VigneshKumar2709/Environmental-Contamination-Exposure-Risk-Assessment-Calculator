"""Comprehensive test suite for risk_engine, validation, storage, exports, and Streamlit UI."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

import openpyxl
import pytest
from streamlit.testing.v1 import AppTest

from risk_engine.risk_calculations import calculate_hazard_index
from risk_engine.unit_conversion import convert_concentration, convert_duration
from src.calculator import InputValidationError, normalize_concentration, normalize_duration_days, run_assessment
from src.models import (
    INSUFFICIENT_DATA_MESSAGE,
    RISK_LEVEL_HIGH,
    RISK_LEVEL_INSUFFICIENT,
    RISK_LEVEL_LOW,
    RISK_LEVEL_MODERATE,
    AssessmentInput,
)
from src.reference_data import ReferenceDataManager
from src.reporting import generate_excel_bytes, generate_pdf_bytes
from src.storage import AssessmentStorage, get_sample_demo_input
from src.validation import validate_raw_form_inputs


@pytest.fixture()
def tmp_ref_mgr(tmp_path: Path) -> ReferenceDataManager:
    return ReferenceDataManager(path=tmp_path / "ref.json")


@pytest.fixture()
def tmp_storage(tmp_path: Path) -> AssessmentStorage:
    return AssessmentStorage(path=tmp_path / "assessments.json")


def test_sample_demonstration_case_lead_groundwater(tmp_ref_mgr: ReferenceDataManager) -> None:
    """Lead has no established RfD or CSF; CDI is calculated, HQ/CR are not invented."""
    sample = get_sample_demo_input()
    result = run_assessment(sample, reference_manager=tmp_ref_mgr)

    assert result.inputs.contaminant_name == "Lead"
    assert result.inputs.concentration == 0.015
    assert result.inputs.concentration_unit == "mg/L"
    assert result.inputs.is_sample_demo is True

    # Hand check: CDI = (0.015 * 2.0 * 365 * 1.0) / (70 * 365) = 0.0004285714 mg/kg-day
    assert result.indicators.estimated_daily_intake == pytest.approx(0.015 * 2.0 / 70.0, rel=1e-4)
    assert result.indicators.reference_dose_rfd is None
    assert result.indicators.cancer_slope_factor is None
    assert result.indicators.screening_hazard_quotient is None
    assert result.indicators.lifetime_cancer_risk is None
    assert result.indicators.guideline_ratio == pytest.approx(1.5, rel=1e-3)

    assert result.has_sufficient_data is False
    assert result.risk_level == RISK_LEVEL_INSUFFICIENT
    assert result.risk_label == "Insufficient Scientific Data"


def test_unit_conversions_and_cross_phase_rejection() -> None:
    q1 = convert_concentration(15.0, "µg/L")
    assert q1.normalized_value == pytest.approx(0.015)
    assert q1.normalized_unit == "mg/L"
    assert q1.original_value == 15.0
    assert q1.original_unit == "µg/L"

    q2 = convert_concentration(0.25, "mg/kg", "µg/kg")
    assert q2.normalized_value == pytest.approx(250.0)
    assert q2.normalized_unit == "µg/kg"

    with pytest.raises(ValueError):
        convert_concentration(10.0, "mg/L", "mg/kg")

    val, unit = normalize_concentration(50.0, "µg/m³")
    assert val == pytest.approx(0.05)
    assert unit == "mg/m³"
    assert normalize_duration_days(6, "months") == pytest.approx(6 * 30.4375)
    assert convert_duration(2, "years").days == pytest.approx(730.5)


def test_ingestion_hq_and_cancer_risk_hand_verified(tmp_ref_mgr: ReferenceDataManager) -> None:
    # Arsenic at 0.010 mg/L for 1 year:
    # CDI = (0.010 * 2.0 * 365 * 1) / (70 * 365) = 0.0002857143 mg/kg-day
    # HQ = 0.0002857143 / 0.0003 = 0.952381 (Moderate)
    # LADD = 0.0002857143 / 70 = 4.08163e-6 -> ILCR = 4.08163e-6 * 1.5 = 6.1224e-6 (Moderate)
    res_1yr = run_assessment(
        AssessmentInput(
            contaminant_name="Arsenic",
            concentration=10.0,
            concentration_unit="µg/L",
            exposure_pathway="Drinking contaminated water",
            exposure_duration=1,
            duration_unit="years",
            affected_medium="Groundwater",
        ),
        reference_manager=tmp_ref_mgr,
    )
    assert res_1yr.has_sufficient_data is True
    assert res_1yr.indicators.screening_hazard_quotient == pytest.approx(0.952381, rel=1e-3)
    assert res_1yr.indicators.lifetime_cancer_risk == pytest.approx(6.1224e-6, rel=1e-3)
    assert res_1yr.risk_level == RISK_LEVEL_MODERATE
    assert res_1yr.risk_label == "Preliminary Screening Concern: Moderate"

    # Same concentration over 30 years scales LADD & ILCR by 30x -> 1.8367e-4 (> 1e-4 -> High)
    res_30yr = run_assessment(
        AssessmentInput(
            contaminant_name="Arsenic",
            concentration=0.010,
            concentration_unit="mg/L",
            exposure_pathway="Drinking contaminated water",
            exposure_duration=30,
            duration_unit="years",
            affected_medium="Groundwater",
        ),
        reference_manager=tmp_ref_mgr,
    )
    assert res_30yr.indicators.lifetime_cancer_risk == pytest.approx(1.8367e-4, rel=1e-3)
    assert res_30yr.risk_level == RISK_LEVEL_HIGH
    assert res_30yr.risk_label == "Preliminary Screening Concern: High"

    # Low risk: Arsenic at 0.1 µg/L for 1 year -> HQ ~ 0.0095, ILCR ~ 6.12e-8
    res_low = run_assessment(
        AssessmentInput(
            contaminant_name="Arsenic",
            concentration=0.1,
            concentration_unit="µg/L",
            exposure_pathway="Drinking contaminated water",
            exposure_duration=1,
            duration_unit="years",
            affected_medium="Groundwater",
        ),
        reference_manager=tmp_ref_mgr,
    )
    assert res_low.risk_level == RISK_LEVEL_LOW
    assert res_low.risk_label == "Preliminary Screening Concern: Low"


def test_inhalation_pathway_and_cancer_risk(tmp_ref_mgr: ReferenceDataManager) -> None:
    # Mercury in Air: 1.0 µg/m³ = 0.001 mg/m³, EF=350 d/yr -> EC_nc = 0.001*(350/365) = 0.0009589 mg/m³
    # HQ = 0.0009589 / 0.0003 = 3.1963 -> High
    hg_res = run_assessment(
        AssessmentInput(
            contaminant_name="Mercury",
            concentration=1.0,
            concentration_unit="µg/m³",
            exposure_pathway="Inhalation",
            exposure_duration=1,
            duration_unit="years",
            affected_medium="Air",
        ),
        reference_manager=tmp_ref_mgr,
    )
    assert hg_res.has_sufficient_data is True
    assert hg_res.indicators.inhalation_ec_nc == pytest.approx(0.001 * 350.0 / 365.0, rel=1e-3)
    assert hg_res.indicators.screening_hazard_quotient == pytest.approx((0.001 * 350.0 / 365.0) / 0.0003, rel=1e-3)
    assert hg_res.risk_level == RISK_LEVEL_HIGH


def test_dermal_pathway_and_missing_dermal_factors(tmp_ref_mgr: ReferenceDataManager) -> None:
    # Arsenic soil dermal contact has RAGS Part E ABSd=0.03 and GIABS=1.0
    as_dermal = run_assessment(
        AssessmentInput(
            contaminant_name="Arsenic",
            concentration=50.0,
            concentration_unit="mg/kg",
            exposure_pathway="Dermal contact",
            exposure_duration=1,
            duration_unit="years",
            affected_medium="Soil",
        ),
        reference_manager=tmp_ref_mgr,
    )
    expected_dad = (50.0 * 1e-6 * 5700.0 * 0.07 * 0.03 * 350.0 * 1.0) / (70.0 * 365.0)
    assert as_dermal.has_sufficient_data is True
    assert as_dermal.indicators.estimated_daily_intake == pytest.approx(expected_dad, rel=1e-3)
    assert as_dermal.indicators.screening_hazard_quotient == pytest.approx(expected_dad / 0.0003, rel=1e-3)

    # Mercury soil dermal contact lacks ABSd and GIABS -> Insufficient Scientific Data
    hg_dermal = run_assessment(
        AssessmentInput(
            contaminant_name="Mercury",
            concentration=20.0,
            concentration_unit="mg/kg",
            exposure_pathway="Dermal contact",
            exposure_duration=1,
            duration_unit="years",
            affected_medium="Soil",
        ),
        reference_manager=tmp_ref_mgr,
    )
    assert hg_dermal.has_sufficient_data is False
    assert hg_dermal.risk_level == RISK_LEVEL_INSUFFICIENT
    assert any("ABSd" in m for m in hg_dermal.indicators.missing_parameters)


def test_advanced_exposure_parameter_overrides(tmp_ref_mgr: ReferenceDataManager) -> None:
    # Child receptor (15 kg, 1.0 L/day) vs custom EF=180 days/yr
    res = run_assessment(
        AssessmentInput(
            contaminant_name="Benzene",
            concentration=0.005,
            concentration_unit="mg/L",
            exposure_pathway="Drinking contaminated water",
            exposure_duration=2,
            duration_unit="years",
            affected_medium="Groundwater",
            exposure_assumptions={
                "receptor_profile": "Child (Default)",
                "body_weight_kg": 15.0,
                "ingestion_rate": 1.0,
                "exposure_frequency_days_year": 180.0,
            },
        ),
        reference_manager=tmp_ref_mgr,
    )
    expected_add = (0.005 * 1.0 * 180.0 * 2.0) / (15.0 * (2.0 * 365.0))
    assert res.indicators.estimated_daily_intake == pytest.approx(expected_add, rel=1e-4)
    assert res.indicators.exposure_parameters_detail["parameter_sources"]["exposure_frequency_days_year"] == "User-provided"


def test_hazard_index_compatible_endpoints_only(tmp_ref_mgr: ReferenceDataManager) -> None:
    r_cd_water = run_assessment(
        AssessmentInput("Cadmium", 0.003, "mg/L", "Drinking contaminated water", 1, "years", "Groundwater"),
        reference_manager=tmp_ref_mgr,
    )
    r_cd_food = run_assessment(
        AssessmentInput("Cadmium", 0.1, "mg/kg", "Consumption of contaminated food", 1, "years", "Food"),
        reference_manager=tmp_ref_mgr,
    )
    r_benzene = run_assessment(
        AssessmentInput("Benzene", 0.005, "mg/L", "Drinking contaminated water", 1, "years", "Groundwater"),
        reference_manager=tmp_ref_mgr,
    )
    r_lead = run_assessment(get_sample_demo_input(), reference_manager=tmp_ref_mgr)

    groups, excluded = calculate_hazard_index(
        [
            (r.assessment_id, r.inputs.contaminant_name, r.indicators.screening_hazard_quotient, r.indicators.target_endpoint)
            for r in [r_cd_water, r_cd_food, r_benzene, r_lead]
        ]
    )
    assert len(groups) == 1
    assert groups[0].target_endpoint == "Renal (significant proteinuria)"
    assert groups[0].hazard_index == pytest.approx(
        r_cd_water.indicators.screening_hazard_quotient + r_cd_food.indicators.screening_hazard_quotient,
        rel=1e-3,
    )
    assert any("Lead" in e for e in excluded)


def test_custom_contaminant_and_insufficient_data(tmp_ref_mgr: ReferenceDataManager) -> None:
    res = run_assessment(
        AssessmentInput(
            contaminant_name="  PFAS   (GenX)  ",
            concentration=0.5,
            concentration_unit="mg/L",
            exposure_pathway="Drinking contaminated water",
            exposure_duration=30,
            duration_unit="days",
            affected_medium="Groundwater",
        ),
        reference_manager=tmp_ref_mgr,
    )
    assert res.inputs.contaminant_name == "PFAS (GenX)"
    assert res.has_sufficient_data is False
    assert res.risk_level == RISK_LEVEL_INSUFFICIENT
    assert res.insufficient_data_message == INSUFFICIENT_DATA_MESSAGE


def test_custom_affected_medium_other_handling(tmp_ref_mgr: ReferenceDataManager) -> None:
    invalid = validate_raw_form_inputs(
        contaminant_name="Lead",
        concentration_raw="5.0",
        concentration_unit="mg/kg",
        exposure_pathway="Ingestion",
        exposure_duration_raw="30",
        duration_unit="days",
        affected_medium_choice="Other",
        custom_medium_raw="   ",
    )
    assert invalid.is_valid is False and "custom_medium" in invalid.field_errors

    valid = validate_raw_form_inputs(
        contaminant_name="Lead",
        concentration_raw="1.5e1",
        concentration_unit="mg/kg",
        exposure_pathway="Ingestion",
        exposure_duration_raw="1.5",
        duration_unit="years",
        affected_medium_choice="Other",
        custom_medium_raw="  River   Sediment  ",
    )
    assert valid.is_valid and valid.cleaned_input is not None
    res = run_assessment(valid.cleaned_input, reference_manager=tmp_ref_mgr)
    assert res.inputs.affected_medium == "River Sediment"
    assert res.risk_level == RISK_LEVEL_INSUFFICIENT


def test_comprehensive_form_validation_scenarios() -> None:
    assert "contaminant_name" in validate_raw_form_inputs("", "0.015", "mg/L", "Drinking contaminated water", "1", "years", "Groundwater").field_errors
    assert "contaminant_name" in validate_raw_form_inputs("12345", "0.015", "mg/L", "Drinking contaminated water", "1", "years", "Groundwater").field_errors
    assert "concentration" in validate_raw_form_inputs("Lead", "-0.015", "mg/L", "Drinking contaminated water", "1", "years", "Groundwater").field_errors
    assert "concentration" in validate_raw_form_inputs("Lead", "0", "mg/L", "Drinking contaminated water", "1", "years", "Groundwater").field_errors
    assert "concentration" in validate_raw_form_inputs("Lead", "abc", "mg/L", "Drinking contaminated water", "1", "years", "Groundwater").field_errors
    assert "exposure_pathway" in validate_raw_form_inputs("Lead", "0.015", "mg/L", "", "1", "years", "Groundwater").field_errors
    assert "exposure_duration" in validate_raw_form_inputs("Lead", "0.015", "mg/L", "Drinking contaminated water", "", "years", "Groundwater").field_errors
    assert "exposure_duration" in validate_raw_form_inputs("Lead", "0.015", "mg/L", "Drinking contaminated water", "-5", "days", "Groundwater").field_errors
    assert "exposure_pathway" in validate_raw_form_inputs("Lead", "10", "mg/kg", "Drinking contaminated water", "1", "years", "Soil").field_errors
    assert "concentration_unit" in validate_raw_form_inputs("Lead", "0.5", "mg/L", "Consumption of contaminated food", "1", "years", "Food").field_errors


def test_configurable_reference_data_extension(tmp_ref_mgr: ReferenceDataManager) -> None:
    tmp_ref_mgr.upsert_contaminant(
        name="Nitrate",
        chemical_class="Inorganic Anion",
        notes="WHO guideline for nitrate in drinking water.",
        water_guideline=50.0,
        water_source="WHO Drinking-Water Guideline (50 mg/L)",
        oral_rfd=1.6,
        oral_rfd_source="US EPA IRIS Oral RfD",
        organization="US EPA / WHO",
        publication_year="2022",
        target_endpoint="Methemoglobinemia",
    )
    res = run_assessment(
        AssessmentInput(
            contaminant_name="Nitrate",
            concentration=10.0,
            concentration_unit="mg/L",
            exposure_pathway="Drinking contaminated water",
            exposure_duration=1,
            duration_unit="years",
            affected_medium="Groundwater",
        ),
        reference_manager=tmp_ref_mgr,
    )
    assert res.has_sufficient_data is True
    assert res.risk_level == RISK_LEVEL_LOW
    assert res.indicators.guideline_ratio == pytest.approx(0.2)
    assert res.indicators.target_endpoint == "Methemoglobinemia"


@pytest.mark.parametrize(
    "bad_input",
    [
        AssessmentInput("", 0.01, "mg/L", "Drinking contaminated water", 1, "years", "Groundwater"),
        AssessmentInput("Lead", -1.0, "mg/L", "Drinking contaminated water", 1, "years", "Groundwater"),
        AssessmentInput("Lead", 0.0, "mg/L", "Drinking contaminated water", 1, "years", "Groundwater"),
        AssessmentInput("Lead", 0.01, "mg/L", "Drinking contaminated water", 0, "years", "Groundwater"),
        AssessmentInput("Lead", 10.0, "mg/kg", "Drinking contaminated water", 1, "years", "Groundwater"),
        AssessmentInput("Lead", 10.0, "mg/L", "Ingestion", 1, "years", "Soil"),
        AssessmentInput("Benzene", 1.0, "mg/L", "Inhalation", 1, "years", "Air"),
    ],
)
def test_invalid_inputs_raise_validation_error(
    bad_input: AssessmentInput, tmp_ref_mgr: ReferenceDataManager
) -> None:
    with pytest.raises(InputValidationError):
        run_assessment(bad_input, reference_manager=tmp_ref_mgr)


def test_storage_persistence_restart_duplicates_and_corruption(
    tmp_path: Path, tmp_ref_mgr: ReferenceDataManager
) -> None:
    db_path = tmp_path / "assessments.json"
    storage1 = AssessmentStorage(path=db_path)
    storage1.ensure_sample_seeded(ref_mgr=tmp_ref_mgr)

    res1 = run_assessment(
        AssessmentInput("Arsenic", 0.005, "mg/L", "Drinking contaminated water", 6, "months", "Surface water"),
        reference_manager=tmp_ref_mgr,
    )
    res2 = run_assessment(
        AssessmentInput("Cadmium", 15.0, "mg/kg", "Ingestion", 90, "days", "Soil"),
        reference_manager=tmp_ref_mgr,
    )
    res2.assessment_id = res1.assessment_id
    saved1 = storage1.save(res1)
    saved2 = storage1.save(res2)
    assert saved1.assessment_id != saved2.assessment_id

    storage2 = AssessmentStorage(path=db_path)
    loaded = storage2.load_all()
    assert len(loaded) == 3
    assert storage2.excel_path.exists()
    assert storage2.backup_path.exists()
    df = storage2.load_dataframe()
    assert len(df) == 3

    assert storage2.delete(saved1.assessment_id) is True
    assert len(storage2.load_all()) == 2

    # Invalid/incomplete record in JSON is skipped cleanly without crashing
    import json
    raw_list = json.loads(db_path.read_text(encoding="utf-8"))
    raw_list.append({"assessment_id": "BAD-1"})
    db_path.write_text(json.dumps(raw_list), encoding="utf-8")
    loaded_with_bad = storage2.load_all(use_cache=False)
    assert len(loaded_with_bad) == 2
    assert storage2.last_warning is not None and "Skipped" in storage2.last_warning

    db_path.write_text("{not valid json", encoding="utf-8")
    storage3 = AssessmentStorage(path=db_path)
    assert storage3.load_all() == []
    assert storage3.last_warning is not None
    assert (tmp_path / "assessments.corrupt.bak").exists()


def _extract_pdf_streams_text(pdf_bytes: bytes) -> str:
    """Extract readable text from ReportLab PDF streams (ASCII85 + FlateDecode or raw)."""
    import base64
    import re
    import zlib

    chunks: list[str] = [pdf_bytes.decode("latin-1", errors="ignore")]
    for match in re.finditer(rb"stream[\r\n]+(.*?)endstream", pdf_bytes, flags=re.DOTALL):
        raw = match.group(1).strip()
        for candidate in (raw,):
            try:
                decompressed = zlib.decompress(base64.a85decode(candidate, adobe=True))
                chunks.append(decompressed.decode("latin-1", errors="ignore"))
                continue
            except Exception:
                pass
            try:
                chunks.append(zlib.decompress(candidate).decode("latin-1", errors="ignore"))
            except Exception:
                pass
    return "\n".join(chunks).replace(") Tj (", "").replace(r"\(", "(").replace(r"\)", ")")


def test_pdf_and_excel_exports(tmp_ref_mgr: ReferenceDataManager) -> None:
    arsenic_res = run_assessment(
        AssessmentInput("Arsenic", 0.010, "mg/L", "Drinking contaminated water", 1, "years", "Groundwater"),
        reference_manager=tmp_ref_mgr,
    )
    lead_res = run_assessment(get_sample_demo_input(), reference_manager=tmp_ref_mgr)
    unknown_res = run_assessment(
        AssessmentInput("Unknown Chemical Z", 2.5, "mg/kg", "Ingestion", 14, "days", "Soil"),
        reference_manager=tmp_ref_mgr,
    )

    # 1. Verify ReportLab PDF for full quantitative case (Arsenic)
    pdf_bytes = generate_pdf_bytes(
        arsenic_res,
        all_history_results=[arsenic_res, lead_res],
        ref_mgr=tmp_ref_mgr,
    )
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 3000
    pdf_text = _extract_pdf_streams_text(pdf_bytes)
    assert arsenic_res.assessment_id in pdf_text
    assert "Arsenic" in pdf_text
    assert "US EPA" in pdf_text
    assert "not a substitute for accredited laboratory testing" in pdf_text
    assert "Page 1 of" in pdf_text

    # 2. Verify PDF for insufficient scientific data case
    pdf_unknown = generate_pdf_bytes(unknown_res, ref_mgr=tmp_ref_mgr)
    assert pdf_unknown.startswith(b"%PDF-")
    unknown_text = _extract_pdf_streams_text(pdf_unknown)
    assert "Insufficient Scientific Data" in unknown_text
    assert "Unknown Chemical Z" in unknown_text

    # 3. Verify 5-sheet formatted Excel workbook for multiple assessments
    xlsx_bytes = generate_excel_bytes(
        [arsenic_res, lead_res, unknown_res],
        all_history_results=[arsenic_res, lead_res, unknown_res],
        ref_mgr=tmp_ref_mgr,
    )
    wb = openpyxl.load_workbook(BytesIO(xlsx_bytes))
    assert wb.sheetnames == [
        "Assessment Summary",
        "Exposure Parameters",
        "Calculation Results",
        "Scientific References",
        "Assessment History",
    ]
    ws1 = wb["Assessment Summary"]
    assert ws1.freeze_panes == "A4"
    assert ws1.auto_filter.ref is not None
    assert len(ws1.conditional_formatting) >= 1
    assert ws1.max_row == 6  # Title + spacer + header + 3 rows
    assert ws1.cell(row=4, column=3).value == "Arsenic"
    assert ws1.cell(row=4, column=4).value == pytest.approx(0.010)
    assert ws1.cell(row=5, column=3).value == "Lead"

    # Missing calculation values in Sheet 3 must remain None (never replaced with 0)
    ws3 = wb["Calculation Results"]
    lead_hq_rows = [
        r for r in range(4, ws3.max_row + 1)
        if ws3.cell(row=r, column=1).value == lead_res.assessment_id
        and ws3.cell(row=r, column=2).value == "Hazard Quotient (HQ)"
    ]
    assert len(lead_hq_rows) == 1
    assert ws3.cell(row=lead_hq_rows[0], column=5).value is None
    assert ws3.cell(row=lead_hq_rows[0], column=8).value == "Unavailable"

    # Sheet 4 Scientific References populated from traceable database
    ws4 = wb["Scientific References"]
    assert ws4.max_row >= 5

    # Sheet 5 Assessment History contains all 3 records
    ws5 = wb["Assessment History"]
    assert ws5.max_row == 6

    # 4. Empty history export produces clean 5-sheet workbook with headers and zero crash
    empty_xlsx = generate_excel_bytes([], all_history_results=[], ref_mgr=tmp_ref_mgr)
    wb_empty = openpyxl.load_workbook(BytesIO(empty_xlsx))
    assert len(wb_empty.sheetnames) == 5
    assert wb_empty["Assessment Summary"].max_row == 3


def test_streamlit_app_validation_custom_medium_and_persistence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    history_file = tmp_path / "app_history.json"
    refs_file = tmp_path / "app_refs.json"
    monkeypatch.setattr("src.storage.DEFAULT_HISTORY_PATH", history_file)
    monkeypatch.setattr("risk_engine.toxicity_database.DEFAULT_TOXICITY_DB_PATH", refs_file)
    monkeypatch.setattr("src.reference_data.DEFAULT_REFERENCE_PATH", refs_file)

    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"))
    at.run(timeout=25)
    assert not at.exception

    at.sidebar.radio[0].set_value("New Risk Assessment").run(timeout=25)
    conc_box = next(t for t in at.text_input if t.label.startswith("Measured Concentration"))
    conc_box.set_value("abc").run(timeout=25)
    calc_btn = next(b for b in at.button if b.label == "Calculate Risk")
    calc_btn.click().run(timeout=25)
    assert any("Contaminant name is required" in e.value for e in at.error)
    assert any("valid numerical value" in e.value for e in at.error)

    name_box = next(t for t in at.text_input if t.label.startswith("Contaminant Name"))
    name_box.set_value("Arsenic").run(timeout=25)
    conc_box = next(t for t in at.text_input if t.label.startswith("Measured Concentration"))
    conc_box.set_value("0.010").run(timeout=25)
    calc_btn = next(b for b in at.button if b.label == "Calculate Risk")
    calc_btn.click().run(timeout=25)

    assert not at.exception
    assert at.sidebar.radio[0].value == "Assessment Results"
    assert len(at.success) >= 1

    at2 = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"))
    at2.run(timeout=25)
    at2.sidebar.radio[0].set_value("Assessment History").run(timeout=25)
    assert not at2.exception
    assert "Arsenic" in at2.dataframe[0].value["Contaminant"].tolist()


def test_results_module_sections_charts_and_compatible_comparison(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    history_file = tmp_path / "res_history.json"
    refs_file = tmp_path / "res_refs.json"
    monkeypatch.setattr("src.storage.DEFAULT_HISTORY_PATH", history_file)
    monkeypatch.setattr("risk_engine.toxicity_database.DEFAULT_TOXICITY_DB_PATH", refs_file)
    monkeypatch.setattr("src.reference_data.DEFAULT_REFERENCE_PATH", refs_file)

    ref_mgr = ReferenceDataManager(path=refs_file)
    storage = AssessmentStorage(path=history_file)
    storage.ensure_sample_seeded(ref_mgr=ref_mgr)  # Lead in Groundwater (mg/L)
    arsenic_water = run_assessment(
        AssessmentInput("Arsenic", 0.010, "mg/L", "Drinking contaminated water", 1, "years", "Groundwater"),
        reference_manager=ref_mgr,
    )
    arsenic_soil = run_assessment(
        AssessmentInput("Arsenic", 30.0, "mg/kg", "Ingestion", 1, "years", "Soil"),
        reference_manager=ref_mgr,
    )
    storage.save(arsenic_water)
    storage.save(arsenic_soil)

    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"))
    at.run(timeout=45)
    at.sidebar.radio[0].set_value("Assessment Results").run(timeout=45)
    assert not at.exception

    # Verify 'View Calculation Details' expander and 'Understanding Your Assessment' section exist
    assert any(exp.label == "View Calculation Details" for exp in at.expander)
    all_markdown = "\n".join(m.value for m in at.markdown)
    assert "Understanding Your Assessment" in all_markdown
    assert "Not Calculated" in all_markdown or "Calculated" in all_markdown

    # Select Arsenic Water (mg/L) and compare with Arsenic Soil (mg/kg) -> incompatible unit warning shown
    res_select = next(s for s in at.selectbox if s.label == "Selected Assessment Record")
    res_select.set_value(arsenic_water.assessment_id).run(timeout=45)
    assert not at.exception

    comp_multi = next(m for m in at.multiselect if "compare" in m.label.lower())
    comp_multi.set_value([arsenic_soil.assessment_id]).run(timeout=45)
    assert not at.exception
    assert any("Incompatible Unit Guard" in w.value for w in at.warning)


def test_history_search_filters_comparison_delete_and_dashboard_sync(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    history_file = tmp_path / "hist_full.json"
    refs_file = tmp_path / "hist_refs.json"
    monkeypatch.setattr("src.storage.DEFAULT_HISTORY_PATH", history_file)
    monkeypatch.setattr("risk_engine.toxicity_database.DEFAULT_TOXICITY_DB_PATH", refs_file)
    monkeypatch.setattr("src.reference_data.DEFAULT_REFERENCE_PATH", refs_file)

    ref_mgr = ReferenceDataManager(path=refs_file)
    storage = AssessmentStorage(path=history_file)
    r_arsenic = storage.save(
        run_assessment(
            AssessmentInput("Arsenic", 0.010, "mg/L", "Drinking contaminated water", 30, "years", "Groundwater"),
            reference_manager=ref_mgr,
        )
    )
    r_mercury = storage.save(
        run_assessment(
            AssessmentInput("Mercury", 1.0, "µg/m³", "Inhalation", 1, "years", "Air"),
            reference_manager=ref_mgr,
        )
    )

    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"))
    at.run(timeout=25)
    assert not at.exception

    # Go to History and test search + pathway/medium/status filtering + Clear Filters
    at.sidebar.radio[0].set_value("Assessment History").run(timeout=25)
    assert not at.exception
    assert len(at.dataframe[0].value) == 2

    search_box = next(t for t in at.text_input if "Search" in t.label)
    search_box.set_value("Mercury").run(timeout=25)
    assert len(at.dataframe[0].value) == 1
    assert at.dataframe[0].value["Contaminant"].tolist() == ["Mercury"]

    clear_btn = next(b for b in at.button if b.label == "Clear Filters")
    clear_btn.click().run(timeout=25)
    assert len(at.dataframe[0].value) == 2

    # Verify Scientific Comparison Limitation warning when comparing Groundwater vs Air
    assert any("Scientific Comparison Limitation" in w.value for w in at.warning)

    # Confirm and delete Mercury; verify Arsenic remains and Dashboard reflects 1 total
    confirm_cb = next(c for c in at.checkbox if "Confirm delete" in c.label)
    target_sel = next(s for s in at.selectbox if s.label == "Select Assessment Record")
    target_sel.set_value(r_mercury.assessment_id).run(timeout=25)
    confirm_cb = next(c for c in at.checkbox if "Confirm delete" in c.label)
    confirm_cb.set_value(True).run(timeout=25)
    del_btn = next(b for b in at.button if b.label == "Delete Record")
    del_btn.click().run(timeout=25)
    assert not at.exception

    remaining = storage.load_all(use_cache=False)
    assert len(remaining) == 1
    assert remaining[0].assessment_id == r_arsenic.assessment_id

    at.sidebar.radio[0].set_value("Dashboard").run(timeout=45)
    assert not at.exception
    assert len(at.dataframe[0].value) == 1


def test_end_to_end_full_platform_workflow(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exercises Tests 1–13: UI input -> validation -> calculation -> storage -> restart -> Dashboard/History -> PDF/Excel -> delete."""
    history_file = tmp_path / "e2e_history.json"
    refs_file = tmp_path / "e2e_refs.json"
    monkeypatch.setattr("src.storage.DEFAULT_HISTORY_PATH", history_file)
    monkeypatch.setattr("risk_engine.toxicity_database.DEFAULT_TOXICITY_DB_PATH", refs_file)
    monkeypatch.setattr("src.reference_data.DEFAULT_REFERENCE_PATH", refs_file)

    # TEST 1 & 2: Open app, verify Dashboard sample shortcut, and test validation blocks invalid inputs
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"))
    at.run(timeout=45)
    assert not at.exception

    next(b for b in at.button if b.label == "Load Sample Demo in Form").click().run(timeout=45)
    assert at.sidebar.radio[0].value == "New Risk Assessment"
    assert next(t for t in at.text_input if t.label.startswith("Contaminant Name")).value == "Lead"
    next(b for b in at.button if b.label == "Clear Form").click().run(timeout=45)

    next(b for b in at.button if b.label == "Calculate Risk").click().run(timeout=45)
    assert any("Contaminant name is required" in e.value for e in at.error)
    assert not history_file.exists()

    # TEST 3 & 4: Enter valid Arsenic case, switch Receptor Profile to Child (15 kg), submit
    next(t for t in at.text_input if t.label.startswith("Contaminant Name")).set_value("Arsenic").run(timeout=45)
    next(t for t in at.text_input if t.label.startswith("Measured Concentration")).set_value("0.010").run(timeout=45)
    next(s for s in at.selectbox if s.label == "Exposure Pathway *").set_value("Drinking contaminated water").run(timeout=45)
    next(s for s in at.selectbox if s.label == "Receptor Profile").set_value("Child (Default)").run(timeout=45)
    bw_widget = next(n for n in at.number_input if n.label == "Body Weight (kg)")
    assert bw_widget.value == pytest.approx(15.0)

    next(b for b in at.button if b.label == "Calculate Risk").click().run(timeout=45)
    assert not at.exception
    assert at.sidebar.radio[0].value == "Assessment Results"
    assert len(at.success) >= 1

    # TEST 5, 6, 8, 9: Verify local persistence, PDF report, and Excel export match stored calculation
    storage = AssessmentStorage(path=history_file)
    saved_list = storage.load_all(use_cache=False)
    assert len(saved_list) == 1
    arsenic_rec = saved_list[0]
    assert arsenic_rec.inputs.contaminant_name == "Arsenic"
    assert arsenic_rec.indicators.exposure_parameters_detail["body_weight_kg"] == pytest.approx(15.0)
    assert storage.excel_path.exists()

    pdf_bytes = generate_pdf_bytes(arsenic_rec, all_history_results=saved_list)
    assert arsenic_rec.assessment_id in _extract_pdf_streams_text(pdf_bytes)

    xlsx_bytes = generate_excel_bytes([arsenic_rec], all_history_results=saved_list)
    wb = openpyxl.load_workbook(BytesIO(xlsx_bytes))
    assert wb["Assessment Summary"].cell(row=4, column=1).value == arsenic_rec.assessment_id

    # TEST 10: Simulate full app restart and verify record persists in History
    at2 = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"))
    at2.run(timeout=45)
    at2.sidebar.radio[0].set_value("Assessment History").run(timeout=45)
    assert not at2.exception
    assert arsenic_rec.assessment_id in at2.dataframe[0].value["Assessment ID"].tolist()

    # TEST 13: Submit a second case with insufficient scientific data
    at2.sidebar.radio[0].set_value("New Risk Assessment").run(timeout=45)
    next(t for t in at2.text_input if t.label.startswith("Contaminant Name")).set_value("Unknown Chemical E2E").run(timeout=45)
    next(t for t in at2.text_input if t.label.startswith("Measured Concentration")).set_value("2.5").run(timeout=45)
    next(s for s in at2.selectbox if s.label == "Measurement Unit *").set_value("mg/kg").run(timeout=45)
    next(s for s in at2.selectbox if s.label == "Exposure Pathway *").set_value("Ingestion").run(timeout=45)
    next(s for s in at2.selectbox if s.label == "Affected Medium *").set_value("Soil").run(timeout=45)
    next(b for b in at2.button if b.label == "Calculate Risk").click().run(timeout=45)
    assert not at2.exception
    assert at2.sidebar.radio[0].value == "Assessment Results"

    all_after = storage.load_all(use_cache=False)
    assert len(all_after) == 2
    unknown_rec = next(r for r in all_after if r.inputs.contaminant_name == "Unknown Chemical E2E")
    assert unknown_rec.risk_level == RISK_LEVEL_INSUFFICIENT
    assert unknown_rec.indicators.screening_hazard_quotient is None

    # TEST 11: Verify Dashboard reflects both stored assessments accurately
    at2.sidebar.radio[0].set_value("Dashboard").run(timeout=45)
    assert not at2.exception
    assert len(at2.dataframe[0].value) == 2

    # TEST 12: Delete Arsenic in History and verify Unknown Chemical E2E remains intact
    at2.sidebar.radio[0].set_value("Assessment History").run(timeout=45)
    next(s for s in at2.selectbox if s.label == "Select Assessment Record").set_value(arsenic_rec.assessment_id).run(timeout=45)
    next(c for c in at2.checkbox if "Confirm delete" in c.label).set_value(True).run(timeout=45)
    next(b for b in at2.button if b.label == "Delete Record").click().run(timeout=45)
    assert not at2.exception

    final_records = storage.load_all(use_cache=False)
    assert len(final_records) == 1
    assert final_records[0].assessment_id == unknown_rec.assessment_id

    # Verify stored historical references still render in PDF even if DB entry is removed
    ref_mgr = ReferenceDataManager(path=refs_file)
    ref_mgr.delete_custom("Arsenic")
    hist_pdf = generate_pdf_bytes(arsenic_rec, ref_mgr=ref_mgr)
    assert "US EPA" in _extract_pdf_streams_text(hist_pdf)


def test_extreme_boundaries_precision_and_reproducibility(
    tmp_path: Path, tmp_ref_mgr: ReferenceDataManager
) -> None:
    # Extremely low concentration preserves significant figures instead of rounding to 0.0
    tiny = run_assessment(
        AssessmentInput("Arsenic", 1e-12, "mg/L", "Drinking contaminated water", 1e-3, "days", "Groundwater"),
        reference_manager=tmp_ref_mgr,
    )
    assert tiny.indicators.estimated_daily_intake is not None and tiny.indicators.estimated_daily_intake > 0.0
    assert tiny.indicators.screening_hazard_quotient is not None and tiny.indicators.screening_hazard_quotient > 0.0
    assert tiny.indicators.ladd is not None and tiny.indicators.ladd > 0.0
    assert tiny.risk_level == RISK_LEVEL_LOW

    # High valid concentration stays finite; overflow (>1e12) is rejected cleanly
    huge = run_assessment(
        AssessmentInput("Arsenic", 1e9, "mg/L", "Drinking contaminated water", 100.0, "years", "Groundwater"),
        reference_manager=tmp_ref_mgr,
    )
    assert huge.risk_level == RISK_LEVEL_HIGH
    assert huge.indicators.screening_hazard_quotient is not None

    with pytest.raises(InputValidationError):
        run_assessment(
            AssessmentInput("Arsenic", 1e308, "mg/L", "Drinking contaminated water", 1.0, "years", "Groundwater"),
            reference_manager=tmp_ref_mgr,
        )

    # Reproducibility: identical inputs yield identical calculated outputs
    r_a = run_assessment(
        AssessmentInput("Benzene", 0.003, "mg/L", "Drinking contaminated water", 6, "months", "Surface water"),
        reference_manager=tmp_ref_mgr,
    )
    r_b = run_assessment(
        AssessmentInput("Benzene", 0.003, "mg/L", "Drinking contaminated water", 6, "months", "Surface water"),
        reference_manager=tmp_ref_mgr,
    )
    assert r_a.risk_level == r_b.risk_level
    assert r_a.indicators.screening_hazard_quotient == r_b.indicators.screening_hazard_quotient
    assert r_a.indicators.lifetime_cancer_risk == r_b.indicators.lifetime_cancer_risk

    # Bad timestamp in stored history does not crash Excel export or loading
    import json
    st = AssessmentStorage(path=tmp_path / "bad_ts.json")
    st.save(tiny)
    raw = json.loads((tmp_path / "bad_ts.json").read_text(encoding="utf-8"))
    raw[0]["timestamp"] = "not-a-valid-date"
    (tmp_path / "bad_ts.json").write_text(json.dumps(raw), encoding="utf-8")
    loaded = st.load_all(use_cache=False)
    assert len(loaded) == 1
    assert len(generate_excel_bytes(loaded)) > 1000


def test_security_formula_injection_duration_bound_and_pdf_winansi(
    tmp_ref_mgr: ReferenceDataManager,
) -> None:
    # H1: Excel formula injection payloads in notes/strings must be prefixed with apostrophe
    r_inj = run_assessment(
        AssessmentInput(
            contaminant_name="Arsenic",
            concentration=0.010,
            concentration_unit="mg/L",
            exposure_pathway="Drinking contaminated water",
            exposure_duration=1,
            duration_unit="years",
            affected_medium="Groundwater",
            notes='=HYPERLINK("http://example.com","click")',
        ),
        reference_manager=tmp_ref_mgr,
    )
    # Also test custom medium starting with '+' or '-'
    r_inj.inputs.notes = '=CMD|"/C calc"!A0'
    from src.reporting import _safe_excel_value
    assert _safe_excel_value('=CMD|"/C calc"!A0') == '\'=CMD|"/C calc"!A0'
    assert _safe_excel_value("+1+1") == "'+1+1"
    assert _safe_excel_value("-2+3") == "'-2+3"
    assert _safe_excel_value("@SUM(A1:A2)") == "'@SUM(A1:A2)"
    assert _safe_excel_value(0.015) == 0.015

    # M2: PDF normalizes >= for WinAnsi Helvetica (Chronic (>= 1 year))
    from src.pdf_report import _esc
    assert _esc("Chronic (≥ 1 year)") == "Chronic (&gt;= 1 year)"
    pdf_txt = _extract_pdf_streams_text(generate_pdf_bytes(r_inj, ref_mgr=tmp_ref_mgr))
    assert ">=" in pdf_txt
    assert "Chronic" in pdf_txt

    # H1 in generated Excel workbook: contaminant/medium starting with '+' or '-' is neutralized
    r_plus = run_assessment(
        AssessmentInput("+Fe3+Complex", 0.01, "mg/L", "Drinking contaminated water", 1, "years", "-Sediment", medium_category="Other"),
        reference_manager=tmp_ref_mgr,
    )
    wb_inj = openpyxl.load_workbook(BytesIO(generate_excel_bytes([r_plus], ref_mgr=tmp_ref_mgr)))
    assert wb_inj["Assessment Summary"].cell(row=4, column=3).value == "'+Fe3+Complex"
    assert wb_inj["Assessment Summary"].cell(row=4, column=9).value == "'-Sediment"

    # M3: Duration > 1e6 rejected cleanly while concentration up to 1e12 allowed
    dur_err = validate_raw_form_inputs("Arsenic", "0.010", "mg/L", "Drinking contaminated water", "2e6", "years", "Groundwater")
    assert not dur_err.is_valid and "exposure_duration" in dur_err.field_errors
