def safe_float(val):
    """Convert any value to float safely, handles commas like '22,775'."""
    if val is None:
        return None
    try:
        return float(str(val).replace(",", "").strip())
    except:
        return None
def calculate_financial_ratios(financials: dict) -> dict:
    """Calculate key Indian banking ratios with safe type conversion."""
    ratios = {}


    revenue    = safe_float(financials.get("revenue"))
    net_profit = safe_float(financials.get("net_profit"))
    ebitda     = safe_float(financials.get("ebitda"))
    total_debt = safe_float(financials.get("total_debt"))
    net_worth  = safe_float(financials.get("net_worth"))

    # DSCR
    if ebitda and total_debt and total_debt > 0:
        ratios["dscr"] = round(ebitda / max(total_debt * 0.1, 1), 2)
    elif ebitda:
        ratios["dscr"] = 99.0  # No debt = excellent
    else:
        ratios["dscr"] = None

    # Debt/EBITDA
    if total_debt is not None and ebitda and ebitda > 0:
        ratios["debt_to_ebitda"] = round(total_debt / ebitda, 2)
    elif total_debt == 0:
        ratios["debt_to_ebitda"] = 0.0
    else:
        ratios["debt_to_ebitda"] = None

    # Net Margin
    if net_profit is not None and revenue and revenue > 0:
        ratios["net_margin"] = round((net_profit / revenue) * 100, 2)
    else:
        ratios["net_margin"] = None

    # Leverage
    if total_debt is not None and net_worth and net_worth > 0:
        ratios["leverage"] = round(total_debt / net_worth, 2)
    elif total_debt == 0:
        ratios["leverage"] = 0.0
    else:
        ratios["leverage"] = None

    print(f"  Ratios calculated: {ratios}")
    return ratios


def score_financials(financials: dict, ratios: dict) -> tuple:
    """
    Score financial health out of 100.
    Returns (score, reasons list)
    """
    score = 50  # Start neutral
    reasons = []

    # --- DSCR ---
    if ratios.get("dscr"):
        if ratios["dscr"] >= 1.5:
            score += 15
            reasons.append(f"✅ DSCR of {ratios['dscr']}x is healthy (benchmark: >1.5x)")
        elif ratios["dscr"] >= 1.0:
            score += 5
            reasons.append(f"⚠️ DSCR of {ratios['dscr']}x is marginal (benchmark: >1.5x)")
        else:
            score -= 15
            reasons.append(f"❌ DSCR of {ratios['dscr']}x is below 1.0 — debt repayment risk")

    # --- Debt/EBITDA ---
    if ratios.get("debt_to_ebitda"):
        if ratios["debt_to_ebitda"] <= 3:
            score += 10
            reasons.append(f"✅ Debt/EBITDA of {ratios['debt_to_ebitda']}x is comfortable (benchmark: <3x)")
        elif ratios["debt_to_ebitda"] <= 5:
            score -= 5
            reasons.append(f"⚠️ Debt/EBITDA of {ratios['debt_to_ebitda']}x is elevated (benchmark: <3x)")
        else:
            score -= 15
            reasons.append(f"❌ Debt/EBITDA of {ratios['debt_to_ebitda']}x is very high — overleveraged")

    # --- Net Margin ---
    if ratios.get("net_margin"):
        if ratios["net_margin"] >= 10:
            score += 10
            reasons.append(f"✅ Net margin of {ratios['net_margin']}% is strong (benchmark: >10%)")
        elif ratios["net_margin"] >= 5:
            score += 5
            reasons.append(f"⚠️ Net margin of {ratios['net_margin']}% is moderate (benchmark: >10%)")
        else:
            score -= 10
            reasons.append(f"❌ Net margin of {ratios['net_margin']}% is thin")

    # --- Leverage ---
    if ratios.get("leverage"):
        if ratios["leverage"] <= 2:
            score += 10
            reasons.append(f"✅ Leverage ratio of {ratios['leverage']}x is conservative (benchmark: <2x)")
        elif ratios["leverage"] <= 4:
            score -= 5
            reasons.append(f"⚠️ Leverage of {ratios['leverage']}x is moderate (benchmark: <2x)")
        else:
            score -= 15
            reasons.append(f"❌ Leverage of {ratios['leverage']}x is very high")

    return min(max(score, 0), 100), reasons


