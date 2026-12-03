"""Guided claim verification flow (Simple mode) with optional developer controls."""

from __future__ import annotations

import streamlit as st

from components.result_view import render_verification_result
from config import MAX_CLAIM_LEN, MAX_CRITERIA_LEN
from services.claim_service import (
    VERIFICATION_PRESETS,
    ClaimService,
    ConnectionStatus,
    InsufficientBalanceError,
    RateLimitExceededError,
    RegistryPausedError,
    SubmissionResult,
    ValidationError,
    build_default_evaluation_criteria,
    parse_evidence_urls_text,
    parse_urls_from_guided_fields,
    validate_claim_submission,
)
from services.genlayer_client import (
    GenLayerServiceError,
    RPCConnectionError,
    SigningDisabledError,
    TransactionTimeoutError,
)


def _render_submission_outcome(
    result: SubmissionResult,
    *,
    advanced_mode: bool = False,
) -> None:
    if result.outcome == "DUPLICATE":
        st.info("This statement and source link have already been checked. Showing the existing result:")
    elif result.outcome == "CONSENSUS_FAILED":
        st.error(
            "Verification could not reach validator agreement on this attempt. "
            "No incomplete result was saved."
        )
    else:
        st.success("Verification completed and recorded.")

    if advanced_mode:
        if result.tx_hash:
            st.write("**Transaction Hash:**", f"`{result.tx_hash}`")
        if result.lifecycle:
            state = result.lifecycle.get("state", "unknown")
            outcome = result.lifecycle.get("outcome", "unknown")
            st.write("**Transaction Lifecycle:**", f"`{state}` / `{outcome}`")
        if result.claim_id:
            st.write("**Claim ID:**", f"`{result.claim_id}`")
        st.caption(f"Content Fingerprint: `{result.content_fingerprint}`")

    if result.claim_record is not None:
        st.divider()
        render_verification_result(result.claim_record, advanced_mode=advanced_mode)


