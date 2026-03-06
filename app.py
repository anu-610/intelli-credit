import streamlit as st
import os
import tempfile
from dotenv import load_dotenv

from src.parser import extract_text_from_pdf, extract_financials_with_groq
from src.research import run_research_agent
from src.scorer import run_scoring_engine
from src.cam_generator import generate_cam

load_dotenv()

# ── Page Config ──
st.set_page_config(
    page_title="Intelli-Credit AI Engine",
    page_icon="🏦",
    layout="wide"
)

st.title("🏦 Intelli-Credit AI Engine")
st.caption("Automated Credit Appraisal Memo Generator | Powered by Groq + Tavily")

st.divider()

# ── SIDEBAR: Qualitative Inputs ──
with st.sidebar:
    st.header("📋 Primary Due Diligence")
    st.caption("Enter observations from site visit & management meeting")

    factory_util = st.slider("Factory Capacity Utilization %", 0, 100, 75)
    mgmt_impression = st.selectbox(
        "Management Quality",
        ["Excellent", "Good", "Average", "Poor"]
    )
    site_notes = st.text_area(
        "Site Visit Notes",
        placeholder="e.g. Factory found operating at 40% capacity. Machinery is outdated."
    )
    mgmt_notes = st.text_area(
        "Management DD Notes",
        placeholder="e.g. Management was transparent and cooperative during due diligence."
    )
    promoter_name = st.text_input(
        "Promoter / Key Director Name",
        placeholder="e.g. B N Kalyani"
    )

# ── MAIN: File Upload ──
col1, col2 = st.columns([2, 1])

with col1:
    uploaded_file = st.file_uploader(
        "📄 Upload Annual Report / Financial Statement (PDF)",
        type=["pdf"]
    )

with col2:
    st.info(
        "**What this engine does:**\n"
        "1. Extracts financials from PDF\n"
        "2. Searches web for red flags\n"
        "3. Scores creditworthiness\n"
        "4. Generates CAM report"
    )

