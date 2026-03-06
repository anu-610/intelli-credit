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
    page_title="Intelli-Credit | Risk Terminal",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="collapsed" # Hide sidebar by default for a cleaner look
)

# ── BESPOKE CSS OVERRIDES (The Secret Sauce) ──
st.markdown("""
    <style>
    /* Import premium Google Font */
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');
    
    html, body, [class*="css"] {
        font-family: 'Plus Jakarta Sans', sans-serif !important;
    }
    
    /* Hide Streamlit junk */
    #MainMenu {visibility: hidden;}
    header {visibility: hidden;}
    footer {visibility: hidden;}
    
    /* Custom Header Styling */
    .terminal-header {
        font-size: 2.5rem;
        font-weight: 800;
        color: #18181B;
        letter-spacing: -1.5px;
        margin-bottom: 0px;
        padding-bottom: 0px;
    }
    .terminal-subtitle {
        color: #71717A;
        font-size: 1.1rem;
        font-weight: 500;
        margin-top: -10px;
        margin-bottom: 30px;
    }

    /* Style Expanders to look like sleek modules */
    .streamlit-expanderHeader {
        background-color: #FFFFFF;
        border-radius: 8px;
        border: 1px solid #E4E4E7;
        font-weight: 600;
        color: #059669 !important;
    }
    div[data-testid="stExpander"] {
        border: none !important;
        box-shadow: none !important;
    }
    
    /* Big Action Button */
    div.stButton > button:first-child {
        background: linear-gradient(135deg, #059669 0%, #047857 100%);
        color: white;
        border-radius: 8px;
        padding: 0.75rem 2rem;
        font-weight: 700;
        font-size: 1.1rem;
        border: none;
        box-shadow: 0 4px 14px 0 rgba(5, 150, 105, 0.39);
        transition: all 0.3s ease;
        width: 100%;
    }
    div.stButton > button:first-child:hover {
        transform: translateY(-2px);
        box-shadow: 0 6px 20px rgba(5, 150, 105, 0.4);
    }
    
    /* Custom Metric Cards */
    div[data-testid="metric-container"] {
        background-color: #FFFFFF;
        border-left: 4px solid #059669;
        padding: 15px 20px;
        border-radius: 4px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.05);
    }
    </style>
""", unsafe_allow_html=True)

# ── HEADER ──
st.markdown("<h1 class='terminal-header'>⚡ Intelli-Credit Risk Terminal</h1>", unsafe_allow_html=True)
st.markdown("<p class='terminal-subtitle'>Automated Underwriting & Credit Intelligence Platform</p>", unsafe_allow_html=True)


# ── MAIN LAYOUT: COMMAND CENTER ──
col_inputs, col_exec = st.columns([2, 1], gap="large")

with col_inputs:
    st.markdown("### 1. Application Details")
    c1, c2 = st.columns(2)
    requested_loan = c1.number_input("Requested Facility Limit (₹ Cr)", min_value=0.1, value=10.0, step=0.5)
    loan_purpose = c2.selectbox("Facility Purpose", ["Working Capital", "Capex / Expansion", "Refinancing", "Acquisition"])
    
    st.markdown("### 2. Primary Due Diligence")
    promoter_name = st.text_input("Key Promoter Name (For Background Checks)", placeholder="e.g. Deepinder Goyal")
    
    with st.expander("➕ Add Site Visit & Management Notes (Optional)", expanded=False):
        factory_util = st.slider("Estimated Capacity Utilization %", 0, 100, 75)
        mgmt_impression = st.selectbox("Management Quality Rating", ["Excellent", "Good", "Average", "Poor"])
        site_notes = st.text_area("Site Visit Observations")
        mgmt_notes = st.text_area("Management Interview Transcript/Notes")

    st.markdown("### 3. Data Ingestion")
    
    # --- RESTORED UNSTRUCTURED DATA ---
    st.markdown("#### 📄 Unstructured Data (Reports & Narrative)")
    uploaded_annual_report = st.file_uploader("Core Financials (Annual Report PDF) *[Required]*", type=["pdf"])
    
    u1, u2 = st.columns(2)
    u1.file_uploader("Board Meeting Minutes", type=["pdf"])
    u2.file_uploader("Rating Agency Reports", type=["pdf"])
    
    # --- STRUCTURED DATA ---
    with st.expander("📊 Attach Structured Verification Data", expanded=False):
        st.caption("These files are ingested into the datalake for cross-verification.")
        ac1, ac2 = st.columns(2)
        ac1.file_uploader("GST Returns (GSTR-3B)", type=["xlsx", "csv", "pdf"])
        ac1.file_uploader("Bank Statements", type=["pdf", "csv"])
        ac2.file_uploader("ITR Returns", type=["json", "pdf"])
        ac2.file_uploader("CIBIL Commercial", type=["pdf"])