def render_submit_tab(
    service: ClaimService,
    status: ConnectionStatus,
    *,
    advanced_mode: bool = False,
) -> None:
    """Render the guided Verify a Claim flow for ordinary users (plus Advanced controls)."""
    st.subheader("Verify a Claim")
    st.write(
        "Enter a factual statement and a public web link where it can be checked. "
        "Verity automatically writes the verification instructions and asks independent validators "
        "to inspect the link."
    )

    if not status.connected:
        st.error("Unable to reach the Verity network right now. Please try refreshing.")
    elif status.paused:
        st.error("Verification submissions are temporarily paused by the registry owner.")
    elif not status.signing_enabled:
        st.info(
            "Currently running in **Read-Only Browsing Mode** — you can browse existing verified "
            "claims right away. Submitting new live checks requires an authorized server-side wallet."
        )
    elif status.fee_policy_enabled and (status.wallet_balance_wei or 0) == 0:
        st.warning(
            "The server signing wallet currently has 0 balance for network fees. "
            "Add funds on the server before submitting a new verification."
        )

    if "submitted_fingerprints" not in st.session_state:
        st.session_state["submitted_fingerprints"] = set()

    preset_keys = list(VERIFICATION_PRESETS.keys())
    preset_labels = {k: VERIFICATION_PRESETS[k]["label"] for k in preset_keys}

    with st.form("submit_claim_form", clear_on_submit=False):
        claim_text = st.text_area(
            "What do you want to verify?",
            placeholder=(
                "Example: IANA maintains example.org specifically for illustrative documentation examples."
            ),
            help="Write one clear, checkable factual statement (10 to 2,000 characters).",
            max_chars=MAX_CLAIM_LEN,
            height=100,
            key="submit_claim_text",
        )
        primary_url = st.text_input(
            "Source URL (where can this be checked?)",
            placeholder="https://www.iana.org/domains/reserved",
            help=(
                "Paste one public web address starting with https:// "
                "(private or local links are blocked for safety)."
            ),
            key="submit_primary_url",
        )
        preset_key = st.selectbox(
            "What type of source is this?",
            options=preset_keys,
            format_func=lambda k: preset_labels[k],
            key="submit_preset_key",
            help="Used automatically to tell validators how to judge the evidence.",
        )

        with st.expander("Add more source URLs (optional, up to 10 total)"):
            extra_urls_raw = st.text_area(
                "Additional source URLs (one per line)",
                placeholder="https://example.org/",
                height=90,
                key="submit_extra_urls",
                help="Adding independent links helps validators cross-check for contradictions.",
            )

        custom_criteria = ""
        check_dup = False
        if advanced_mode:
            custom_criteria = st.text_area(
                "Custom evaluation criteria (Developer override — leave blank to auto-generate)",
                placeholder="Leave blank to automatically generate criteria from the statement and preset.",
                max_chars=MAX_CRITERIA_LEN,
                height=100,
                key="submit_evaluation_criteria",
            )
            col_check, col_submit = st.columns([1, 2])
            with col_check:
                check_dup = st.form_submit_button("Check Duplicate Fingerprint")
            with col_submit:
                submit_disabled = (not status.connected) or status.paused or (not status.signing_enabled)
                submit_clicked = st.form_submit_button(
                    "Verify Statement",
                    type="primary",
                    disabled=submit_disabled,
                )
        else:
            submit_disabled = (not status.connected) or status.paused or (not status.signing_enabled)
            submit_clicked = st.form_submit_button(
                "Verify Statement",
                type="primary",
                disabled=submit_disabled,
            )

    def _collect_and_validate() -> tuple[str, list[str], str]:
        urls = parse_urls_from_guided_fields(primary_url, extra_urls_raw)
        if not urls and advanced_mode:
            urls = parse_evidence_urls_text(extra_urls_raw)
        if custom_criteria.strip():
            eff_criteria = custom_criteria.strip()
        else:
            eff_criteria = build_default_evaluation_criteria(claim_text, preset_key=preset_key)
        validated = validate_claim_submission(
            claim_text,
            urls,
            eff_criteria,
            require_https=status.require_https,
        )
        return validated.claim_text, validated.evidence_urls, validated.evaluation_criteria

    if check_dup and advanced_mode:
        try:
            c_text, c_urls, c_crit = _collect_and_validate()
            validated = validate_claim_submission(c_text, c_urls, c_crit, require_https=status.require_https)
            st.caption(f"Auto/custom criteria preview: `{c_crit}`")
            st.caption(f"Computed SHA-256 fingerprint: `{validated.content_fingerprint}`")
            existing_id = service.find_claim_by_fingerprint(
                validated.claim_text,
                validated.evidence_urls,
                validated.evaluation_criteria,
                require_https=status.require_https,
            )
            if existing_id:
                st.warning(f"Already exists on-chain as `{existing_id}`.")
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
                st.success("Valid input and no duplicate fingerprint found.")
        except (ValidationError, GenLayerServiceError) as exc:
            st.error(str(exc))

    if submit_clicked:
        try:
            c_text, c_urls, c_crit = _collect_and_validate()
            validated = validate_claim_submission(c_text, c_urls, c_crit, require_https=status.require_https)
            submitted_fps: set[str] = st.session_state["submitted_fingerprints"]
            if validated.content_fingerprint in submitted_fps:
                st.warning(
                    "You already started checking this exact statement and link in this session."
                )
            else:
                with st.spinner("Checking source links and awaiting independent validator consensus..."):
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
            st.error(f"Please fix the highlighted issue: {exc}")
        except (
            RateLimitExceededError,
            RegistryPausedError,
            InsufficientBalanceError,
            SigningDisabledError,
        ) as exc:
            st.error(str(exc))
        except TransactionTimeoutError as exc:
            st.warning(
                f"{exc} Verification may still finish on-chain — check Explore Verified Claims shortly."
            )
        except RPCConnectionError as exc:
            st.error(f"Network error while contacting GenLayer: {exc}")
        except Exception as exc:
            st.error(f"Unable to complete verification: {exc}")

    last_result: SubmissionResult | None = st.session_state.get("last_submission_result")
    if last_result is not None:
        st.divider()
        st.subheader("Verification Result")
        _render_submission_outcome(last_result, advanced_mode=advanced_mode)
