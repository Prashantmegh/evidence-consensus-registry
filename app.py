"""Local Streamlit dashboard for the deployed Verity Protocol contract.

The signing key is read only from the server environment; it is never requested
in the browser or stored by the app.
"""
from __future__ import annotations

import os
from typing import Any

import streamlit as st
from genlayer_py import create_account, create_client, studionet

DEFAULT_CONTRACT = "0xdceB42C10642B8e6c2488Ff4F1CD1C3544Af78Cb"
NETWORK = studionet


@st.cache_resource
def get_client():
    private_key = os.getenv("GENLAYER_PRIVATE_KEY", "").strip()
    if not private_key:
        raise RuntimeError(
            "GENLAYER_PRIVATE_KEY is not set. Configure it in the terminal "
            "before starting the dashboard. Never paste it into the webpage."
        )
    account = create_account(private_key)
    return create_client(chain=NETWORK, account=account), account.address


def contract_address() -> str:
    return os.getenv("VERITY_CONTRACT_ADDRESS", DEFAULT_CONTRACT).strip()


def read_contract(client: Any, function: str, args: list[Any] | None = None):
    return client.read_contract(
        address=contract_address(), function_name=function, args=args or []
    )


def render_claim(claim: dict[str, Any]) -> None:
    status = str(claim.get("status", "UNKNOWN")).upper()
    if status == "ACCEPTED":
        st.success(f"Result: {status}")
    elif status == "REJECTED":
        st.error(f"Result: {status}")
    elif status == "INCONCLUSIVE":
        st.warning(f"Result: {status}")
    else:
        st.info(f"Status: {status}")

    left, right, third = st.columns(3)
    left.metric("Confidence", f"{claim.get('confidence_bps', 0) / 100:.2f}%")
    right.metric("Source agreement", f"{claim.get('source_agreement_bps', 0) / 100:.2f}%")
    third.metric("Available sources", claim.get("available_sources", 0))
    st.write("**Claim ID:**", claim.get("claim_id", ""))
    st.write("**Rationale:**", claim.get("rationale") or "No rationale returned.")
    st.write("**Contradictions detected:**", claim.get("contradictions_detected", False))
    assessments = claim.get("source_assessments", [])
    if assessments:
        st.subheader("Evidence assessment")
        st.dataframe(assessments, use_container_width=True, hide_index=True)
    with st.expander("Full on-chain record"):
        st.json(claim)


st.set_page_config(page_title="Verity Protocol", page_icon="🔎", layout="wide")
st.title("🔎 Verity Protocol")
st.caption("Evidence verification powered by GenLayer Intelligent Contracts")
st.markdown(
    f"[GitHub repository](https://github.com/Prashantmegh/verity-protocol) · "
    f"Studionet · Chain ID 61999 · Contract: "
    f"`{contract_address()}`"
)

try:
    client, wallet_address = get_client()
except Exception as exc:
    st.error(str(exc))
    st.info(
        "Windows PowerShell setup:\n\n"
        "`$env:GENLAYER_PRIVATE_KEY='0xYOUR_FUNDED_STUDIONET_KEY'`\n"
        "`pip install -r requirements-dashboard.txt`\n"
        "`streamlit run app.py`"
    )
    st.stop()

st.caption(f"Connected submitter: {wallet_address}")
if not contract_address().startswith("0x") or len(contract_address()) != 42:
    st.error("VERITY_CONTRACT_ADDRESS must be a valid 20-byte hex address.")
    st.stop()

tab_submit, tab_explore = st.tabs(["Submit a claim", "Explore claims"])

with tab_submit:
    st.subheader("What do you want to verify?")
    with st.form("claim_form"):
        claim_text = st.text_area(
            "Factual claim",
            placeholder="Write one clear, factual statement (10–2000 characters).",
            max_chars=2000,
            height=100,
        )
        evidence_text = st.text_area(
            "Evidence URLs (one URL per line, 1–10)",
            placeholder="https://official-source.example/page\nhttps://another-source.example/page",
            height=130,
        )
        criteria = st.text_area(
            "Evaluation criteria",
            placeholder="Explain what the sources must show for this claim to be accepted.",
            max_chars=2000,
            height=110,
        )
        submitted = st.form_submit_button("Verify evidence on GenLayer", type="primary")

    if submitted:
        urls = [line.strip() for line in evidence_text.splitlines() if line.strip()]
        if not 10 <= len(claim_text.strip()) <= 2000:
            st.error("Claim must contain 10–2000 characters.")
        elif not 10 <= len(criteria.strip()) <= 2000:
            st.error("Evaluation criteria must contain 10–2000 characters.")
        elif not 1 <= len(urls) <= 10:
            st.error("Provide between 1 and 10 evidence URLs.")
        else:
            try:
                with st.spinner("Checking for duplicates and submitting to GenLayer consensus…"):
                    existing = read_contract(
                        client,
                        "find_claim_by_fingerprint",
                        [claim_text, urls, criteria],
                    )
                    if existing:
                        st.warning(
                            f"This exact claim/evidence/criteria combination already "
                            f"exists as {existing}. Open it in the Explore claims tab."
                        )
                    else:
                        tx_hash = client.write_contract(
                            address=contract_address(),
                            function_name="submit_and_evaluate_claim",
                            args=[claim_text, urls, criteria],
                        )
                        st.write("**Transaction:**", tx_hash)
                        receipt = client.wait_for_transaction_receipt(
                            transaction_hash=tx_hash
                        )
                        st.write("**Consensus lifecycle:**", receipt.get("lifecycle", "unknown"))
                        claim_id = read_contract(
                            client,
                            "find_claim_by_fingerprint",
                            [claim_text, urls, criteria],
                        )
                        if claim_id:
                            result = read_contract(client, "get_claim", [claim_id])
                            render_claim(result)
                        else:
                            st.info(
                                "Transaction completed, but the claim ID was not found "
                                "in the immediate read-back. Check the transaction and retry reading."
                            )
            except Exception as exc:
                st.error(f"Verification failed: {exc}")
                st.caption(
                    "A failed consensus attempt may not persist a claim. Check the "
                    "transaction lifecycle and retry only after confirming its outcome."
                )

with tab_explore:
    st.subheader("Registry")
    col1, col2 = st.columns([1, 2])
    with col1:
        if st.button("Refresh registry", use_container_width=True):
            st.cache_data.clear()
    try:
        stats = read_contract(client, "get_registry_stats")
        st.json(stats)
        total = int(stats.get("total_claims", 0))
        if total:
            ids = read_contract(client, "list_claim_ids", [0, min(total, 100)])
            selected_id = st.selectbox("Select a claim", ids)
            if selected_id and st.button("Load claim"):
                claim = read_contract(client, "get_claim", [selected_id])
                render_claim(claim)
        else:
            st.info("No claims are registered yet.")
    except Exception as exc:
        st.error(f"Could not load registry: {exc}")

st.divider()
st.caption(
    "Verity reports evidence assessments, not absolute truth. Review source findings "
    "and rationale. A result can be INCONCLUSIVE when evidence is weak, unavailable, "
    "contradictory, or validators do not reach consensus."
)
