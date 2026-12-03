"""Paginated Claim Explorer, ID/submitter search, detail view, and registry stats."""

from __future__ import annotations

from typing import Any

import streamlit as st

from components.result_view import render_verification_result
from services.claim_service import ClaimService, ValidationError
from services.genlayer_client import GenLayerServiceError


def render_explorer_tab(
    service: ClaimService,
    stats: dict[str, Any] | None,
    default_page_size: int = 10,
) -> None:
    """Render claim search, paginated registry listing, detail inspection, and stats."""
    st.subheader("Claim Explorer & Registry Audit")

    if "explorer_page" not in st.session_state:
        st.session_state["explorer_page"] = 1
    if "explorer_selected_claim_id" not in st.session_state:
        st.session_state["explorer_selected_claim_id"] = ""

    search_col, submitter_col = st.columns(2)
    with search_col:
        with st.form("search_claim_id_form"):
            claim_id_query = st.text_input(
                "Search by Claim ID",
                placeholder="ecr-000001-86f7647dc2",
                key="explorer_claim_id_query",
            )
            search_btn = st.form_submit_button("Lookup Claim ID")
        if search_btn:
            cleaned_id = claim_id_query.strip()
            if not cleaned_id:
                st.warning("Enter a Claim ID to search.")
            else:
                try:
                    if service.claim_exists(cleaned_id):
                        st.session_state["explorer_selected_claim_id"] = cleaned_id
                    else:
                        st.warning(f"Claim `{cleaned_id}` was not found on-chain.")
                except (ValidationError, GenLayerServiceError) as exc:
                    st.error(str(exc))

    with submitter_col:
        with st.form("search_submitter_form"):
            submitter_query = st.text_input(
                "Filter by Submitter Address",
                placeholder="0x...",
                key="explorer_submitter_query",
            )
            submitter_btn = st.form_submit_button("Find Submitter Claims")
        if submitter_btn:
            try:
                found_ids = service.get_claims_by_submitter(submitter_query)
                st.session_state["submitter_lookup_ids"] = found_ids
                if not found_ids:
                    st.info("No claims recorded for that submitter address.")
            except (ValidationError, GenLayerServiceError) as exc:
                st.error(str(exc))

    submitter_ids: list[str] = st.session_state.get("submitter_lookup_ids", [])
    if submitter_ids:
        picked_sub = st.selectbox(
            f"Claims submitted by queried address ({len(submitter_ids)})",
            options=submitter_ids,
            key="submitter_claims_select",
        )
        if picked_sub and st.button("Load submitter claim", key="load_submitter_claim_btn"):
            st.session_state["explorer_selected_claim_id"] = picked_sub

    st.divider()
    total_claims = int(stats.get("total_claims", 0)) if stats else 0

    col_ps, col_prev, col_info, col_next = st.columns([1.2, 1, 1.8, 1])
    with col_ps:
        page_size_options = [5, 10, 25, 50, 100]
        default_idx = page_size_options.index(default_page_size) if default_page_size in page_size_options else 1
        page_size = st.selectbox(
            "Page size",
            options=page_size_options,
            index=default_idx,
            key="explorer_page_size",
        )

    total_pages = max(1, (total_claims + page_size - 1) // page_size) if total_claims else 1
    current_page = min(max(1, int(st.session_state["explorer_page"])), total_pages)
    st.session_state["explorer_page"] = current_page

    with col_prev:
        if st.button("Previous", disabled=current_page <= 1, key="explorer_prev_btn"):
            st.session_state["explorer_page"] = current_page - 1
            st.rerun()
    with col_info:
        st.write(f"**Page {current_page} of {total_pages}** · Total claims: `{total_claims}`")
    with col_next:
        if st.button("Next", disabled=current_page >= total_pages, key="explorer_next_btn"):
            st.session_state["explorer_page"] = current_page + 1
            st.rerun()

    if total_claims > 0:
        offset = (current_page - 1) * page_size
        try:
            page_ids = service.list_claim_ids(offset=offset, limit=page_size)
        except (ValidationError, GenLayerServiceError) as exc:
            st.error(f"Could not list claim IDs: {exc}")
            page_ids = []

        if page_ids:
            selected_page_id = st.selectbox(
                "Registered claims on this page",
                options=page_ids,
                key="explorer_page_claim_select",
            )
            if selected_page_id and st.button("Inspect Selected Claim", key="explorer_inspect_btn"):
                st.session_state["explorer_selected_claim_id"] = selected_page_id
    else:
        st.info("No claims are currently registered on this contract.")

    selected_id = str(st.session_state.get("explorer_selected_claim_id", "")).strip()
    if selected_id:
        st.divider()
        st.subheader(f"Claim Detail: {selected_id}")
        try:
            claim = service.get_claim(selected_id)
            # Also query dedicated assessments endpoint for API parity verification.
            assessments = service.get_claim_assessments(selected_id)
            if assessments and not claim.get("source_assessments"):
                claim["source_assessments"] = assessments
            render_verification_result(claim)
        except (ValidationError, GenLayerServiceError) as exc:
            st.error(f"Unable to load claim `{selected_id}`: {exc}")

    if stats is not None:
        with st.expander("Registry Statistics (On-Chain State)"):
            st.json(stats)
