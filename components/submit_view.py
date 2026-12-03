"""Claim submission form with validation, duplicate protection, and consensus status."""

from __future__ import annotations

import streamlit as st

from components.result_view import render_verification_result
from config import MAX_CLAIM_LEN, MAX_CRITERIA_LEN
from services.claim_service import (
    ClaimService,
    ConnectionStatus,
    InsufficientBalanceError,
    RegistryPausedError,
    SubmissionResult,
    ValidationError,
    parse_evidence_urls_text,
    validate_claim_submission,
)
from services.genlayer_client import (
    GenLayerServiceError,
    RPCConnectionError,
    SigningDisabledError,
    TransactionTimeoutError,
)


def _render_submission_outcome(result: SubmissionResult) -> None:
    """Render transaction hash, consensus lifecycle, Claim ID, and full result."""
    if result.tx_hash:
        st.write("**Transaction Hash:**", f"`{result.tx_hash}`")
    if result.lifecycle:
        state = result.lifecycle.get("state", "unknown")
        outcome = result.lifecycle.get("outcome", "unknown")
        st.write("**Transaction Lifecycle:**", f"`{state}` / `{outcome}`")
    if result.claim_id:
        st.write("**Claim ID:**", f"`{result.claim_id}`")
    st.caption(f"Content Fingerprint: `{result.content_fingerprint}`")

    if result.outcome == "DUPLICATE":
        st.warning(result.message)
    elif result.outcome == "CONSENSUS_FAILED":
        st.error(result.message)
    else:
        st.success(result.message)

    if result.claim_record is not None:
        st.divider()
        render_verification_result(result.claim_record)


def render_submit_tab(service: ClaimService, status: ConnectionStatus) -> None:
    """Render the Claim Submission tab and orchestrate validated writes."""
    st.subheader("Submit & Evaluate a Factual Claim")
    st.caption(
        "Submits `submit_and_evaluate_claim(claim_text, evidence_urls, evaluation_criteria)` "
        "using the server-configured GenLayer account."
    )

    if not status.connected:
        st.error(
            "Unable to verify live connection to the GenLayer RPC. "
            "Check network status before submitting a transaction."
        )
    elif status.paused:
        st.error("The on-chain EvidenceConsensusRegistry is currently paused by its owner.")
    elif not status.signing_enabled:
        st.info(
            "Dashboard is running in **Read-Only Mode**. Set `GENLAYER_PRIVATE_KEY` "
            "in the server terminal environment (and keep localhost binding or dashboard "
            "auth enabled) to submit live claims."
        )
    elif status.fee_policy_enabled and (status.wallet_balance_wei or 0) == 0:
        st.warning(
            f"Wallet `{status.wallet_address}` reports 0 GEN balance while network fee policy "
            "is enabled. Fund the account before submitting transactions."
        )

    if "submitted_fingerprints" not in st.session_state:
        st.session_state["submitted_fingerprints"] = set()

    with st.form("submit_claim_form", clear_on_submit=False):
        claim_text = st.text_area(
            "Factual claim (10–2000 characters)",
            placeholder=(
                "Example: IANA maintains example.org specifically for illustrative documentation examples."
            ),
            max_chars=MAX_CLAIM_LEN,
            height=100,
            key="submit_claim_text",
        )
        evidence_raw = st.text_area(
            "Evidence URLs (1–10 public URLs, one per line)",
            placeholder="https://example.org/\nhttps://www.iana.org/domains/reserved",
            height=130,
            key="submit_evidence_urls",
        )
        criteria = st.text_area(
            "Evaluation criteria (10–2000 characters)",
            placeholder=(
                "Explain exactly what the retrieved sources must confirm to ACCEPT or REJECT the claim."
            ),
            max_chars=MAX_CRITERIA_LEN,
            height=110,
            key="submit_evaluation_criteria",
        )
        col_check, col_submit = st.columns([1, 2])
        with col_check:
            check_dup = st.form_submit_button("Check Duplicate Fingerprint")
        with col_submit:
            submit_disabled = (not status.connected) or status.paused or (not status.signing_enabled)
            submit_clicked = st.form_submit_button(
                "Submit & Evaluate Claim",
                type="primary",
                disabled=submit_disabled,
            )

    if check_dup:
        try:
            urls = parse_evidence_urls_text(evidence_raw)
            validated = validate_claim_submission(
                claim_text,
                urls,
                criteria,
                require_https=status.require_https,
            )
            st.caption(f"Computed SHA-256 fingerprint: `{validated.content_fingerprint}`")
            existing_id = service.find_claim_by_fingerprint(
                validated.claim_text,
                validated.evidence_urls,
                validated.evaluation_criteria,
                require_https=status.require_https,
            )
            if existing_id:
                st.warning(f"Duplicate detected on-chain: existing Claim ID `{existing_id}`.")
                st.session_state["last_submission_result"] = SubmissionResult(
                    outcome="DUPLICATE",
                    claim_id=existing_id,
                    content_fingerprint=validated.content_fingerprint,
                    tx_hash="",
                    lifecycle={},
                    claim_record=service.get_claim(existing_id),
                    message=f"Claim already registered on-chain as {existing_id}.",
                )
            else:
                st.success("Validation passed and no existing claim matches this fingerprint.")
        except (ValidationError, GenLayerServiceError) as exc:
            st.error(str(exc))

    if submit_clicked:
        try:
            urls = parse_evidence_urls_text(evidence_raw)
            validated = validate_claim_submission(
                claim_text,
                urls,
                criteria,
                require_https=status.require_https,
            )
            submitted_fps: set[str] = st.session_state["submitted_fingerprints"]
            if validated.content_fingerprint in submitted_fps:
                st.warning(
                    "This exact submission was already initiated in this browser session. "
                    "Refresh or use Claim Explorer before re-submitting."
                )
            else:
                with st.spinner("Validating inputs, checking duplicates, and awaiting GenLayer consensus..."):
                    submitted_fps.add(validated.content_fingerprint)
                    result = service.submit_and_evaluate_claim(
                        validated.claim_text,
                        validated.evidence_urls,
                        validated.evaluation_criteria,
                    )
                    if result.outcome == "CONSENSUS_FAILED":
                        submitted_fps.discard(validated.content_fingerprint)
                    elif result.outcome == "SUBMITTED":
                        st.cache_data.clear()
                    st.session_state["last_submission_result"] = result
        except ValidationError as exc:
            st.error(f"Input validation failed: {exc}")
        except (RegistryPausedError, InsufficientBalanceError, SigningDisabledError) as exc:
            st.error(str(exc))
        except TransactionTimeoutError as exc:
            st.warning(f"{exc} Check the Claim Explorer shortly to verify final status.")
        except RPCConnectionError as exc:
            st.error(f"RPC failure during submission: {exc}")
        except Exception as exc:
            st.error(f"Unexpected submission error: {exc}")

    last_result: SubmissionResult | None = st.session_state.get("last_submission_result")
    if last_result is not None:
        st.divider()
        st.subheader("Latest Submission Result")
        _render_submission_outcome(last_result)
