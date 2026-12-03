"""Plain-language verification result and source-assessment display component."""

from __future__ import annotations

from typing import Any

import streamlit as st

from services.claim_service import (
    describe_claim_outcome,
    normalize_claim_record,
    summarize_sources_by_stance,
)


def _render_source_group(title: str, items: list[dict[str, Any]], *, empty_text: str) -> None:
    st.markdown(f"**{title} ({len(items)})**")
    if not items:
        st.caption(empty_text)
        return
    for item in items:
        badge = " · Prompt-injection text excluded" if item.get("injection_suspected") else ""
        finding = item.get("finding") or "No summary returned."
        st.markdown(f"- `{item.get('url', '')}`{badge}  \n  {finding}")


def render_verification_result(
    raw_claim: dict[str, Any],
    *,
    advanced_mode: bool = False,
) -> None:
    """Render a normalized ClaimRecord in clear language without overstating INCONCLUSIVE."""
    claim = normalize_claim_record(raw_claim)
    status = claim["status"]
    headline, explanation = describe_claim_outcome(status)

    if status == "ACCEPTED":
        st.success(f"**{headline}** — {explanation}")
    elif status == "REJECTED":
        st.error(f"**{headline}** — {explanation}")
    elif status == "INCONCLUSIVE":
        st.warning(f"**{headline}** — {explanation}")
    elif status == "PENDING":
        st.info(f"**{headline}** — {explanation}")
    else:
        st.info(f"**{headline}** — {explanation}")

    st.write("**Statement checked:**", claim.get("claim_text", ""))

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Validator Confidence", f"{claim['confidence_pct']:.0f}%")
    c2.metric("Source Agreement", f"{claim['source_agreement_pct']:.0f}%")
    c3.metric("Sources Checked", claim["available_sources"])
    c4.metric("Sources Unreachable", claim["unavailable_sources"])
    st.caption(
        "Confidence reflects how strongly validators assessed the available sources; Source Agreement "
        "shows how closely the sources aligned. Neither score guarantees factual truth outside the links."
    )

    if claim["contradictions_detected"]:
        st.warning(
            "**Conflicting Information Found:** "
            f"{claim['contradiction_summary'] or 'Submitted sources disagreed with each other.'}"
        )

    injection_count = claim["injection_flagged_count"]
    if injection_count > 0:
        st.warning(
            f"**Untrusted Instructions Excluded:** Hidden prompt-injection instructions were detected in "
            f"{injection_count} source(s) and automatically excluded so they could not manipulate the outcome."
        )

    st.subheader("Why Validators Reached This Result")
    st.info(claim["rationale"] or "No detailed explanation was recorded yet.")

    grouped = summarize_sources_by_stance(claim)
    st.subheader("Source Breakdown")
    col_sup, col_con = st.columns(2)
    with col_sup:
        _render_source_group(
            "Supporting Sources",
            grouped["supporting"],
            empty_text="No sources supported this statement.",
        )
    with col_con:
        _render_source_group(
            "Contradicting Sources",
            grouped["contradicting"],
            empty_text="No sources contradicted this statement.",
        )

    col_unavail, col_excl = st.columns(2)
    with col_unavail:
        _render_source_group(
            "Unavailable Sources",
            grouped["unavailable"],
            empty_text="All submitted sources were reachable.",
        )
    with col_excl:
        _render_source_group(
            "Neutral / Excluded Sources",
            grouped["neutral_or_excluded"],
            empty_text="No neutral or excluded sources.",
        )

    st.caption(
        "Disclaimer: Verity Protocol provides automated, multi-validator assessments of the linked "
        "public web evidence. Results are evidence assessments, not guaranteed truth."
    )

    if not advanced_mode:
        return

    st.divider()
    st.subheader("Developer & Audit Details")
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

    st.write("**Evaluation Criteria Used:**", claim.get("evaluation_criteria", ""))
    assessments = claim["source_assessments"]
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

    with st.expander("Full On-Chain Record (JSON)"):
        st.json(raw_claim)
