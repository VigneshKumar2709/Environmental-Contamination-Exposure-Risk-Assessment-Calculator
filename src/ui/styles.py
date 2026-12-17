"""Minimalistic, engineering-grade CSS theme and UI helper components."""

from __future__ import annotations

import html
from typing import Optional

import streamlit as st

from src.models import (
    RISK_LEVEL_HIGH,
    RISK_LEVEL_INSUFFICIENT,
    RISK_LEVEL_INVESTIGATION,
    RISK_LEVEL_LOW,
    RISK_LEVEL_MODERATE,
    AssessmentResult,
)


def format_assessment_option(res: AssessmentResult) -> str:
    """Format a saved assessment concisely for selectbox/multiselect widgets."""
    demo_tag = " [Illustrative Demo]" if res.inputs.is_sample_demo else ""
    return (
        f"{res.assessment_id} | {res.inputs.contaminant_name} "
        f"({res.inputs.concentration:g} {res.inputs.concentration_unit}) — "
        f"{res.risk_level}{demo_tag}"
    )


def format_timestamp_utc(timestamp_iso: str) -> str:
    """Format an ISO-8601 UTC timestamp for display tables and cards."""
    return timestamp_iso.replace("T", " ").replace("+00:00", " UTC")

PRIMARY_DARK_BLUE = "#0F2942"
ACCENT_TEAL = "#0D9488"
BG_LIGHT = "#F8FAFC"
CARD_BG = "#FFFFFF"
BORDER_COLOR = "#E2E8F0"
TEXT_PRIMARY = "#0F172A"
TEXT_MUTED = "#475569"

RISK_STYLE_MAP: dict[str, dict[str, str]] = {
    RISK_LEVEL_LOW: {
        "bg": "#DCFCE7",
        "border": "#16A34A",
        "text": "#14532D",
        "badge": "#15803D",
        "short": "LOW RISK",
    },
    RISK_LEVEL_MODERATE: {
        "bg": "#FEF9C3",
        "border": "#CA8A04",
        "text": "#713F12",
        "badge": "#B45309",
        "short": "MODERATE RISK",
    },
    RISK_LEVEL_HIGH: {
        "bg": "#FEE2E2",
        "border": "#DC2626",
        "text": "#7F1D1D",
        "badge": "#B91C1C",
        "short": "HIGH RISK",
    },
    RISK_LEVEL_INSUFFICIENT: {
        "bg": "#F1F5F9",
        "border": "#64748B",
        "text": "#334155",
        "badge": "#475569",
        "short": "INSUFFICIENT DATA",
    },
    RISK_LEVEL_INVESTIGATION: {
        "bg": "#E0F2FE",
        "border": "#0284C7",
        "text": "#0C4A6E",
        "badge": "#0369A1",
        "short": "INVESTIGATION",
    },
}


