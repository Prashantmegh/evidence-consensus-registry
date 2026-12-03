"""Verification outcome and source-assessment display component."""

from __future__ import annotations

from typing import Any

import streamlit as st

from services.claim_service import normalize_claim_record


def render_verification_result(raw_claim: dict[str, Any]) -> None:
    """Render a normalized ClaimRecord safely without overstating INCONCLUSIVE outcomes."""
    claim = normalize_claim_record(raw_claim)
    status = claim["status"]

    if status == "ACCEPTED":
        st.success("Outcome: ACCEPTED — Reliable evidence satisfies the evaluation criteria.")
    elif status == "REJECTED":
        st.error("Outcome: REJECTED — Reliable evidence refutes the claim or fails criteria.")
    elif status == "INCONCLUSIVE":
        st.warning(
            "Outcome: INCONCLUSIVE — Evidence was unavailable, insufficient, conflicting, "
            "or excluded due to prompt injection. INCONCLUSIVE is never an acceptance."
        )
    elif status == "PENDING":
        st.info("Status: PENDING — Claim is registered and awaiting consensus evaluation.")
    else:
        st.info(f"Status: {status}")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Confidence", f"{claim['confidence_pct']:.2f}%")
    c2.metric("Source Agreement", f"{claim['source_agreement_pct']:.2f}%")
    c3.metric("Available Sources", claim["available_sources"])
    c4.metric("Unavailable Sources", claim["unavailable_sources"])

    meta_left, meta_right = st.columns(2)
    with meta_left:
        st.write("**Claim ID:**", f"`{claim['claim_id']}`")
        st.write("**Content Fingerprint:**", f"`{claim.get('content_fingerprint', '')}`")
        st.write("**Submitter:**", f"`{claim.get('submitter', '')}`")
        st.write("**Evaluator:**", f"`{claim.get('evaluator', '')}`")
    with meta_right:
        st.write("**Evaluation Attempts:**", claim["evaluation_attempts"])
        st.write("**Submitted At:**", claim.get("submitted_at") or "—")
        st.write("**Evaluated At:**", claim.get("evaluated_at") or "—")
        st.write("**Evidence URL Count:**", len(claim.get("evidence_urls", [])))

    st.write("**Claim:**", claim.get("claim_text", ""))
    st.write("**Evaluation Criteria:**", claim.get("evaluation_criteria", ""))
    urls = claim.get("evidence_urls", [])
    if urls:
        st.write("**Evidence URLs:**")
        for url in urls:
            st.markdown(f"- `{url}`")

    if claim["contradictions_detected"]:
        st.warning(
            f"**Contradictions Detected:** {claim['contradiction_summary'] or 'Conflicting findings reported.'}"
        )
    else:
        st.write("**Contradictions Detected:**", "No")
        if claim["contradiction_summary"]:
            st.caption(claim["contradiction_summary"])

    injection_count = claim["injection_flagged_count"]
    if injection_count > 0:
        st.warning(
            f"Prompt-injection signatures were detected in {injection_count} source(s). "
            "Flagged sources are isolated as untrusted data and excluded (`NEUTRAL`, 0% relevance)."
        )

    st.subheader("Validator Rationale")
    st.info(claim["rationale"] or "No rationale returned.")

    assessments = claim["source_assessments"]
    st.subheader("Individual Source Assessments")
    if assessments:
        table_rows = [
            {
                "URL": sa["url"],
                "Available": "Yes" if sa["available"] else "No",
                "HTTP Status": sa["http_status"],
                "Verdict": sa["verdict"],
                "Relevance %": f"{sa['relevance_pct']:.2f}%",
                "Prompt Injection": "FLAGGED" if sa["injection_suspected"] else "Clean",
                "Finding": sa["finding"],
            }
            for sa in assessments
        ]
        st.dataframe(table_rows, hide_index=True)
    else:
        st.caption("No per-source assessments recorded yet.")

    with st.expander("Full On-Chain Record (JSON)"):
        st.json(raw_claim)