def score_red_flags(red_flags: list) -> tuple:
    """
    Penalize score based on red flags found.
    Returns (penalty, reasons list)
    """
    penalty = 0
    reasons = []

    # Severity mapping
    HIGH_SEVERITY = ["fraud", "ED raid", "CBI investigation", "wilful defaulter",
                     "money laundering", "SFIO", "arrested"]
    MEDIUM_SEVERITY = ["NCLT", "insolvency", "NPA", "bank fraud", "default"]
    LOW_SEVERITY = ["penalty", "fine", "litigation", "court case"]

    seen_keywords = set()  # Avoid double counting

    for flag in red_flags:
        kw = flag["keyword"].lower()
        if kw in seen_keywords:
            continue
        seen_keywords.add(kw)

        if any(h.lower() in kw for h in HIGH_SEVERITY):
            penalty += 25
            reasons.append(f"❌ HIGH RISK: {flag['keyword']} found — {flag['title'][:60]}")
        elif any(m.lower() in kw for m in MEDIUM_SEVERITY):
            penalty += 15
            reasons.append(f"⚠️ MEDIUM RISK: {flag['keyword']} found — {flag['title'][:60]}")
        else:
            penalty += 5
            reasons.append(f"ℹ️ LOW RISK: {flag['keyword']} found — {flag['title'][:60]}")

    return penalty, reasons


def score_qualitative(qualitative: dict) -> tuple:
    """
    Score based on Credit Officer's manual inputs.
    Returns (adjustment, reasons list)
    """
    adjustment = 0
    reasons = []

    capacity = qualitative.get("factory_utilization", 75)
    if capacity >= 75:
        adjustment += 10
        reasons.append(f"✅ Factory utilization at {capacity}% — healthy operations")
    elif capacity >= 50:
        adjustment += 0
        reasons.append(f"⚠️ Factory utilization at {capacity}% — below optimal")
    else:
        adjustment -= 15
        reasons.append(f"❌ Factory utilization at {capacity}% — significant underutilization")

    mgmt = qualitative.get("management_impression", "Good")
    mgmt_scores = {"Excellent": 10, "Good": 5, "Average": 0, "Poor": -15}
    adjustment += mgmt_scores.get(mgmt, 0)
    reasons.append(f"Management quality assessed as: {mgmt}")

    return adjustment, reasons


def get_credit_grade(score: int) -> str:
    if score >= 85: return "AAA"
    elif score >= 75: return "AA"
    elif score >= 65: return "A"
    elif score >= 55: return "BBB"
    elif score >= 45: return "BB"
    elif score >= 35: return "B"
    else: return "D"


# UPDATE THIS FUNCTION
def get_recommendation(score: int, red_flags: list, financials: dict, requested_loan: float = None) -> dict:

    hard_reject_keywords = [
        "wilful defaulter", "money laundering",
        "ed raid", "cbi investigation", "arrested", "sfio", "fraud"
    ]

    # 1. Check for hard rejections based on red flags
    for flag in red_flags:
        kw = flag["keyword"].lower()
        title = flag.get("title", "").lower()
        excerpt = flag.get("excerpt", "").lower()

        serious_actions = ["arrest", "raid", "probe", "investigat", "defaulter", "chargesheet", "scam", "search", "seizes"]
        is_serious = any(action in title or action in excerpt for action in serious_actions)

        if any(h in kw for h in hard_reject_keywords) and is_serious:
            return {
                "decision": "REJECT",
                "reason": f"Rejected due to active severe risk indicator: {flag['keyword'].upper()}",
                "loan_amount": None,
                "interest_rate": None
            }

    # 2. Minimum Score Check
    if score < 40:
        return {
            "decision": "REJECT",
            "reason": f"Score of {score}/100 below minimum threshold of 40.",
            "loan_amount": None,
            "interest_rate": None
        }

    # 3. Calculate internal loan eligibility limit
    ebitda      = safe_float(financials.get("ebitda")) or 0
    net_worth   = safe_float(financials.get("net_worth")) or 0
    total_debt  = safe_float(financials.get("total_debt")) or 0
    total_assets = safe_float(financials.get("total_assets")) or 0
    
    # Method 1: Cash-flow based — up to 3x EBITDA minus existing debt
    cashflow_limit = max(ebitda * 3 - total_debt, 0)
    
    # Method 2: Net worth based — additional debt should keep leverage under 2x
    # Max total debt = 2 × net_worth; available room = max_debt - existing_debt
    nw_limit = max(net_worth * 2 - total_debt, 0) if net_worth > 0 else 0
    
    # Method 3: Asset-based — total borrowings shouldn't exceed 60% of total assets
    asset_limit = max(total_assets * 0.6 - total_debt, 0) if total_assets > 0 else 0
    
    # Take the most conservative of the three methods
    limits = [l for l in [cashflow_limit, nw_limit, asset_limit] if l > 0]
    calculated_limit = round(min(limits), 2) if limits else 0
    
    print(f"  💰 Loan eligibility: cashflow={cashflow_limit:.2f}, nw={nw_limit:.2f}, asset={asset_limit:.2f} → limit={calculated_limit:.2f}")
    
    # 4. Cap the approved amount at what the user actually requested
    if requested_loan is not None and requested_loan > 0:
        loan_amount = min(calculated_limit, requested_loan)
    else:
        loan_amount = calculated_limit

    # 5. Pricing (Interest Rate) based on Risk Score
    if score >= 75: rate = 9.5
    elif score >= 60: rate = 11.0
    else: rate = 13.5

    decision = "APPROVE" if score >= 55 else "CONDITIONAL"
    
    # Generate transparent reasoning
    base_reason = f"Score {score}/100, Grade {get_credit_grade(score)}. "
    if calculated_limit < (requested_loan or 0):
        base_reason += f"Requested ₹{requested_loan}Cr, but scaled down to ₹{loan_amount}Cr based on cash flow/asset capacity. "
    else:
        base_reason += f"Requested loan amount of ₹{loan_amount}Cr is well within company's eligibility capacity. "

    if red_flags:
        base_reason += "Regulatory/Legal flags found — monitor closely."
        
    return {
        "decision": decision,
        "reason": base_reason,
        "loan_amount": loan_amount,
        "interest_rate": rate
    }