def inject_custom_css() -> None:
    """Apply clean academic/engineering styling to Streamlit components."""
    st.markdown(
        f"""
        <style>
            .stApp {{
                background-color: {BG_LIGHT};
                color: {TEXT_PRIMARY};
            }}
            .main .block-container {{
                padding-top: 1.5rem;
                padding-bottom: 2.2rem;
                max-width: 1220px;
            }}
            /* Sidebar theme & active navigation highlight */
            section[data-testid="stSidebar"] {{
                background-color: {PRIMARY_DARK_BLUE};
                border-right: 1px solid #0B1F33;
            }}
            section[data-testid="stSidebar"] h1,
            section[data-testid="stSidebar"] h2,
            section[data-testid="stSidebar"] h3,
            section[data-testid="stSidebar"] p,
            section[data-testid="stSidebar"] span,
            section[data-testid="stSidebar"] small {{
                color: #E2E8F0;
            }}
            section[data-testid="stSidebar"] hr {{
                border-color: rgba(255, 255, 255, 0.14);
                margin: 0.85rem 0;
            }}
            section[data-testid="stSidebar"] div[role="radiogroup"] {{
                gap: 0.3rem;
            }}
            section[data-testid="stSidebar"] div[role="radiogroup"] label {{
                padding: 0.52rem 0.75rem;
                border-radius: 8px;
                border-left: 3px solid transparent;
                transition: background-color 0.15s ease;
                margin-bottom: 0.1rem;
            }}
            section[data-testid="stSidebar"] div[role="radiogroup"] label:hover {{
                background-color: rgba(255, 255, 255, 0.08);
            }}
            section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {{
                background-color: rgba(13, 148, 136, 0.28);
                border-left: 4px solid #14B8A6;
            }}
            section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) p {{
                color: #FFFFFF !important;
                font-weight: 700 !important;
            }}
            /* Native Streamlit bordered containers styled as clean white cards */
            div[data-testid="stVerticalBlockBorderWrapper"] {{
                background-color: {CARD_BG};
                border: 1px solid {BORDER_COLOR} !important;
                border-radius: 10px !important;
                box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
            }}
            .era-header-bar {{
                background-color: {CARD_BG};
                border: 1px solid {BORDER_COLOR};
                border-left: 5px solid {ACCENT_TEAL};
                border-radius: 10px;
                padding: 1.05rem 1.35rem;
                margin-bottom: 1.1rem;
                box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
            }}
            .era-header-title {{
                margin: 0;
                font-size: 1.42rem;
                font-weight: 700;
                color: {PRIMARY_DARK_BLUE};
                line-height: 1.25;
            }}
            .era-header-subtitle {{
                margin: 0.28rem 0 0 0;
                font-size: 0.92rem;
                color: {TEXT_MUTED};
            }}
            .era-kpi-card {{
                background-color: {CARD_BG};
                border: 1px solid {BORDER_COLOR};
                border-radius: 10px;
                padding: 0.95rem 1.15rem;
                box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
                height: 100%;
            }}
            .era-kpi-label {{
                font-size: 0.78rem;
                font-weight: 700;
                text-transform: uppercase;
                letter-spacing: 0.05em;
                color: #64748B;
                margin-bottom: 0.35rem;
            }}
            .era-kpi-value {{
                font-size: 1.9rem;
                font-weight: 700;
                line-height: 1.1;
            }}
            .era-kpi-sub {{
                font-size: 0.78rem;
                color: #64748B;
                margin-top: 0.3rem;
            }}
            .era-section-heading {{
                font-size: 1.02rem;
                font-weight: 700;
                color: {PRIMARY_DARK_BLUE};
                border-bottom: 1px solid {BORDER_COLOR};
                padding-bottom: 0.45rem;
                margin-bottom: 0.75rem;
            }}
            .era-section-sub {{
                font-size: 0.84rem;
                color: {TEXT_MUTED};
                margin-top: -0.45rem;
                margin-bottom: 0.75rem;
            }}
            .era-workflow-box {{
                background-color: #F8FAFC;
                border: 1px solid {BORDER_COLOR};
                border-top: 4px solid {ACCENT_TEAL};
                border-radius: 8px;
                padding: 0.85rem 0.75rem;
                text-align: center;
                min-height: 118px;
            }}
            .era-workflow-step {{
                font-size: 0.72rem;
                font-weight: 700;
                color: {ACCENT_TEAL};
                text-transform: uppercase;
                letter-spacing: 0.05em;
            }}
            .era-workflow-name {{
                font-size: 0.94rem;
                font-weight: 700;
                color: {PRIMARY_DARK_BLUE};
                margin: 0.25rem 0;
            }}
            .era-workflow-desc {{
                font-size: 0.8rem;
                color: {TEXT_MUTED};
                line-height: 1.35;
            }}
            /* Prominent primary & secondary buttons */
            button[kind="primary"] {{
                background-color: {PRIMARY_DARK_BLUE} !important;
                border-color: {PRIMARY_DARK_BLUE} !important;
                border-radius: 8px !important;
                font-weight: 600 !important;
            }}
            button[kind="primary"]:hover {{
                background-color: {ACCENT_TEAL} !important;
                border-color: {ACCENT_TEAL} !important;
            }}
            button[kind="secondary"] {{
                border-radius: 8px !important;
                border-color: {BORDER_COLOR} !important;
                font-weight: 500 !important;
            }}
            /* Clean subtle input framing */
            div[data-baseweb="input"] > div,
            div[data-baseweb="select"] > div,
            textarea {{
                border-radius: 8px !important;
                border-color: {BORDER_COLOR} !important;
            }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(title: str, subtitle: str) -> None:
    """Render a consistent top header card for each module page."""
    st.markdown(
        f"""
        <div class="era-header-bar">
            <h1 class="era-header-title">{html.escape(title)}</h1>
            <p class="era-header-subtitle">{html.escape(subtitle)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_section_title(title: str, description: Optional[str] = None) -> None:
    """Render a clean card-internal section title and optional description."""
    st.markdown(
        f'<div class="era-section-heading">{html.escape(title)}</div>',
        unsafe_allow_html=True,
    )
    if description:
        st.markdown(
            f'<div class="era-section-sub">{html.escape(description)}</div>',
            unsafe_allow_html=True,
        )


def render_kpi_card(
    label: str,
    value: int | str,
    accent_color: str = PRIMARY_DARK_BLUE,
    subtitle: str = "",
) -> None:
    """Render a clean metric card with uniform height and top accent border."""
    sub_html = f'<div class="era-kpi-sub">{html.escape(subtitle)}</div>' if subtitle else ""
    st.markdown(
        f"""
        <div class="era-kpi-card" style="border-top: 4px solid {accent_color};">
            <div class="era-kpi-label">{html.escape(label)}</div>
            <div class="era-kpi-value" style="color: {accent_color};">{html.escape(str(value))}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_risk_banner(risk_level: str, risk_label: str) -> None:
    """Render a color-coded screening classification banner."""
    style = RISK_STYLE_MAP.get(risk_level, RISK_STYLE_MAP[RISK_LEVEL_INSUFFICIENT])
    st.markdown(
        f"""
        <div style="
            background-color: {style['bg']};
            border: 1px solid {style['border']};
            border-left: 6px solid {style['border']};
            border-radius: 10px;
            padding: 1rem 1.25rem;
            margin-bottom: 1rem;
        ">
            <div style="font-size: 0.78rem; font-weight: 700; color: {style['badge']};
                        text-transform: uppercase; letter-spacing: 0.05em;">
                Preliminary Screening Classification
            </div>
            <div style="font-size: 1.15rem; font-weight: 700; color: {style['text']}; margin-top: 0.2rem;">
                {html.escape(risk_label)}
            </div>
            <div style="font-size: 0.82rem; color: {style['text']}; margin-top: 0.35rem; opacity: 0.9;">
                Preliminary screening output only — not a medical diagnosis or regulatory compliance determination.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
