"""Main Streamlit entrypoint for the Environmental Contamination Exposure & Risk Assessment Calculator."""

from __future__ import annotations

import streamlit as st

from src.reference_data import ReferenceDataManager
from src.storage import AssessmentStorage
from src.ui.pages import (
    render_about_project,
    render_assessment_history,
    render_assessment_results,
    render_dashboard,
    render_new_assessment,
)
from src.ui.styles import inject_custom_css

NAV_PAGES = [
    "Dashboard",
    "New Risk Assessment",
    "Assessment Results",
    "Assessment History",
    "About the Project",
]


def _navigate(target_page: str) -> None:
    """Queue a navigation transition and rerun cleanly."""
    if target_page in NAV_PAGES:
        st.session_state["_pending_nav"] = target_page
        st.rerun()


def main() -> None:
    st.set_page_config(
        page_title="Environmental Contamination Exposure & Risk Assessment Calculator",
        page_icon="🌿",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_custom_css()

    # Handle programmatic navigation before rendering sidebar widget
    if "_pending_nav" in st.session_state:
        st.session_state["nav_page"] = st.session_state.pop("_pending_nav")
    elif "nav_page" not in st.session_state:
        st.session_state["nav_page"] = "Dashboard"

    try:
        ref_mgr = ReferenceDataManager()
        storage = AssessmentStorage()
    except Exception as exc:  # pragma: no cover - defensive startup guard
        st.error(f"Application initialization error: {exc}")
        return

    with st.sidebar:
        st.markdown("### Environmental Risk Monitor")
        st.caption("Exposure & Preliminary Screening Platform")
        st.divider()
        st.caption("NAVIGATION")
        selected_page = st.radio(
            "Navigation",
            options=NAV_PAGES,
            key="nav_page",
            label_visibility="collapsed",
        )
        st.divider()
        st.caption(
            "Academic demonstration tool. Screening outputs are not medical "
            "diagnoses or regulatory compliance determinations."
        )

    try:
        if selected_page == "Dashboard":
            render_dashboard(storage=storage, on_navigate=_navigate)
        elif selected_page == "New Risk Assessment":
            render_new_assessment(storage=storage, ref_mgr=ref_mgr, on_navigate=_navigate)
        elif selected_page == "Assessment Results":
            render_assessment_results(storage=storage, ref_mgr=ref_mgr, on_navigate=_navigate)
        elif selected_page == "Assessment History":
            render_assessment_history(storage=storage, on_navigate=_navigate)
        elif selected_page == "About the Project":
            render_about_project()
    except Exception as exc:  # pragma: no cover - defensive page-render guard
        st.error(f"An unexpected error occurred while rendering '{selected_page}': {exc}")


if __name__ == "__main__":
    main()