# ── RUN BUTTON ──
if uploaded_file:
    st.success(f"✅ File uploaded: {uploaded_file.name}")

    if st.button("🚀 Run Credit Analysis", type="primary", use_container_width=True):

        qualitative = {
            "factory_utilization": factory_util,
            "management_impression": mgmt_impression,
            "site_visit_notes": site_notes,
            "management_dd_notes": mgmt_notes
        }

        # Save uploaded file temporarily
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            tmp.write(uploaded_file.read())
            tmp_path = tmp.name

        # ── STEP 1: Parse PDF ──
        with st.status("📄 Step 1: Extracting text from PDF...", expanded=True) as status:
            text = extract_text_from_pdf(tmp_path)
            st.write(f"✅ Extracted {len(text):,} characters")

            st.write("🔍 Identifying financial pages...")
            financials = extract_financials_with_groq(text)
            st.write(f"✅ Financials extracted — Company: **{financials.get('company_name')}**")
            status.update(label="✅ PDF Parsed", state="complete")

        # ── STEP 2: Research Agent ──
        with st.status("🌐 Step 2: Running Research Agent...", expanded=True) as status:
            company_name = financials.get("company_name", "Unknown")
            research = run_research_agent(company_name, promoter_name or None)
            st.write(f"✅ Searched {research['total_sources_searched']} sources")
            st.write(f"⚠️ Found {len(research['red_flags'])} red flags")
            status.update(label="✅ Research Complete", state="complete")

        # ── STEP 3: Score ──
        with st.status("📊 Step 3: Scoring creditworthiness...", expanded=True) as status:
            scoring = run_scoring_engine(financials, research["red_flags"], qualitative)
            st.write(f"✅ Credit Score: **{scoring['final_score']}/100** — Grade: **{scoring['grade']}**")
            status.update(label="✅ Scoring Complete", state="complete")

        
        # ── STEP 4: Generate CAM ──
        with st.status("📝 Step 4: Generating CAM Report...", expanded=True) as status:
            os.makedirs("output", exist_ok=True)
            
            # Fix: Robust regex substitution for safe filenames
            import re
            safe_name = re.sub(r'[^a-zA-Z0-9_\-]', '_', company_name.strip())
            output_path = f"output/CAM_{safe_name}.docx"
            
            generate_cam(financials, scoring, research, qualitative, output_path)
            status.update(label="✅ CAM Report Generated", state="complete")

        st.divider()

        # ── RESULTS DASHBOARD ──
        st.header("📊 Results Dashboard")

        # Decision banner
        decision = scoring["recommendation"]["decision"]
        score = scoring["final_score"]
        grade = scoring["grade"]

        if decision == "APPROVE":
            st.success(f"✅ RECOMMENDATION: {decision} | Score: {score}/100 | Grade: {grade}")
        elif decision == "REJECT":
            st.error(f"❌ RECOMMENDATION: {decision} | Score: {score}/100 | Grade: {grade}")
        else:
            st.warning(f"⚠️ RECOMMENDATION: {decision} | Score: {score}/100 | Grade: {grade}")

        # Loan details
        if scoring["recommendation"].get("loan_amount"):
            c1, c2, c3 = st.columns(3)
            c1.metric("Credit Score", f"{score}/100")
            c2.metric("Loan Amount", f"₹{scoring['recommendation']['loan_amount']} Cr")
            c3.metric("Interest Rate", f"{scoring['recommendation']['interest_rate']}% p.a.")

        st.divider()

        # Financial Summary
        col_a, col_b = st.columns(2)

        with col_a:
            st.subheader("💰 Financial Summary")
            fin_display = {
                "Revenue (Cr)": financials.get("revenue"),
                "EBITDA (Cr)": financials.get("ebitda"),
                "Net Profit (Cr)": financials.get("net_profit"),
                "Total Debt (Cr)": financials.get("total_debt"),
                "Net Worth (Cr)": financials.get("net_worth"),
                "Total Assets (Cr)": financials.get("total_assets"),
            }
            for k, v in fin_display.items():
                st.write(f"**{k}:** {v if v is not None else 'N/A'}")

        with col_b:
            st.subheader("📈 Key Ratios")
            ratios = scoring.get("ratios", {})
            ratio_display = {
                "DSCR": f"{ratios.get('dscr')}x (Benchmark: >1.5x)",
                "Debt/EBITDA": f"{ratios.get('debt_to_ebitda')}x (Benchmark: <3x)",
                "Net Margin": f"{ratios.get('net_margin')}% (Benchmark: >10%)",
                "Leverage": f"{ratios.get('leverage')}x (Benchmark: <2x)",
            }
            for k, v in ratio_display.items():
                st.write(f"**{k}:** {v}")

        st.divider()

        # Red Flags
        st.subheader(f"⚠️ Red Flags ({len(research['red_flags'])} found)")
        if research["red_flags"]:
            for flag in research["red_flags"]:
                with st.expander(f"[{flag['keyword'].upper()}] {flag.get('title', '')[:70]}"):
                    st.write(f"**Source:** {flag.get('source', 'N/A')}")
                    st.write(f"**Context:** {flag.get('excerpt', 'N/A')[:300]}")
        else:
            st.success("No red flags found in secondary research.")

        # Risk Summary
        st.subheader("📋 Risk Summary")
        st.info(research.get("risk_summary", "N/A"))

        # AI Explainability
        st.subheader("🤖 AI Scoring Rationale")
        reasons = scoring.get("reasons", {})
        for section, reason_list in reasons.items():
            with st.expander(section.upper().replace("_", " ")):
                for r in reason_list:
                    st.write(r)

        st.divider()

        # Download Button
        with open(output_path, "rb") as f:
            st.download_button(
                label="📥 Download Full CAM Report (Word)",
                data=f,
                file_name=f"CAM_{safe_name}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                use_container_width=True,
                type="primary"
            )

        # Cleanup
        os.unlink(tmp_path)