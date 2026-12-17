# Calculation Methodology & Scientific Reference Guide

This document describes every mathematical equation, default assumption, toxicity reference rule, and screening threshold implemented in `E:\EVS\risk_engine\`.

---

## 1. Unit & Duration Normalization (`risk_engine/unit_conversion.py`)

- **Concentration Normalization (Strict Intra-Phase Only):**
  - Aqueous: `1 µg/L = 0.001 mg/L` → base unit `mg/L` (`Groundwater`, `Surface water`)
  - Solid / Food: `1 µg/kg = 0.001 mg/kg` → base unit `mg/kg` (`Soil`, `Food`)
  - Air: `1 µg/m³ = 0.001 mg/m³` → base unit `mg/m³` (`Air`)
  - **Cross-Phase Guard:** Conversions between aqueous, solid, and air concentrations are rejected because they require density, moisture, or transfer factors.
- **Exposure Duration Normalization:**
  - `days`: `duration × 1.0`
  - `months`: `duration × 30.4375`
  - `years`: `duration × 365.25`
  - `ED_years = duration_days / 365.25`
  - Duration Windows: `Acute (< 14 days)`, `Subchronic (14–364 days)`, `Chronic (≥ 1 year)`.

---

## 2. Pathway-Specific Exposure Equations (`risk_engine/exposure_calculations.py`)

### A. Ingestion (`Drinking contaminated water`, `Ingestion`, `Consumption of contaminated food`)
- **Non-Cancer Chronic Daily Intake / Average Daily Dose (`CDI / ADD`, `mg/kg-day`):**
  $$\text{CDI / ADD} = \frac{C \times \text{IR} \times \text{EF} \times \text{ED}}{\text{BW} \times \text{AT}_{\text{nc}}}$$
  where $\text{AT}_{\text{nc}} = \text{ED} \times 365\text{ days}$.
- **Lifetime Average Daily Dose (`LADD`, `mg/kg-day`):**
  $$\text{LADD} = \frac{C \times \text{IR} \times \text{EF} \times \text{ED}}{\text{BW} \times \text{AT}_{\text{c}}}$$
  where $\text{AT}_{\text{c}} = \text{LT} \times 365\text{ days}$ (default $\text{LT} = 70\text{ years} = 25,550\text{ days}$).

| Parameter | Adult Default | Child Default | Citation |
| --- | --- | --- | --- |
| Body Weight (`BW`) | `70 kg` | `15 kg` | US EPA RAGS / EFH |
| Drinking Water Intake (`IR`) | `2.0 L/day` | `1.0 L/day` | US EPA / WHO |
| Incidental Water Intake (`IR`) | `0.05 L/day` | `0.025 L/day` | Illustrative screening default |
| Incidental Soil Intake (`IR`) | `100 mg/day` (`0.0001 kg/day`) | `200 mg/day` (`0.0002 kg/day`) | US EPA RAGS |
| Staple Food Intake (`IR`) | `0.2 kg/day` | `0.1 kg/day` | Illustrative screening default |
| Exposure Frequency (`EF`) | `365 d/yr` (drinking); `350 d/yr` (residential) | Same | US EPA Residential RME |

### B. Inhalation (`Air`, US EPA RAGS Part F)
- **Non-Cancer Exposure Concentration (`EC_nc`, `mg/m³`):**
  $$\text{EC}_{\text{nc}} = \frac{C_{\text{air}} \times \text{ET} \times \text{EF} \times \text{ED}}{\text{ED} \times 365 \times 24}$$
  (Default `ET = 24 hours/day`, `EF = 350 days/year`).
- **Lifetime Exposure Concentration (`EC_lifetime`, `mg/m³`):**
  $$\text{EC}_{\text{lifetime}} = \frac{C_{\text{air}} \times \text{ET} \times \text{EF} \times \text{ED}}{\text{LT} \times 365 \times 24}$$

### C. Dermal Contact (US EPA RAGS Part E)
- **Soil Dermal Absorbed Dose (`DAD_soil`, `mg/kg-day`):**
  $$\text{DAD}_{\text{soil}} = \frac{C_{\text{soil}} \times 10^{-6} \times \text{SA} \times \text{AF} \times \text{ABS}_d \times \text{EF} \times \text{ED}}{\text{BW} \times \text{AT}}$$
  (Adult defaults: `SA = 5,700 cm²`, `AF = 0.07 mg/cm²`; Child defaults: `SA = 2,800 cm²`, `AF = 0.2 mg/cm²`).
- **Water Dermal Absorbed Dose (`DAD_water`, `mg/kg-day`):**
  $$\text{DA}_{\text{event}} = K_p \times C_{\text{water}} \times 10^{-3} \times t_{\text{event}}$$
  $$\text{DAD}_{\text{water}} = \frac{\text{DA}_{\text{event}} \times \text{EV} \times \text{SA} \times \text{EF} \times \text{ED}}{\text{BW} \times \text{AT}}$$
  (Adult defaults: `SA = 18,000 cm²`, `t_event = 0.58 hr/event`, `EV = 1/day`).
- **Route-Adjusted Dermal Toxicity:** $\text{RfD}_{\text{dermal}} = \text{RfD}_{\text{oral}} \times \text{GIABS}$ and $\text{CSF}_{\text{dermal}} = \text{CSF}_{\text{oral}} / \text{GIABS}$. If $\text{ABS}_d$, $K_p$, or $\text{GIABS}$ is unavailable, dermal HQ/CR is **not** calculated and `Insufficient Scientific Data` is returned.

---

## 3. Risk Metrics (`risk_engine/risk_calculations.py`)

- **Hazard Quotient (`HQ`):** $\text{HQ} = \text{ADD} / \text{RfD}$ (oral/dermal) or $\text{EC}_{\text{nc}} / \text{RfC}$ (inhalation).
  - $\text{HQ} \le 1$: Estimated exposure does not exceed the selected reference value under stated assumptions (not proof of complete safety; not a probability of illness).
  - $\text{HQ} > 1$: Estimated exposure exceeds the reference value and warrants further evaluation.
- **Hazard Index (`HI`):** $\text{HI} = \sum \text{HQ}_i$, summed **only** across assessments sharing an identical documented `target_endpoint`.
- **Lifetime Cancer Risk (`ILCR`):** $\text{ILCR} = \text{LADD} \times \text{CSF}$ (oral/dermal) or $\text{EC}_{\text{lifetime}}(\mu\text{g/m}^3) \times \text{IUR}$ (inhalation), evaluated against the US EPA Superfund target risk range (`1.0E-6` to `1.0E-4`).

---

## 4. Built-In Traceable Reference Database (`risk_engine/toxicity_database.py`)

| Contaminant | Water Benchmark | Oral RfD | Oral CSF | Inhalation RfC | Inhalation IUR |
| --- | --- | --- | --- | --- | --- |
| **Lead** | `0.010 mg/L` (WHO 2022; EPA AL `0.015`) | *None established (IRIS)* | *None* | *None* | *None* |
| **Arsenic** | `0.010 mg/L` (WHO/EPA) | `3.0E-4 mg/kg-d` (IRIS 1993) | `1.5 (mg/kg-d)^-1` (IRIS 1995) | *None* | `4.3E-3 (µg/m³)^-1` (IRIS 1995) |
| **Mercury** | `0.006 mg/L` (WHO 2022) | `3.0E-4` water/soil; `1.0E-4` food MeHg (IRIS) | *None* | `3.0E-4 mg/m³` (IRIS 1995) | *None* |
| **Benzene** | `0.005 mg/L` (EPA MCL) | `4.0E-3 mg/kg-d` (IRIS 2003) | `0.055 (mg/kg-d)^-1` (IRIS 2000) | `0.03 mg/m³` (IRIS 2003) | `7.8E-6 (µg/m³)^-1` (IRIS 2000) |
| **Cadmium** | `0.003 mg/L` (WHO 2022) | `5.0E-4` water; `1.0E-3` food (IRIS 1989) | *None* | `1.0E-5 mg/m³` (ATSDR 2012 MRL) | `1.8E-3 (µg/m³)^-1` (IRIS 1987) |
| **Chromium (VI)** | `0.05 mg/L` (WHO 2022 total) | `3.0E-3 mg/kg-d` (IRIS 1998) | *None* | `1.0E-4 mg/m³` (IRIS 1998) | `1.2E-2 (µg/m³)^-1` (IRIS 1998) |

---

## 5. Screening Status Classification (`risk_engine/risk_interpretation.py`)

1. **`Insufficient Scientific Data`**: Returned whenever no validated `RfD`/`RfC`/`CSF`/`IUR` or required dermal factor is available (including **Lead**).
2. **`Preliminary Screening Concern: High`**: $\text{HQ} > 1.0$ or $\text{ILCR} > 1.0\times 10^{-4}$.
3. **`Preliminary Screening Concern: Moderate`**: $0.5 < \text{HQ} \le 1.0$ or $1.0\times 10^{-6} \le \text{ILCR} \le 1.0\times 10^{-4}$.
4. **`Further Investigation Required`**: $\text{HQ} \le 0.5$ while concentration meets or exceeds a published medium benchmark ($\text{Ratio} \ge 1.0$).
5. **`Preliminary Screening Concern: Low`**: $\text{HQ} \le 0.5$, $\text{ILCR} < 1.0\times 10^{-6}$ (if applicable), and medium ratio $< 1.0$.
