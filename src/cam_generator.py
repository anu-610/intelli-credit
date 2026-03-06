from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from datetime import datetime
import os


def set_cell_bg(cell, hex_color: str):
    """Set background color of a table cell."""
    from docx.oxml.ns import qn
    from docx.oxml import parse_xml
    shading = parse_xml(
        f'<w:shd {cell._element.nsmap["w"]} w:fill="{hex_color}" w:val="clear"/>'
        .replace(f'{cell._element.nsmap["w"]}', 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"')
    )
    cell._tc.get_or_add_tcPr().append(shading)


def add_heading(doc, text, level=1, color="1F3864"):
    para = doc.add_heading(text, level=level)
    para.alignment = WD_ALIGN_PARAGRAPH.LEFT
    for run in para.runs:
        run.font.color.rgb = RGBColor.from_string(color)
    return para


def add_colored_paragraph(doc, text, bold=False, color=None, size=11):
    para = doc.add_paragraph()
    run = para.add_run(text)
    run.bold = bold
    run.font.size = Pt(size)
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    return para


def add_two_col_table(doc, data: dict, title: str):
    """Add a clean two-column key-value table."""
    doc.add_paragraph()
    add_heading(doc, title, level=2)
    table = doc.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    # Header row
    hdr = table.rows[0].cells
    hdr[0].text = "Particulars"
    hdr[1].text = "Value"
    for cell in hdr:
        for run in cell.paragraphs[0].runs:
            run.bold = True
            run.font.color.rgb = RGBColor(255, 255, 255)
        set_cell_bg(cell, "1F3864")

    # Data rows
    for key, value in data.items():
        row = table.add_row().cells
        row[0].text = str(key)
        row[1].text = str(value) if value is not None else "N/A"

    return table


def generate_cam(
    financials: dict,
    scoring_result: dict,
    research_result: dict,
    qualitative: dict,
    output_path: str = "output/CAM_Report.docx"
):
    doc = Document()

    # ── Page margins ──
    for section in doc.sections:
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin = Inches(1.2)
        section.right_margin = Inches(1.2)

    company = financials.get("company_name", "Unknown Company")
    grade = scoring_result.get("grade", "N/A")
    score = scoring_result.get("final_score", 0)
    recommendation = scoring_result.get("recommendation", {})
    decision = recommendation.get("decision", "N/A")

    # ── COVER / HEADER ──
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run("CREDIT APPRAISAL MEMORANDUM")
    run.bold = True
    run.font.size = Pt(20)
    run.font.color.rgb = RGBColor.from_string("1F3864")

    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run2 = subtitle.add_run(f"{company}  |  FY {financials.get('year', 'N/A')}")
    run2.font.size = Pt(13)
    run2.font.color.rgb = RGBColor.from_string("2E74B5")

    doc.add_paragraph()

    # Decision banner
    # Decision banner
    text_color = "00B050" if decision == "APPROVE" else "FF0000" if decision == "REJECT" else "FF8C00"
    banner = doc.add_paragraph()
    banner.alignment = WD_ALIGN_PARAGRAPH.CENTER
    banner_run = banner.add_run(f"RECOMMENDATION: {decision}  |  Credit Score: {score}/100  |  Grade: {grade}")
    banner_run.bold = True
    banner_run.font.size = Pt(14)
    banner_run.font.color.rgb = RGBColor.from_string(text_color)

    doc.add_paragraph()

    # ── SECTION 1: EXECUTIVE SUMMARY ──
    add_heading(doc, "1. EXECUTIVE SUMMARY", level=1)

    summary_data = {
        "Company Name": company,
        "Financial Year": financials.get("year", "N/A"),
        "Credit Score": f"{score}/100",
        "Credit Grade": grade,
        "Decision": decision,
        "Recommended Loan Amount": f"₹{recommendation.get('loan_amount', 'N/A')} Crores" if recommendation.get('loan_amount') else "N/A",
        "Suggested Interest Rate": f"{recommendation.get('interest_rate', 'N/A')}% p.a." if recommendation.get('interest_rate') else "N/A",
        "Report Date": datetime.now().strftime("%d %B %Y"),
    }
    add_two_col_table(doc, summary_data, "Summary")

    doc.add_paragraph()
    add_colored_paragraph(doc, f"Decision Rationale: {recommendation.get('reason', 'N/A')}", bold=True)

    doc.add_page_break()

    # ── SECTION 2: FIVE Cs OF CREDIT ──
    add_heading(doc, "2. THE FIVE Cs OF CREDIT", level=1)

    # CHARACTER
    add_heading(doc, "A. Character (Management & Promoter Background)", level=2)
    red_flags = research_result.get("red_flags", [])
    if red_flags:
        doc.add_paragraph(
            f"Secondary research identified {len(red_flags)} concern(s) related to the company or its promoters. "
            f"Key issues include: {', '.join(set(f['keyword'] for f in red_flags))}. "
            "These have been factored into the risk scoring."
        )
    else:
        doc.add_paragraph("No major concerns found in secondary research regarding management or promoters.")

    # CAPACITY
    add_heading(doc, "B. Capacity (Ability to Repay)", level=2)
    ratios = scoring_result.get("ratios", {})
    doc.add_paragraph(
        f"The company demonstrates {'strong' if (ratios.get('dscr') or 0) > 1.5 else 'weak'} repayment capacity. "
        f"DSCR stands at {ratios.get('dscr') or 'N/A'}x against the benchmark of 1.5x. "
        f"Net profit margin is {ratios.get('net_margin') or 'N/A'}%, indicating "
        f"{'healthy' if (ratios.get('net_margin') or 0) > 10 else 'thin'} profitability."
    )

    # CAPITAL
    add_heading(doc, "C. Capital (Financial Strength)", level=2)
    doc.add_paragraph(
        f"Total assets stand at ₹{financials.get('total_assets') or 'N/A'} Crores with a "
        f"net worth of ₹{financials.get('net_worth') or 'N/A'} Crores. "
        f"Leverage ratio is {ratios.get('leverage') or 'N/A'}x — "
        f"{'conservative' if (ratios.get('leverage') or 999) < 2 else 'elevated'} relative to the 2x benchmark."
    )

    # COLLATERAL
    add_heading(doc, "D. Collateral", level=2)
    doc.add_paragraph(
        "Collateral details to be verified by the credit officer during documentation stage. "
        "Recommended collateral coverage: minimum 1.25x of sanctioned loan amount."
    )

    # CONDITIONS
    add_heading(doc, "E. Conditions (External Environment)", level=2)
    doc.add_paragraph(research_result.get("risk_summary", "No external research summary available."))

    doc.add_page_break()

    # ── SECTION 3: FINANCIAL ANALYSIS ──
    add_heading(doc, "3. FINANCIAL ANALYSIS", level=1)

    # Add these tiny helper functions right before creating financial_data
    def fmt_cr(val): return f"₹{val} Cr" if val is not None else "N/A"
    def fmt_x(val): return f"{val}x" if val is not None else "N/A"
    def fmt_pct(val): return f"{val}%" if val is not None else "N/A"

    financial_data = {
        "Revenue from Operations": fmt_cr(financials.get('revenue')),
        "EBITDA": fmt_cr(financials.get('ebitda')),
        "Profit Before Tax": fmt_cr(financials.get('profit_before_tax')),
        "Net Profit (PAT)": fmt_cr(financials.get('net_profit')),
        "Depreciation": fmt_cr(financials.get('depreciation')),
        "Finance Costs": fmt_cr(financials.get('finance_costs')),
        "Total Assets": fmt_cr(financials.get('total_assets')),
        "Net Worth": fmt_cr(financials.get('net_worth')),
        "Long Term Borrowings": fmt_cr(financials.get('long_term_borrowings')),
        "Short Term Borrowings": fmt_cr(financials.get('short_term_borrowings')),
        "Total Debt": fmt_cr(financials.get('total_debt')),
        "Unit Detected": financials.get("unit_detected", "N/A"),
        "Statement Type": financials.get("statement_type", "N/A"),
    }
    add_two_col_table(doc, financial_data, "Financial Summary (All figures in INR Crores)")

    doc.add_paragraph()

    ratio_data = {
        "DSCR": f"{fmt_x(ratios.get('dscr'))}  (Benchmark: >1.5x)",
        "Debt/EBITDA": f"{fmt_x(ratios.get('debt_to_ebitda'))}  (Benchmark: <3x)",
        "Net Profit Margin": f"{fmt_pct(ratios.get('net_margin'))}  (Benchmark: >10%)",
        "Leverage (Debt/Net Worth)": f"{fmt_x(ratios.get('leverage'))}  (Benchmark: <2x)",
    }
    add_two_col_table(doc, ratio_data, "Key Financial Ratios")

    doc.add_page_break()

    # ── SECTION 4: RED FLAGS ──
    add_heading(doc, "4. RED FLAGS & RISK INDICATORS", level=1)

    if red_flags:
        for flag in red_flags:
            severity = "❌ HIGH" if flag["keyword"].lower() in ["fraud", "ed raid", "cbi"] else \
                       "⚠️ MEDIUM" if flag["keyword"].lower() in ["nclt", "npa", "default"] else \
                       "ℹ️ LOW"
            add_colored_paragraph(
                doc,
                f"{severity} — [{flag['keyword'].upper()}] {flag.get('title', 'N/A')}",
                bold=True
            )
            doc.add_paragraph(f"Source: {flag.get('source', 'N/A')}")
            if flag.get("excerpt"):
                doc.add_paragraph(f"Context: {flag['excerpt'][:200]}")
            doc.add_paragraph()
    else:
        add_colored_paragraph(doc, "✅ No red flags identified in secondary research.", color="00B050")

    doc.add_page_break()

    # ── SECTION 5: AI EXPLAINABILITY ──
    add_heading(doc, "5. AI SCORING RATIONALE (Explainability)", level=1)

    components = scoring_result.get("component_scores", {})
    component_data = {
        "Financial Health Score": f"{components.get('financial_score', 'N/A')}/100",
        "Red Flag Penalty": f"-{components.get('red_flag_penalty', 0)} points",
        "Qualitative Adjustment": f"+{components.get('qualitative_adjustment', 0)} points",
        "FINAL SCORE": f"{score}/100",
        "GRADE": grade,
    }
    add_two_col_table(doc, component_data, "Score Breakdown")

    doc.add_paragraph()
    reasons = scoring_result.get("reasons", {})

    for section_name, reason_list in reasons.items():
        add_heading(doc, section_name.upper().replace("_", " "), level=2)
        for reason in reason_list:
            doc.add_paragraph(reason, style="List Bullet")

    # ── SECTION 6: PRIMARY INSIGHTS ──
    add_heading(doc, "6. PRIMARY DUE DILIGENCE NOTES", level=1)
    qual_data = {
        "Factory Utilization": f"{qualitative.get('factory_utilization', 'N/A')}%",
        "Management Impression": qualitative.get("management_impression", "N/A"),
        "Site Visit Notes": qualitative.get("site_visit_notes", "Not provided"),
        "Management DD Notes": qualitative.get("management_dd_notes", "Not provided"),
    }
    add_two_col_table(doc, qual_data, "Credit Officer Observations")

    # ── FOOTER ──
    doc.add_paragraph()
    footer_para = doc.add_paragraph()
    footer_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer_run = footer_para.add_run(
        f"Generated by Intelli-Credit AI Engine  |  {datetime.now().strftime('%d %B %Y %H:%M')}"
        "  |  CONFIDENTIAL"
    )
    footer_run.font.size = Pt(9)
    footer_run.font.color.rgb = RGBColor(150, 150, 150)

    # Save
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    doc.save(output_path)
    print(f"\n✅ CAM Report saved: {output_path}")
    return output_path


# ── Quick Test ──
if __name__ == "__main__":
    test_financials = {
        "company_name": "BF Utilities Limited",
        "year": "2023-24",
        "unit_detected": "Millions",
        "statement_type": "Standalone",
        "revenue": 19.397,
        "net_profit": 10.087,
        "profit_before_tax": 13.686,
        "depreciation": 0.71,
        "finance_costs": 0.02,
        "ebitda": 14.416,
        "long_term_borrowings": 2.101,
        "short_term_borrowings": 1.3,
        "total_debt": 3.401,
        "total_assets": 195.181,
        "net_worth": 148.289
    }

    test_scoring = {
        "final_score": 55,
        "grade": "BBB",
        "component_scores": {
            "financial_score": 95,
            "red_flag_penalty": 45,
            "qualitative_adjustment": 5
        },
        "ratios": {
            "dscr": 14.42,
            "debt_to_ebitda": 0.24,
            "net_margin": 52.0,
            "leverage": 0.23
        },
        "reasons": {
            "financial": [
                "✅ DSCR of 14.42x is healthy",
                "✅ Debt/EBITDA of 0.24x is comfortable",
                "✅ Net margin of 52.0% is strong",
                "✅ Leverage ratio of 0.23x is conservative"
            ],
            "red_flags": [
                "❌ HIGH RISK: fraud found — Kalyani Steels SEBI Case",
                "⚠️ MEDIUM RISK: NCLT found",
                "ℹ️ LOW RISK: penalty found"
            ],
            "qualitative": [
                "⚠️ Factory utilization at 70%",
                "Management quality: Good"
            ]
        },
        "recommendation": {
            "decision": "APPROVE",
            "reason": "Score 55/100, Grade BBB. Past regulatory settlements found — monitor closely.",
            "loan_amount": 8.9,
            "interest_rate": 13.5
        }
    }

    test_research = {
        "red_flags": [
            {"keyword": "fraud", "title": "Kalyani Steels, BF Utilities Settle SEBI Case",
             "source": "https://moneylife.in", "excerpt": "SEBI settlement for 4.12 crore"},
            {"keyword": "NCLT", "title": "BF Utilities NCLT filing",
             "source": "https://nclt.gov.in", "excerpt": "Application filed before NCLT"},
            {"keyword": "penalty", "title": "BF Utilities Fined for Listing Violations",
             "source": "https://tradingview.com", "excerpt": "Fined 3.42 lakh"}
        ],
        "risk_summary": "BF Utilities has been involved in regulatory issues including a SEBI settlement "
                        "and listing violations. Overall risk level: MEDIUM."
    }

    test_qualitative = {
        "factory_utilization": 70,
        "management_impression": "Good",
        "site_visit_notes": "Plant operating at 70% capacity. Machinery well maintained.",
        "management_dd_notes": "Management cooperative and transparent during due diligence."
    }

    generate_cam(
        financials=test_financials,
        scoring_result=test_scoring,
        research_result=test_research,
        qualitative=test_qualitative,
        output_path="output/CAM_BFUtilities.docx"
    )