"""Main Streamlit entrypoint for the Verity Protocol dashboard."""

from __future__ import annotations

import hmac
from typing import Any

import streamlit as st

from components import (
    render_explorer_tab,
    render_header_and_metrics,
    render_recent_activity,
    render_submit_tab,
)
from config import DashboardConfig, load_config
from services.claim_service import ClaimService, ConnectionStatus
from services.genlayer_client import GenLayerContractClient, GenLayerServiceError


@st.cache_resource
def _get_service(
    network_name: str,
    contract_address: str,
    rpc_url: str | None,
    has_key: bool,
) -> ClaimService:
    """Cache client wrapper keyed by non-sensitive connection parameters."""
    del network_name, contract_address, rpc_url, has_key
    cfg = load_config()
    client = GenLayerContractClient(cfg)
    return ClaimService(client)


def _enforce_dashboard_auth(cfg: DashboardConfig) -> bool:
    """Protect hosted deployments with a server-configured operator passcode (never a wallet key)."""
    if not cfg.requires_dashboard_auth:
        return True
    if st.session_state.get("verity_auth_ok"):
        return True

    st.title("Verity Protocol")
    st.info("This hosted dashboard requires a server-configured operator passcode.")
    with st.form("dashboard_auth_form"):
        entered = st.text_input(
            "Operator Access Token (server passcode, never a wallet private key)",
            type="password",
        )
        unlock = st.form_submit_button("Unlock Dashboard", type="primary")
    if unlock:
        if hmac.compare_digest(entered, cfg.dashboard_access_token):
            st.session_state["verity_auth_ok"] = True
            st.rerun()
        else:
            st.error("Invalid operator access token.")
    return False


@st.cache_data(ttl=20, show_spinner=False)
def _fetch_dashboard_snapshot(
    _service: ClaimService,
    recent_limit: int,
    cache_key: str,
) -> tuple[ConnectionStatus, dict[str, Any] | None, list[dict[str, Any]]]:
    del cache_key
    status = _service.get_connection_status()
    stats = _service.get_registry_stats() if status.connected else None
    recent_claims = _service.get_recent_activity(limit=recent_limit) if status.connected else []
    return status, stats, recent_claims


def main() -> None:
    st.set_page_config(
        page_title="Verity Protocol — Evidence Verification",
        layout="wide",
    )

    try:
        cfg = load_config()
    except ValueError as exc:
        st.error(f"Dashboard configuration error: {exc}")
        st.stop()
        return

    if not _enforce_dashboard_auth(cfg):
        st.stop()
        return

    if cfg.remote_signing_blocked:
        st.warning(
            "Server is configured for non-localhost access without `VERITY_DASHBOARD_ACCESS_TOKEN`. "
            "Public write submissions are blocked until authentication, HTTPS, and rate limiting are active."
        )

    try:
        service = _get_service(
            cfg.network_name,
            cfg.contract_address,
            cfg.rpc_url,
            cfg.has_signing_key,
        )
    except GenLayerServiceError as exc:
        st.error(f"Failed to initialize Verity network client: {exc}")
        st.stop()
        return

    status, stats, recent_claims = _fetch_dashboard_snapshot(
        service,
        cfg.recent_activity_limit,
        f"{cfg.network_name}:{cfg.contract_address}:{cfg.has_signing_key}",
    )

    advanced_mode = render_header_and_metrics(status, stats)

    tab_verify, tab_explore, tab_recent = st.tabs(
        ["Verify a Claim", "Explore Verified Claims", "Recent Activity"]
    )
    with tab_verify:
        render_submit_tab(service, status, advanced_mode=advanced_mode)
    with tab_explore:
        render_explorer_tab(
            service,
            recent_claims,
            stats,
            default_page_size=cfg.page_size,
            advanced_mode=advanced_mode,
        )
    with tab_recent:
        render_recent_activity(recent_claims, advanced_mode=advanced_mode)

    st.divider()
    st.caption(
        "Verity Protocol presents multi-validator assessments of linked public sources, not guaranteed "
        "truth. Signing keys stay strictly on the server and are never requested in the browser."
    )


if __name__ == "__main__":
    main()
