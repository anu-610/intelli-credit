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
    page_title="Intelli-Credit AI | Next-Gen Underwriting",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS for a better-looking dashboard
st.markdown("""
    <style>
    .metric-card {
        background-color: #f8f9fa;
        border-radius: 10px;
        padding: 15px;
        border: 1px solid #e0e0e0;
    }
    .stTabs [data-baseweb="tab-list"] {
        gap: 24px;
    }
    .stTabs [data-baseweb="tab"] {
        height: 50px;
        white-space: pre-wrap;
        background-color: transparent;
        border-radius: 4px 4px 0px 0px;
        padding-top: 10px;
        padding-bottom: 10px;
    }
    </style>
""", unsafe_allow_html=True)

st.title("🏦 Intelli-Credit AI Engine")
st.markdown("**Next-Gen Corporate Credit Appraisal: Bridging the Intelligence Gap**")
st.divider()

# ── SIDEBAR: Primary Insights & Requirements ──
with st.sidebar:
    st.header("💰 Loan Requirements")
    requested_loan = st.number_input("Requested Loan Amount (₹ Cr)", min_value=0.1, max_value=1000.0, value=10.0, step=0.5)
    loan_purpose = st.selectbox("Purpose of Loan", ["Working Capital", "Capex / Expansion", "Refinancing", "Acquisition"])

    st.divider()
    
    st.header("📋 Primary Due Diligence")
    st.caption("Credit Officer's Site Visit & Interview Notes")
    
    promoter_name = st.text_input("Promoter / Key Director Name", placeholder="e.g. B N Kalyani")
    factory_util = st.slider("Factory Capacity Utilization %", 0, 100, 75)
    mgmt_impression = st.selectbox("Management Quality Assessment", ["Excellent", "Good", "Average", "Poor"])
    site_notes = st.text_area("Site Visit Notes", placeholder="e.g. Factory operating at 40% capacity. Machinery is outdated.")
    mgmt_notes = st.text_area("Management Interview Notes", placeholder="e.g. Transparent and cooperative during DD.")

# ── MAIN: Data Ingestion Tabs ──
st.subheader("📂 Multi-Source Data Ingestion")
tab1, tab2, tab3 = st.tabs(["📄 Unstructured Data (Reports)", "📊 Structured Data (Financials)", "🏛️ External Intelligence"])

with tab1:
    st.info("Upload narrative documents. The AI will parse these for financial metrics and hidden risks.")
    uploaded_annual_report = st.file_uploader("Upload Annual Report / Financial Statement (PDF) *[Required]*", type=["pdf"])
    st.file_uploader("Upload Board Meeting Minutes (PDF)", type=["pdf"])
    st.file_uploader("Upload Rating Agency Reports (PDF)", type=["pdf"])

with tab2:
    st.info("Upload structured filings. (UI Placeholder for Hackathon completeness)")
    c1, c2 = st.columns(2)
    with c1:
        st.file_uploader("GST Filings (GSTR-2A / 3B)", type=["csv", "pdf", "xlsx"])
        st.file_uploader("Bank Statements (Last 6 Months)", type=["csv", "pdf"])
    with c2:
        st.file_uploader("ITR Returns", type=["pdf", "json"])
        st.file_uploader("CIBIL Commercial Report", type=["pdf"])

with tab3:
    st.info("The AI Web Agent will automatically crawl MCA filings, e-Courts (litigation), and Sector News.")
    st.checkbox("Enable MCA / ROC Scraping", value=True, disabled=True)
    st.checkbox("Enable e-Courts Litigation Check", value=True, disabled=True)
    st.checkbox("Enable News & Defaulter List Crawl", value=True, disabled=True)

st.divider()