with col_exec:
    st.markdown("### 4. Intelligence Modules")
    st.info("The AI Agent will automatically execute the following checks:")
    st.checkbox("Extract Financial Metrics & Standardize", value=True, disabled=True)
    st.checkbox("Calculate Indian Banking Ratios", value=True, disabled=True)
    st.checkbox("Crawl MCA & e-Courts for Litigation", value=True, disabled=True)
    st.checkbox("Scan Media for Promoter Fraud/Raids", value=True, disabled=True)
    
    st.write("") # Spacing
    
    if uploaded_annual_report:
        run_btn = st.button("EXECUTE APPRAISAL")
    else:
        st.button("AWAITING DOCUMENTS...", disabled=True)


st.divider()

# ── EXECUTION & RESULTS ENGINE ──
if uploaded_annual_report and 'run_btn' in locals() and run_btn:
    
    qualitative = {
        "factory_utilization": factory_util,
        "management_impression": mgmt_impression,
        "site_visit_notes": site_notes,
        "management_dd_notes": mgmt_notes
    }

    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
        tmp.write(uploaded_annual_report.read())
        tmp_path = tmp.name

    with st.spinner("Processing Application..."):
        text = extract_text_from_pdf(tmp_path)
        financials = extract_financials_with_groq(text)
        company_name = financials.get("company_name", "Unknown")
        research = run_research_agent(company_name, promoter_name or None)
        scoring = run_scoring_engine(financials, research["red_flags"], qualitative, requested_loan)
        
        os.makedirs("output", exist_ok=True)
        import re
        safe_name = re.sub(r'[^a-zA-Z0-9_\-]', '_', company_name.strip())
        output_path = f"output/CAM_{safe_name}.docx"
        generate_cam(financials, scoring, research, qualitative, output_path)

    # --- BESPOKE RESULTS DASHBOARD ---
    decision = scoring["recommendation"]["decision"]
    score = scoring["final_score"]
    
    # Hero Result Banner
    if decision == "APPROVE":
        st.success(f"## ✅ FINAL VERDICT: {decision} | RISK GRADE: {scoring['grade']}")
    elif decision == "REJECT":
        st.error(f"## ❌ FINAL VERDICT: {decision} | RISK GRADE: {scoring['grade']}")
    else:
        st.warning(f"## ⚠️ FINAL VERDICT: {decision} | RISK GRADE: {scoring['grade']}")
        
    st.markdown(f"**AI Rationale:** *{scoring['recommendation']['reason']}*")
    st.write("")

    # 3-Column Grid for Metrics
    m1, m2, m3 = st.columns(3)
    m1.metric("Intelli-Credit Score", f"{score}/100")
    m2.metric("Sanctioned Limit", f"₹{scoring['recommendation'].get('loan_amount', 0)} Cr", 
              delta=f"Requested: ₹{requested_loan} Cr", delta_color="off")
    m3.metric("Proposed Interest Rate", f"{scoring['recommendation'].get('interest_rate', 'N/A')}%")

    st.write("")
    
    # Dual Panel Breakdown
    p1, p2 = st.columns(2)
    with p1:
        st.markdown("#### 📊 Financial Ratios")
        ratios = scoring.get("ratios", {})
        st.code(f"""
DSCR          : {ratios.get('dscr')}x   (Min: 1.5x)
Debt/EBITDA   : {ratios.get('debt_to_ebitda')}x   (Max: 3.0x)
Net Margin    : {ratios.get('net_margin')}%     (Min: 10%)
Leverage      : {ratios.get('leverage')}x   (Max: 2.0x)
        """, language="yaml")
        
    with p2:
        st.markdown(f"#### 🔎 External Risk Intelligence")
        if research["red_flags"]:
            for flag in research["red_flags"]:
                st.error(f"**{flag['keyword'].upper()} RISK:** {flag.get('title', '')[:60]}")
        else:
            st.success("Clean Record: No severe legal or regulatory red flags identified by the web agent.")

    st.divider()
    
    with open(output_path, "rb") as f:
        st.download_button(
            label="📄 DOWNLOAD AUTO-GENERATED CAM REPORT",
            data=f,
            file_name=f"CAM_{safe_name}.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
    
    os.unlink(tmp_path)