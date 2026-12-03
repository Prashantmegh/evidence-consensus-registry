"""Header branding, Simple/Advanced mode switch, KPI summary, and Recent Activity."""

from __future__ import annotations

from typing import Any

import streamlit as st

from components.result_view import render_verification_result
from config import GITHUB_REPO_URL
from services.claim_service import ConnectionStatus

_SIMPLE_STATUS_LABELS: dict[str, str] = {
    "ACCEPTED": "Supported",
    "REJECTED": "Contradicted",
    "INCONCLUSIVE": "Unable to Confirm",
    "PENDING": "Awaiting Check",
}


def _format_balance_gen(balance_wei: int | None) -> str:
    if balance_wei is None:
        return "N/A"
    return f"{balance_wei / 10**18:.4f} GEN"


def render_header_and_metrics(
    status: ConnectionStatus,
    stats: dict[str, Any] | None,
) -> bool:
    """Render top branding, Simple/Advanced toggle, health indicators, and KPI metrics."""
    col_title, col_mode, col_refresh = st.columns([4, 2, 1])
    with col_title:
        st.title("Verity Protocol")
        st.caption(
            "Check whether public web sources support a factual statement, reviewed "
            "independently by multiple validators on GenLayer."
        )
    with col_mode:
        advanced_mode = st.toggle(
            "Advanced / Developer Mode",
            value=False,
            key="verity_advanced_mode",
            help="Show Claim IDs, registry statistics, criteria overrides, and raw on-chain metadata.",
        )
    with col_refresh:
        if st.button("Refresh", key="refresh_dashboard_btn"):
            st.cache_data.clear()
            st.rerun()

    if advanced_mode:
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
    else:
        b1, b2 = st.columns(2)
        with b1:
            if status.connected:
                st.success("Connected to Verity Network (Live Verification Registry)")
            else:
                st.error("Network temporarily unreachable — please try Refresh in a moment.")
        with b2:
            if status.signing_enabled:
                st.info("Live Verification Submissions Enabled (Server Wallet Active)")
            else:
                st.info("Read-Only Browsing Mode — Browse and inspect verified claims freely.")

    if stats is None:
        return advanced_mode

    st.divider()
    if advanced_mode:
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Total Claims", stats.get("total_claims", 0))
        m2.metric("Accepted", stats.get("accepted_claims", 0))
        m3.metric("Rejected", stats.get("rejected_claims", 0))
        m4.metric("Inconclusive", stats.get("inconclusive_claims", 0))
        m5.metric("Pending", stats.get("pending_claims", 0))
    else:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total Checked", stats.get("total_claims", 0))
        m2.metric("Supported", stats.get("accepted_claims", 0))
        m3.metric("Contradicted", stats.get("rejected_claims", 0))
        m4.metric("Unable to Confirm", stats.get("inconclusive_claims", 0))

    return advanced_mode


def render_recent_activity(
    claims: list[dict[str, Any]],
    *,
    advanced_mode: bool = False,
) -> None:
    """Render recent verification records tailored for either Simple or Advanced mode."""
    st.subheader("Recent Activity")
    if not claims:
        st.info("No recent claim checks were found yet.")
        return

    rows = []
    label_to_claim: dict[str, dict[str, Any]] = {}
    for idx, item in enumerate(claims, start=1):
        claim_text = str(item.get("claim_text", ""))
        preview = claim_text if len(claim_text) <= 85 else claim_text[:82] + "..."
        raw_status = str(item.get("status", "UNKNOWN"))
        display_status = raw_status if advanced_mode else _SIMPLE_STATUS_LABELS.get(raw_status, raw_status)
        if advanced_mode:
            rows.append(
                {
                    "Claim ID": item.get("claim_id", ""),
                    "Status": raw_status,
                    "Confidence %": item.get("confidence_pct", 0.0),
                    "Agreement %": item.get("source_agreement_pct", 0.0),
                    "Contradictions": "Yes" if item.get("contradictions_detected") else "No",
                    "Injection Flags": item.get("injection_flagged_count", 0),
                    "Evaluated At": item.get("evaluated_at") or item.get("submitted_at") or "",
                    "Statement": preview,
                }
            )
            label = f"{item.get('claim_id', '')} — {preview}"
        else:
            rows.append(
                {
                    "Statement": preview,
                    "Result": display_status,
                    "Confidence %": f"{item.get('confidence_pct', 0.0):.0f}%",
                    "Checked At": (item.get("evaluated_at") or item.get("submitted_at") or "")[:10],
                }
            )
            label = f"#{idx} [{display_status}] {preview}"
        label_to_claim[label] = item

    st.dataframe(rows, hide_index=True)

    selected_label = st.selectbox(
        "Choose a recent statement to view its full explanation",
        options=list(label_to_claim.keys()),
        key="recent_activity_selector",
    )
    chosen = label_to_claim.get(selected_label)
    if chosen and st.button("View Result Details", key="open_recent_detail_btn"):
        st.session_state["recent_detail_open"] = chosen.get("claim_id", "")
        st.session_state["explorer_selected_claim_id"] = chosen.get("claim_id", "")
    if chosen and st.session_state.get("recent_detail_open") == chosen.get("claim_id", ""):
        st.divider()
        render_verification_result(chosen, advanced_mode=advanced_mode)
