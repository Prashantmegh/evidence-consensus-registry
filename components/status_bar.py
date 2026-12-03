"""Header branding, network/contract health bar, KPI metrics, and recent activity."""

from __future__ import annotations

from typing import Any

import streamlit as st

from components.result_view import render_verification_result
from config import GITHUB_REPO_URL
from services.claim_service import ConnectionStatus


def _format_balance_gen(balance_wei: int | None) -> str:
    if balance_wei is None:
        return "N/A"
    return f"{balance_wei / 10**18:.4f} GEN"


def render_header_and_metrics(
    status: ConnectionStatus,
    stats: dict[str, Any] | None,
) -> None:
    """Render top branding bar, live contract/wallet indicators, and registry metrics."""
    col_title, col_actions = st.columns([5, 1])
    with col_title:
        st.title("Verity Protocol")
        st.caption("Decentralized Evidence Verification Dashboard on GenLayer Intelligent Contracts")
    with col_actions:
        if st.button("Refresh data", key="refresh_dashboard_btn"):
            st.cache_data.clear()
            st.rerun()

    st.markdown(
        f"[GitHub Repository]({GITHUB_REPO_URL}) · "
        f"Network: `{status.network_name}` · "
        f"Chain ID: `{status.rpc_chain_id or status.expected_chain_id}` · "
        f"Contract: `{status.contract_address}`"
    )

    c_net, c_wallet, c_contract = st.columns(3)
    with c_net:
        if status.connected:
            fee_label = "Fees Enabled" if status.fee_policy_enabled else "No Fee Policy"
            st.success(f"RPC Connected ({fee_label})")
        else:
            st.error(f"RPC Disconnected: {status.error or 'Unavailable'}")

    with c_wallet:
        if status.signing_enabled and status.wallet_address:
            st.info(
                f"Signing Wallet: `{status.wallet_address}` · "
                f"Balance: `{_format_balance_gen(status.wallet_balance_wei)}`"
            )
        else:
            st.warning(
                "Read-Only Mode: Configure `GENLAYER_PRIVATE_KEY` in the server "
                "environment to enable claim submissions."
            )

    with c_contract:
        if status.connected:
            pause_text = "PAUSED" if status.paused else "Active"
            https_text = "HTTPS Only" if status.require_https else "HTTP/HTTPS"
            st.info(
                f"Registry: `{pause_text}` · `{https_text}` · "
                f"Max Attempts: `{status.max_evaluation_attempts}`"
            )
        else:
            st.warning("Contract telemetry unavailable")

    if stats is None:
        return

    st.divider()
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Total Claims", stats.get("total_claims", 0))
    m2.metric("Accepted", stats.get("accepted_claims", 0))
    m3.metric("Rejected", stats.get("rejected_claims", 0))
    m4.metric("Inconclusive", stats.get("inconclusive_claims", 0))
    m5.metric("Pending", stats.get("pending_claims", 0))


def render_recent_activity(claims: list[dict[str, Any]]) -> None:
    """Render recent on-chain verification records in reverse chronological order."""
    st.subheader("Recent Verification Activity")
    if not claims:
        st.info("No recent claim evaluations found on the registry.")
        return

    rows = []
    for item in claims:
        claim_text = str(item.get("claim_text", ""))
        preview = claim_text if len(claim_text) <= 90 else claim_text[:87] + "..."
        rows.append(
            {
                "Claim ID": item.get("claim_id", ""),
                "Status": item.get("status", "UNKNOWN"),
                "Confidence %": item.get("confidence_pct", 0.0),
                "Agreement %": item.get("source_agreement_pct", 0.0),
                "Contradictions": "Yes" if item.get("contradictions_detected") else "No",
                "Injection Flags": item.get("injection_flagged_count", 0),
                "Evaluated At": item.get("evaluated_at") or item.get("submitted_at") or "",
                "Claim": preview,
            }
        )
    st.dataframe(rows, hide_index=True)

    selected_id = st.selectbox(
        "Inspect recent claim details",
        options=[c["claim_id"] for c in claims],
        key="recent_activity_selector",
    )
    chosen = next((c for c in claims if c["claim_id"] == selected_id), None)
    if chosen:
        if st.button("Inspect Claim Details", key="open_recent_detail_btn"):
            st.session_state["explorer_selected_claim_id"] = selected_id
            st.session_state["recent_detail_open"] = selected_id
        if st.session_state.get("recent_detail_open") == selected_id:
            render_verification_result(chosen)