# UPDATE THIS FUNCTION SIGNATURE AND CALL
def run_scoring_engine(financials: dict, red_flags: list, qualitative: dict = {}, requested_loan: float = None) -> dict:
    """Main scoring function — combines all components and user requirements."""

    print("\n📊 Running Scoring Engine...")

    ratios = calculate_financial_ratios(financials)
    fin_score, fin_reasons = score_financials(financials, ratios)
    flag_penalty, flag_reasons = score_red_flags(red_flags)
    qual_adjustment, qual_reasons = score_qualitative(qualitative)

    final_score = min(max(fin_score - flag_penalty + qual_adjustment, 0), 100)
    grade = get_credit_grade(final_score)
    
    # Pass requested_loan to the recommendation engine
    recommendation = get_recommendation(final_score, red_flags, financials, requested_loan)

    return {
        "final_score": final_score,
        "grade": grade,
        "component_scores": {
            "financial_score": fin_score,
            "red_flag_penalty": flag_penalty,
            "qualitative_adjustment": qual_adjustment
        },
        "ratios": ratios,
        "reasons": {
            "financial": fin_reasons,
            "red_flags": flag_reasons,
            "qualitative": qual_reasons
        },
        "recommendation": recommendation
    }


# ---- Quick Test ----
if __name__ == "__main__":
    # Use BF Utilities data from our parser
    test_financials = {
        "revenue": 19.397,
        "net_profit": 10.087,
        "ebitda": 14.416,
        "total_debt": 3.401,
        "net_worth": 14.829,
        "total_assets": 195.181
    }

    test_red_flags = [
        {"keyword": "fraud", "title": "Kalyani Steels, BF Utilities Settle SEBI Case"},
        {"keyword": "NCLT", "title": "BF Utilities NCLT filing"},
        {"keyword": "penalty", "title": "BF Utilities Fined for Listing Violations"},
    ]

    test_qualitative = {
        "factory_utilization": 70,
        "management_impression": "Good"
    }

    result = run_scoring_engine(test_financials, test_red_flags, test_qualitative)

    print(f"\n{'='*50}")
    print(f"🏦 CREDIT SCORE: {result['final_score']}/100 — Grade: {result['grade']}")
    print(f"{'='*50}")

    print(f"\n📈 Component Breakdown:")
    for k, v in result['component_scores'].items():
        print(f"  {k}: {v}")

    print(f"\n📋 Key Ratios:")
    for k, v in result['ratios'].items():
        print(f"  {k}: {v}")

    print(f"\n💡 Reasoning:")
    for section, reasons in result['reasons'].items():
        print(f"\n  [{section.upper()}]")
        for r in reasons:
            print(f"    {r}")

    print(f"\n🎯 RECOMMENDATION: {result['recommendation']['decision']}")
    print(f"  Reason: {result['recommendation']['reason']}")
    if result['recommendation']['loan_amount']:
        print(f"  Loan Amount: ₹{result['recommendation']['loan_amount']} Crores")
        print(f"  Interest Rate: {result['recommendation']['interest_rate']}%")