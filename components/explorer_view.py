"""Simple verified-claim browser plus Advanced/Developer registry explorer."""

from __future__ import annotations

from typing import Any

import streamlit as st

from components.result_view import render_verification_result
from services.claim_service import ClaimService, ValidationError
from services.genlayer_client import GenLayerServiceError

_SIMPLE_OUTCOME_FILTERS: dict[str, str | None] = {
    "All outcomes": None,
    "Supported (ACCEPTED)": "ACCEPTED",
    "Contradicted (REJECTED)": "REJECTED",
    "Unable to Confirm (INCONCLUSIVE)": "INCONCLUSIVE",
}

_SIMPLE_BADGES: dict[str, str] = {
    "ACCEPTED": "Supported",
    "REJECTED": "Contradicted",
    "INCONCLUSIVE": "Unable to Confirm",
    "PENDING": "Awaiting Check",
}


def _render_simple_explorer(
    service: ClaimService,
    claims_snapshot: list[dict[str, Any]],
    stats: dict[str, Any] | None,
    default_page_size: int,
) -> None:
    st.subheader("Explore Verified Claims")
    st.write("Browse statements already checked on Verity or search by topic.")

    total_claims = int(stats.get("total_claims", 0)) if stats else len(claims_snapshot)
    if total_claims == 0 and not claims_snapshot:
        st.info("No verified statements have been recorded yet. Check the first one in Verify a Claim!")
        return

    col_kw, col_filter = st.columns([2, 1])
    with col_kw:
        keyword = st.text_input(
            "Search by keyword",
            placeholder="e.g., IANA, bridge, audit, treasury...",
            key="simple_explorer_keyword",
        ).strip().lower()
    with col_filter:
        outcome_label = st.selectbox(
            "Outcome filter",
            options=list(_SIMPLE_OUTCOME_FILTERS.keys()),
            key="simple_explorer_outcome",
        )
    target_status = _SIMPLE_OUTCOME_FILTERS[outcome_label]

    loaded_claims = list(claims_snapshot)
    if total_claims > len(loaded_claims):
        if "simple_explorer_page" not in st.session_state:
            st.session_state["simple_explorer_page"] = 1
        page_size = max(1, min(default_page_size, 100))
        total_pages = max(1, (total_claims + page_size - 1) // page_size)
        curr_page = min(max(1, int(st.session_state["simple_explorer_page"])), total_pages)
        st.session_state["simple_explorer_page"] = curr_page

        p1, p2, p3 = st.columns([1, 2, 1])
        with p1:
            if st.button("Previous", disabled=curr_page <= 1, key="simple_prev_btn"):
                st.session_state["simple_explorer_page"] = curr_page - 1
                st.rerun()
        with p2:
            st.write(f"Page {curr_page} of {total_pages}")
        with p3:
            if st.button("Next", disabled=curr_page >= total_pages, key="simple_next_btn"):
                st.session_state["simple_explorer_page"] = curr_page + 1
                st.rerun()

        offset = max(0, total_claims - (curr_page * page_size))
        limit = min(page_size, total_claims - (curr_page - 1) * page_size)
        try:
            page_ids = service.list_claim_ids(offset=offset, limit=max(1, limit))
            loaded_claims = [service.get_claim(cid) for cid in reversed(page_ids)]
        except (ValidationError, GenLayerServiceError) as exc:
            st.error(f"Could not load additional claims: {exc}")

    filtered = [
        c
        for c in loaded_claims
        if (target_status is None or c.get("status") == target_status)
        and (
            not keyword
            or keyword in str(c.get("claim_text", "")).lower()
            or keyword in str(c.get("rationale", "")).lower()
        )
    ]

    if not filtered:
        st.info("No matching verified statements were found on this page.")
        return

    option_map: dict[str, dict[str, Any]] = {}
    for idx, item in enumerate(filtered, start=1):
        status_code = str(item.get("status", "UNKNOWN"))
        badge = _SIMPLE_BADGES.get(status_code, status_code)
        text = str(item.get("claim_text", ""))
        short = text if len(text) <= 95 else text[:92] + "..."
        label = f"{idx}. [{badge}] {short}"
        option_map[label] = item

    selected_label = st.selectbox(
        f"Select a statement ({len(filtered)} shown)",
        options=list(option_map.keys()),
        key="simple_explorer_select",
    )
    selected_claim = option_map[selected_label]
    if st.button("View Result", type="primary", key="simple_explorer_open_btn"):
        st.session_state["simple_selected_claim_id"] = selected_claim.get("claim_id", "")

    active_id = st.session_state.get("simple_selected_claim_id") or selected_claim.get("claim_id")
    active_claim = next((c for c in filtered if c.get("claim_id") == active_id), selected_claim)
    st.divider()
    render_verification_result(active_claim, advanced_mode=False)


def _render_advanced_explorer(
    service: ClaimService,
    stats: dict[str, Any] | None,
    default_page_size: int,
) -> None:
    st.subheader("Developer Claim Explorer & Registry Audit")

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
            assessments = service.get_claim_assessments(selected_id)
            if assessments and not claim.get("source_assessments"):
                claim["source_assessments"] = assessments
            render_verification_result(claim, advanced_mode=True)
        except (ValidationError, GenLayerServiceError) as exc:
            st.error(f"Unable to load claim `{selected_id}`: {exc}")

    if stats is not None:
        with st.expander("Registry Statistics (On-Chain State)"):
            st.json(stats)


def render_explorer_tab(
    service: ClaimService,
    claims_snapshot: list[dict[str, Any]],
    stats: dict[str, Any] | None,
    default_page_size: int = 10,
    *,
    advanced_mode: bool = False,
) -> None:
    """Render either the Simple Verified-Claims browser or the Advanced Developer explorer."""
    if advanced_mode:
        _render_advanced_explorer(service, stats, default_page_size)
    else:
        _render_simple_explorer(service, claims_snapshot, stats, default_page_size)