# ── RUN BUTTON ──
if uploaded_annual_report:
    if st.button("🚀 Execute Intelli-Credit Appraisal", type="primary", use_container_width=True):

        qualitative = {
            "factory_utilization": factory_util,
            "management_impression": mgmt_impression,
            "site_visit_notes": site_notes,
            "management_dd_notes": mgmt_notes
        }

        # Save uploaded file temporarily
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            tmp.write(uploaded_annual_report.read())
            tmp_path = tmp.name

        # ── Execution Pipeline ──
        with st.status("⚙️ Processing Application...", expanded=True) as status:
            st.write("📄 **Step 1:** Extracting text & metrics from Annual Report...")
            text = extract_text_from_pdf(tmp_path)
            financials = extract_financials_with_groq(text)
            company_name = financials.get("company_name", "Unknown")
            
            st.write(f"🌐 **Step 2:** Running Research Agent on **{company_name}** & **{promoter_name}**...")
            research = run_research_agent(company_name, promoter_name or None)
            
            st.write("📊 **Step 3:** Scoring Creditworthiness & running ML Decisioning...")
            # Note: We are passing the requested_loan to the scoring engine now!
            scoring = run_scoring_engine(financials, research["red_flags"], qualitative, requested_loan)
            
            st.write("📝 **Step 4:** Compiling Comprehensive CAM Report...")
            os.makedirs("output", exist_ok=True)
            import re
            safe_name = re.sub(r'[^a-zA-Z0-9_\-]', '_', company_name.strip())
            output_path = f"output/CAM_{safe_name}.docx"
            generate_cam(financials, scoring, research, qualitative, output_path)
            
            status.update(label="✅ Credit Appraisal Complete!", state="complete")

        st.divider()

        # ── RESULTS DASHBOARD ──
        st.header("📊 Final Credit Recommendation")

        decision = scoring["recommendation"]["decision"]
        score = scoring["final_score"]
        grade = scoring["grade"]
        approved_loan = scoring["recommendation"].get("loan_amount")
        interest_rate = scoring["recommendation"].get("interest_rate")

        # Decision Banner
        if decision == "APPROVE":
            st.success(f"### ✅ {decision} | Grade: {grade} | Score: {score}/100\n**Rationale:** {scoring['recommendation']['reason']}")
        elif decision == "REJECT":
            st.error(f"### ❌ {decision} | Grade: {grade} | Score: {score}/100\n**Rationale:** {scoring['recommendation']['reason']}")
        else:
            st.warning(f"### ⚠️ {decision} | Grade: {grade} | Score: {score}/100\n**Rationale:** {scoring['recommendation']['reason']}")

        # Limits & Pricing
        st.markdown("#### 💰 Sanction Details")
        col1, col2, col3 = st.columns(3)
        col1.metric("Requested Limit", f"₹{requested_loan} Cr")
        
        if approved_loan is not None:
            delta = approved_loan - requested_loan
            col2.metric("Approved Limit", f"₹{approved_loan} Cr", delta_color="normal" if delta == 0 else "inverse", delta=f"₹{delta} Cr" if delta < 0 else None)
            col3.metric("Proposed Interest Rate", f"{interest_rate}% p.a.")
        else:
            col2.metric("Approved Limit", "₹0 Cr")
            col3.metric("Proposed Interest Rate", "N/A")

        st.divider()

        # Split View for Analytics
        c_left, c_right = st.columns(2)
        
        with c_left:
            st.subheader("📈 Financial Health & Ratios")
            ratios = scoring.get("ratios", {})
            st.write(f"- **DSCR:** {ratios.get('dscr')}x *(Benchmark: >1.5x)*")
            st.write(f"- **Debt/EBITDA:** {ratios.get('debt_to_ebitda')}x *(Benchmark: <3x)*")
            st.write(f"- **Net Margin:** {ratios.get('net_margin')}% *(Benchmark: >10%)*")
            st.write(f"- **Leverage:** {ratios.get('leverage')}x *(Benchmark: <2x)*")
            
            st.subheader("🤖 AI Explainability")
            for section, reason_list in scoring.get("reasons", {}).items():
                with st.expander(f"View {section.upper()} Rationale"):
                    for r in reason_list:
                        st.write(r)

        with c_right:
            st.subheader(f"⚠️ External Intelligence ({len(research['red_flags'])} Risks)")
            st.info(f"**Web Search Summary:** {research.get('risk_summary', 'N/A')}")
            
            if research["red_flags"]:
                for flag in research["red_flags"]:
                    severity = "🔴 HIGH" if flag["keyword"].lower() in ["fraud", "ed raid", "cbi", "arrested"] else "🟠 MEDIUM"
                    with st.expander(f"{severity} Risk: {flag.get('title', '')[:60]}..."):
                        st.write(f"**Source:** {flag.get('source', 'N/A')}")
                        st.write(f"**Context:** {flag.get('excerpt', 'N/A')}")
            else:
                st.success("No adverse legal or regulatory news found on the company or promoters.")

        st.divider()

        # Download Button
        with open(output_path, "rb") as f:
            st.download_button(
                label="📥 Download Comprehensive CAM Report (Word)",
                data=f,
                file_name=f"CAM_{safe_name}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                use_container_width=True,
                type="primary"
            )

        os.unlink(tmp_path)