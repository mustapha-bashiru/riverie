"""
JobShield AI — Streamlit Dashboard

Interactive web interface comparing Single-Prompt Baseline vs.
Multi-Stage Evidence-First Workflow for fake job detection.
"""

import streamlit as st
import json
from pipeline import run_jobshield_pipeline, JobShieldPipelineOutput
from decision import final_workflow_score
from evaluation import evaluate_dataset

# Page Configuration
st.set_page_config(
    page_title="JobShield AI — Scam Detection Workflow",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("🛡️ JobShield AI")
st.caption("Evidence-First AI Detection of Fake Job Postings — Multi-Stage Workflow vs. Single Prompt")

st.info(
    "JobShield provides a risk assessment, not a definitive determination of fraud. "
    "Cases with limited evidence or disagreement are sent to human review."
)

# Sample Job Postings for quick demoing
SAMPLES = {
    "High Risk Scam (Data Entry)": (
        "Remote Data Entry — $1,000 per day with no experience required. "
        "Pay a $75 registration fee today to unlock your position. "
        "Contact us only through Telegram. Respond within 30 minutes to secure your slot."
    ),
    "Legitimate Job (Software Engineer)": (
        "Senior Python Engineer at CloudScale Tech. Remote (US/Canada). "
        "Salary range: $130,000 - $160,000 / year + equity. "
        "Requirements: 5+ years with Python, PostgreSQL, and AWS. "
        "Apply directly on our careers site at https://cloudscale.example.com/careers."
    ),
    "Ambiguous / Subtle Red Flag": (
        "Virtual Assistant needed for growing startup. Flexible hours, $45/hr. "
        "Will be handling scheduling and customer emails. "
        "Must be willing to purchase home office equipment using a company-provided check during week 1. "
        "Send resume to hiring.manager.startuptalent@gmail.com."
    )
}

# Sidebar Controls
st.sidebar.header("⚙️ Configuration")
selected_sample = st.sidebar.selectbox("Load Sample Posting:", ["Custom Input"] + list(SAMPLES.keys()))

if selected_sample != "Custom Input":
    default_text = SAMPLES[selected_sample]
else:
    default_text = ""

job_input = st.text_area("Paste Job Posting Text:", value=default_text, height=180, placeholder="Paste advertisement here...")

analyze_button = st.button("🚀 Analyze Posting", type="primary", use_container_width=True)

if analyze_button and job_input.strip():
    with st.spinner("Processing through single-prompt baseline and JobShield workflow..."):
        try:
            results: JobShieldPipelineOutput = run_jobshield_pipeline(job_input)
            
            st.divider()

            # ---------------------------------------------------------
            # SECTION 1: HEAD-TO-HEAD COMPARISON SUMMARY
            # ---------------------------------------------------------
            st.subheader("⚖️ Head-to-Head Comparison")
            
            col1, col2 = st.columns(2)
            
            with col1:
                st.info("### 📄 Single-Prompt Baseline")
                st.metric("Risk Score", f"{results.baseline.risk_score} / 100")
                st.write(f"**Verdict:** `{results.baseline.verdict}`")
                st.write(f"**Explanation:** {results.baseline.explanation}")
                with st.expander("Identified Issues"):
                    for issue in results.baseline.identified_issues:
                        st.write(f"- {issue}")

            with col2:
                st.success("### 🛡️ JobShield Multi-Stage Workflow")
                
                # Derive final score (use adjusted if adversarial reviewer changed it)
                final_score = final_workflow_score(results.initial_assessment, results.adversarial_review)
                
                st.metric("Audited Risk Score", f"{final_score} / 100")
                st.metric("Evidence Confidence", f"{results.initial_assessment.evidence_confidence}%")
                st.write(f"**Primary Driver:** {results.initial_assessment.primary_risk_driver}")
                st.write(f"**Adversarial Challenge Result:** `{results.adversarial_review.challenge_result}`")
                st.write(f"**Final Synthesis:** {results.final_synthesis.verdict} — {results.final_synthesis.recommended_action}")

                st.caption(
                    f"Evidence-first process: {len(results.claims.raw_evidence_quotes)} quoted claim(s), "
                    f"{len(results.external_evidence.evidence) + len(results.external_evidence.contradictory_evidence)} "
                    "external result candidate(s), and an explicit adversarial challenge."
                )

                decision = results.review_decision
                if decision.human_review_required:
                    st.warning("Human review required: " + " ".join(decision.review_reasons))
                else:
                    st.success("No human review gate triggered by the current policy.")
                st.write(
                    f"**Classification:** `{decision.classification.value}` | "
                    f"**Confidence:** {decision.confidence_score}/100 | "
                    f"**Evidence:** `{decision.evidence_sufficiency.value}`"
                )

            if results.verdict_change.materially_disagreed:
                st.subheader("🧬 WHY THE SYSTEMS DISAGREED")
                st.write(results.verdict_change.summary)
                st.write(
                    f"Baseline: **{results.baseline.risk_score}/100** → "
                    f"JobShield: **{results.review_decision.final_risk_score}/100** "
                    f"({results.verdict_change.score_difference:+d})"
                )
                with st.expander("Evidence comparison"):
                    st.write("**Baseline concerns:**")
                    for item in results.verdict_change.baseline_concerns:
                        st.write(f"- {item}")
                    st.write("**Direct workflow evidence:**")
                    for item in results.verdict_change.workflow_evidence:
                        st.write(f"- {item}")
                    st.write("**High-risk signals not found:**")
                    for item in results.verdict_change.absent_high_risk_signals:
                        st.write(f"- {item}")
                    st.caption("External search results are leads for verification, not proof of legitimacy or fraud.")

            st.divider()

            # ---------------------------------------------------------
            # SECTION 2: MULTI-STAGE WORKFLOW DEEP DIVE
            # ---------------------------------------------------------
            st.subheader("🔍 Workflow Stage Inspection (Node-by-Node)")

            tab0, tab1, tab2, tab3, tab4, tab5 = st.tabs([
                "Node 1: Input", "Node 2: Claims", "Node 3: Signals",
                "Node 4: External Evidence", "Node 5: Scoring", "Nodes 6–7: Review & Synthesis"
            ])

            with tab0:
                st.markdown("#### Normalized input and discovered entities")
                normalized = results.normalized_input
                st.write(f"**Characters:** {len(normalized.normalized_text)} | **URLs:** {len(normalized.urls)} | **Emails:** {len(normalized.emails)} | **Domains:** {len(normalized.domain_names)}")
                st.text_area("Normalized posting", normalized.normalized_text, height=150, disabled=True, label_visibility="collapsed")
                entity_rows = [
                    {"Type": "URL", "Value": value} for value in normalized.urls
                ] + [{"Type": "Email", "Value": value} for value in normalized.emails] + [{"Type": "Domain", "Value": value} for value in normalized.domain_names]
                if entity_rows:
                    st.dataframe(entity_rows, hide_index=True, use_container_width=True)
                else:
                    st.info("No URL, email, or domain was discovered in the posting.")
                with st.expander("Raw Node 1 JSON"):
                    st.json(normalized.model_dump())

            with tab1:
                st.markdown("#### Claims Extracted (Literal Present Text)")
                claims = results.claims
                claim_rows = [
                    {"Claim": label, "Extracted value": value}
                    for label, value in [
                        ("Job title", claims.job_title), ("Company", claims.company),
                        ("Compensation", claims.compensation), ("Location", claims.location),
                        ("Application channel", claims.application_channel),
                    ] if value
                ]
                if claim_rows:
                    st.dataframe(claim_rows, hide_index=True, use_container_width=True)
                else:
                    st.info("No single-value claims were extracted.")
                claim_lists = [
                    ("Contact channels", claims.contact_channels), ("Emails", claims.emails),
                    ("URLs", claims.urls), ("Payment requests", claims.payment_requests),
                    ("Identity requests", claims.identity_requests), ("Urgency claims", claims.urgency_claims),
                    ("Employer claims", claims.employer_claims), ("Hiring-process claims", claims.hiring_process_claims),
                    ("Domains", claims.domain_names),
                ]
                for label, values in claim_lists:
                    if values:
                        st.markdown(f"**{label}**")
                        for value in values:
                            st.markdown(f"- {value}")
                st.markdown("**Literal evidence quotes**")
                if claims.raw_evidence_quotes:
                    for quote in claims.raw_evidence_quotes:
                        st.info(f'"{quote}"')
                else:
                    st.caption("No literal evidence quotes were returned.")
                with st.expander("Raw Node 2 JSON"):
                    st.json(claims.model_dump())

            with tab2:
                st.markdown("#### Categorized Scam Signals Detected")
                if results.signals.signals:
                    for sig in results.signals.signals:
                        severity_color = "red" if sig.severity in ["HIGH", "CRITICAL"] else "orange"
                        st.markdown(f":{severity_color}[**[{sig.severity}] {sig.category}: {sig.signal_name}**]")
                        st.write(f"_{sig.description}_")
                        st.caption(f"Evidence Quote: \"{sig.evidence_quote}\"")
                        st.divider()
                else:
                    st.write("No severe scam signals detected.")

            with tab3:
                if results.external_evidence.available:
                    st.success(results.external_evidence.status_message)
                    st.metric("External Evidence Confidence", f"{results.external_evidence.evidence_confidence:.0%}")
                    st.write(f"**Entity:** {results.external_evidence.entity or 'Not identified'} | **Domain:** {results.external_evidence.domain or 'Not identified'}")
                    for item in results.external_evidence.evidence:
                        if item.source:
                            st.markdown(f"**[{item.title or 'Search result'}]({item.source})**")
                        else:
                            st.write(item.title or "Search result")
                        st.caption(f"Status: `{item.status}` | Query: `{item.query or 'n/a'}` — {item.summary}")
                    if results.external_evidence.contradictory_evidence:
                        st.markdown("#### Suspicious or contradictory result candidates")
                        for item in results.external_evidence.contradictory_evidence:
                            if item.source:
                                st.markdown(f"**[{item.title or 'Search result'}]({item.source})**")
                            st.caption(f"Status: `{item.status}` | Query: `{item.query or 'n/a'}` — {item.summary}")
                else:
                    st.warning(results.external_evidence.status_message)
                    st.write("Searches that would be performed:", results.external_evidence.searches_performed)

            with tab4:
                st.markdown("#### Evidence Breakdown")
                st.write("**Transparent weighted contributors:**")
                for item in results.initial_assessment.score_breakdown:
                    st.write(f"- {item.category}: **+{item.points} / {item.maximum}** — {item.explanation}")
                st.caption("Risk score is a weighted signal estimate. Evidence confidence is a separate measure of how much can be verified.")
                st.write("**What We Know (Direct Evidence):**")
                for ev in results.initial_assessment.verified_evidence:
                    st.write(f"- Quote: *\"{ev.quote}\"* → {ev.finding}")
                
                st.write("\n**What We Don't Know (Missing Verification):**")
                for unk in results.initial_assessment.unverified_unknowns:
                    st.write(f"- ❓ {unk}")

                st.info(f"**Recommended Action:** {results.initial_assessment.recommended_action}")

            with tab5:
                st.markdown("#### Adversarial Reviewer Stress Test")
                st.write(f"**Stress Test Result:** `{results.adversarial_review.challenge_result}`")
                st.write(f"**Reviewer Confidence:** {results.adversarial_review.confidence:.0%}")
                
                st.write("**Counter-Arguments Examined:**")
                for ca in results.adversarial_review.counter_arguments:
                    st.write(f"- **Challenge:** {ca.point}")
                    st.write(f"  - *Plausible Explanation:* {ca.plausible_legitimate_explanation}")
                    st.write(f"  - *Strength Rating:* {ca.validity_score}/5")
                st.markdown("#### Final Synthesis")
                final = results.final_synthesis
                st.metric("Final risk score", f"{final.final_risk_score} / 100")
                st.write(f"**Verdict:** `{final.verdict}`")
                st.write(f"**Primary driver:** {final.primary_driver}")
                st.write(f"**Recommended action:** {final.recommended_action}")
                st.write(f"**Human review required:** `{final.human_review_required}`")
                if final.supporting_signals:
                    st.markdown("**Supporting signals**")
                    for signal in final.supporting_signals:
                        st.markdown(f"- {signal}")
                if final.uncertainties:
                    st.markdown("**Uncertainties**")
                    for uncertainty in final.uncertainties:
                        st.markdown(f"- {uncertainty}")
                with st.expander("Raw Nodes 6-7 JSON"):
                    st.json(final.model_dump())

            st.divider()
            st.subheader("⚙️ Human Review Gate")
            if results.review_decision.human_review_required:
                st.warning("This result is pending human review.")
                st.text_area("Reviewer notes", key="reviewer_notes")
                st.selectbox("Reviewer decision", ["Pending", "Confirm assessment", "Request re-analysis"], key="reviewer_decision")
            else:
                st.write("No review is required under the current score, evidence, and disagreement policy.")

        except Exception as e:
            error_message = str(e)
            if "LLM unavailable" in error_message:
                st.error(error_message + " The dashboard and cached evaluation remain available.")
            elif "429" in error_message or "quota" in error_message.lower():
                st.error(
                    "Gemini API quota exceeded. Wait for the quota window to reset "
                    "or use a Google AI project with additional quota."
                )
            else:
                st.error(f"Error running pipeline: {error_message}")
                st.exception(e)
elif analyze_button:
    st.warning("Please paste job posting text first.")

st.divider()
st.subheader("📊 Evaluation Dashboard")
st.caption(
    "Version 1 contains 30 manually labeled, synthetic-curated postings. Metrics are shown only for cached "
    "predictions; missing records are not counted and results should not be presented as real-world validation."
)
run_missing = st.button("Run missing benchmark cases (uses API quota)")
try:
    evaluation = evaluate_dataset(run_missing=run_missing)
    st.write(
        f"Dataset: `{evaluation['dataset']}` | Evaluated: **{evaluation['evaluated_count']} / "
        f"{evaluation['dataset_size']}** | Pending: **{evaluation['pending_count']}** | "
        f"API errors: **{evaluation['error_count']}**"
    )
    if evaluation["error_categories"]:
        st.warning("Excluded API errors: " + json.dumps(evaluation["error_categories"], sort_keys=True))
    if evaluation["evaluated_count"]:
        import pandas as pd

        metric_rows = []
        for name in ("accuracy", "precision", "recall", "f1", "false_positive_rate", "false_negative_rate", "human_review_rate"):
            metric_rows.append({
                "Metric": name.replace("_", " ").title(),
                "Single Prompt": evaluation["baseline"][name],
                "JobShield": evaluation["jobshield"][name],
            })
        st.dataframe(pd.DataFrame(metric_rows), hide_index=True, use_container_width=True)
        if evaluation["latency"]["baseline_mean_sec"] is not None:
            st.write(
                f"Mean latency — Single Prompt: **{evaluation['latency']['baseline_mean_sec']:.2f}s** | "
                f"JobShield: **{evaluation['latency']['jobshield_mean_sec']:.2f}s**"
            )
        st.write("Confusion matrix labels: " + ", ".join(evaluation["baseline"]["labels"]))
        col_a, col_b = st.columns(2)
        with col_a:
            st.write("Single Prompt confusion matrix")
            st.dataframe(evaluation["baseline"]["confusion_matrix"], hide_index=True)
        with col_b:
            st.write("JobShield confusion matrix")
            st.dataframe(evaluation["jobshield"]["confusion_matrix"], hide_index=True)
    else:
        st.info("No cached predictions yet. Run the evaluator from the button above or with `python backend/evaluation.py --run-missing`.")
except Exception as error:
    st.error(f"Evaluation dashboard unavailable: {error}")