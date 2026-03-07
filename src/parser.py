import fitz
import os
import pytesseract
from PIL import Image
import io
from dotenv import load_dotenv
import json
import re
import ast
import operator
load_dotenv()


def extract_text_from_pdf(pdf_path: str) -> str:
    doc = fitz.open(pdf_path)
    full_text = ""
    for page_num, page in enumerate(doc):
        text = page.get_text()
        if text.strip():
            full_text += f"\n--- Page {page_num + 1} ---\n{text}"
        else:
            print(f"  Page {page_num + 1} is scanned, applying OCR...")
            pix = page.get_pixmap(dpi=300)
            img_bytes = pix.tobytes("png")
            img = Image.open(io.BytesIO(img_bytes))
            ocr_text = pytesseract.image_to_string(img)
            full_text += f"\n--- Page {page_num + 1} (OCR) ---\n{ocr_text}"
    doc.close()
    return full_text


def find_section_pages(text: str, keywords: list, top_n: int = 3) -> str:
    pages = text.split("--- Page ")
    scored_pages = []
    for page in pages:
        page_lower = page.lower()
        score = sum(1 for kw in keywords if kw in page_lower)
        if score >= 2:
            scored_pages.append((score, page))
    scored_pages.sort(reverse=True, key=lambda x: x[0])
    return "\n".join(p for _, p in scored_pages[:top_n])


def clean_llm_json(raw: str) -> str:
    """Remove all common LLM JSON mistakes."""

    # Remove everything before first {
    start = raw.find('{')
    if start == -1:
        return raw
    raw = raw[start:]

    # Remove everything after last }
    end = raw.rfind('}')
    if end == -1:
        return raw
    raw = raw[:end + 1]

    # Remove // inline comments
    raw = re.sub(r'//[^\n"]*', '', raw)

    # Remove /* block comments */
    raw = re.sub(r'/\*.*?\*/', '', raw, flags=re.DOTALL)

    # Evaluate math expressions like 193.97 * 10 or 136.86 + 0.02 + 7.10
    # Inside clean_llm_json(raw: str):
    
    def safe_eval(expr):
        """Safely evaluate simple math expressions using AST."""
        allowed_operators = {
            ast.Add: operator.add, ast.Sub: operator.sub,
            ast.Mult: operator.mul, ast.Div: operator.truediv,
            ast.USub: operator.neg
        }
        def _eval(node):
            if isinstance(node, ast.Constant): # Python 3.8+
                return node.value
            elif isinstance(node, ast.Num): # < Python 3.8
                return node.n
            elif isinstance(node, ast.BinOp):
                return allowed_operators[type(node.op)](_eval(node.left), _eval(node.right))
            elif isinstance(node, ast.UnaryOp):
                return allowed_operators[type(node.op)](_eval(node.operand))
            else:
                raise ValueError("Unsupported math node")
        return _eval(ast.parse(expr, mode='eval').body)

    def eval_math_regex(match):
        try:
            expr = match.group(1).strip()
            # Still validate characters
            if re.match(r'^[\d\s\+\-\*\/\.\(\)]+$', expr):
                return f': {round(safe_eval(expr), 3)}'
        except:
            pass
        return match.group(0)
        
    raw = re.sub(r':\s*([\d][\d\s\+\-\*\/\.]+[\d])', eval_math_regex, raw)

    # Remove commas in numbers: 1,418.91 → 1418.91
    raw = re.sub(r'(\d),(\d{3})', r'\1\2', raw)

    # Remove trailing commas before } or ]
    raw = re.sub(r',\s*([}\]])', r'\1', raw)

    # Fix unquoted keys
    raw = re.sub(r'(?<!["\w])(\b[a-zA-Z_][a-zA-Z0-9_]*\b)\s*:', r'"\1":', raw)

    # Fix double-quoted keys
    raw = re.sub(r'""([^"]+)""', r'"\1"', raw)

    return raw.strip()


def safe_parse_json(raw: str) -> dict:
    """Multiple strategies to extract valid JSON from messy LLM output."""

    # Strategy 1: Clean and parse entire response
    cleaned = clean_llm_json(raw)
    try:
        return json.loads(cleaned)
    except Exception:
        pass

    # Strategy 2: Find all {...} blocks using stack, try largest first
    def extract_json_blocks(text):
        blocks = []
        stack = []
        start = None
        for i, ch in enumerate(text):
            if ch == '{':
                if not stack:
                    start = i
                stack.append(ch)
            elif ch == '}':
                if stack:
                    stack.pop()
                    if not stack:
                        blocks.append(text[start:i + 1])
        return blocks

    blocks = extract_json_blocks(raw)
    blocks.sort(key=len, reverse=True)

    for block in blocks:
        cleaned_block = clean_llm_json(block)
        try:
            candidate = json.loads(cleaned_block)
            if "company_name" in candidate:
                # Prefer Standalone
                if candidate.get("statement_type", "").lower() == "standalone":
                    return candidate
        except Exception:
            continue

    # Try any block with company_name
    for block in blocks:
        cleaned_block = clean_llm_json(block)
        try:
            candidate = json.loads(cleaned_block)
            if "company_name" in candidate:
                return candidate
        except Exception:
            continue

    return None


def post_process_financials(data: dict) -> dict:
    """Fixes common LLM conversion errors. Recalculates derived fields in Python."""

    def safe_float(val):
        if val is None:
            return None
        try:
            return float(str(val).replace(",", "").strip())
        except:
            return None

    numeric_fields = [
        "revenue", "net_profit", "profit_before_tax", "depreciation",
        "finance_costs", "ebitda", "long_term_borrowings",
        "short_term_borrowings", "total_debt", "total_assets", "net_worth"
    ]
    
    # 1. First, safely convert all extracted strings/numbers to floats
    for field in numeric_fields:
        data[field] = safe_float(data.get(field))

    # 2. PERFORM RELIABLE UNIT CONVERSION IN PYTHON
    unit = str(data.get("unit_detected", "")).lower()
    conversion_factor = 1.0
    
    if "million" in unit:
        conversion_factor = 10.0
    elif "lakh" in unit:
        conversion_factor = 100.0
        
    if conversion_factor != 1.0:
        print(f"  🔄 Converting raw figures from {unit.title()} to Crores (dividing by {conversion_factor})...")
        for field in numeric_fields:
            if data.get(field) is not None:
                data[field] = round(data[field] / conversion_factor, 3)

    # 3. Always recalculate EBITDA in Python based on the converted numbers
    pbt = data.get("profit_before_tax")
    fin = data.get("finance_costs")
    dep = data.get("depreciation")
    if all(v is not None for v in [pbt, fin, dep]):
        data["ebitda"] = round(pbt + fin + dep, 3)
        print(f"  ✅  EBITDA recalculated: {pbt} + {fin} + {dep} = {data['ebitda']}")

    # 4. Recalculate total_debt — handle partial data gracefully
    lt = data.get("long_term_borrowings")
    st = data.get("short_term_borrowings")
    existing_total_debt = data.get("total_debt")

    if lt is not None and st is not None:
        # Both available — recalculate for accuracy
        data["total_debt"] = round(lt + st, 3)
        print(f"  ✅  Total Debt recalculated: {lt} + {st} = {data['total_debt']}")
    elif existing_total_debt is not None:
        # total_debt already provided (e.g. from web) — keep it
        print(f"  ✅  Total Debt preserved from source: {existing_total_debt}")
    elif lt is not None or st is not None:
        # Only one of LT/ST available — use what we have as a floor estimate
        partial = (lt or 0) + (st or 0)
        data["total_debt"] = round(partial, 3)
        print(f"  ⚠️  Total Debt estimated from partial data: {partial}")

    return data


def fill_missing_with_web(financials: dict) -> dict:
    """When fields are missing, search web to fill gaps."""
    critical_fields = ["revenue", "net_profit", "ebitda", "total_debt", "net_worth", "total_assets"]
    missing = [f for f in critical_fields if financials.get(f) is None]

    if not missing:
        return financials

    print(f"\n  ⚠️  Missing fields: {missing}")
    print(f"  🌐 Searching web to fill gaps...")

    company = financials.get("company_name", "")
    year = financials.get("year", "")
    if not company:
        return financials

    from src.research import fetch_missing_financials
    web_data = fetch_missing_financials(company, year, missing)

    filled_count = 0
    for field in missing:
        if web_data and web_data.get(field) is not None:
            financials[field] = web_data[field]
            print(f"  ✅ Filled {field}: {web_data[field]} (from web)")
            filled_count += 1

    if filled_count > 0:
        financials = post_process_financials(financials)

    return financials


def fetch_financials_from_web(company_name: str, year: str = None) -> dict:
    """
    Fetch ALL financial data for a company purely from web searches.
    Used when no PDF is uploaded — the online-only path.
    """
    from src.research import search_web
    from src.llm_client import smart_llm_call

    if not year:
        year = "latest annual"

    print(f"\n🌐 Fetching financials from web for: {company_name} ({year})")
    print("=" * 50)

    # ── Run multiple targeted searches ──
    search_queries = [
        f"{company_name} annual results {year} revenue net profit EBITDA crores standalone",
        f"{company_name} balance sheet {year} total assets net worth shareholders equity crores",
        f"{company_name} {year} long term borrowings short term borrowings total debt crores",
        f"{company_name} {year} profit before tax depreciation finance costs crores standalone",
        f"{company_name} financial highlights {year} key financial ratios",
        f"site:screener.in OR site:trendlyne.com OR site:moneycontrol.com {company_name} financials",
    ]

    all_content = ""
    for query in search_queries:
        print(f"  🔍 Searching: {query[:70]}...")
        results = search_web(query, max_results=5, search_depth="advanced")
        for r in results:
            all_content += f"\nSource: {r.get('title', '')}\n{r.get('content', '')}\n---\n"

    if not all_content.strip():
        print("  ❌ No web results found")
        return {"error": "No financial data found online", "company_name": company_name}

    print(f"  📄 Collected {len(all_content)} characters from web searches")

    # ── Ask LLM to extract structured financials ──
    prompt = f"""You are an expert Indian financial analyst. Based on the web search results below,
extract key financial figures for {company_name} for {year}.

CRITICAL RULES:
1. ALWAYS prefer STANDALONE financial statements over Consolidated.
2. All numeric values MUST be in Indian Rupees CRORES (₹ Cr). Convert if needed.
3. Revenue = Revenue from Operations ONLY, NOT Total Income.
4. Return ONLY a single valid JSON object. No text before or after.
5. If a field cannot be found, set it to null.

JSON structure:
{{
  "company_name": "{company_name}",
  "year": "string (e.g. 2024-25)",
  "unit_detected": "Crores",
  "statement_type": "Standalone",
  "revenue": number or null,
  "net_profit": number or null,
  "profit_before_tax": number or null,
  "depreciation": number or null,
  "finance_costs": number or null,
  "ebitda": number or null,
  "long_term_borrowings": number or null,
  "short_term_borrowings": number or null,
  "total_debt": number or null,
  "total_assets": number or null,
  "net_worth": number or null
}}

WEB SEARCH RESULTS:
{all_content[:10000]}"""

    raw, model_used = smart_llm_call(prompt)
    print(f"  🤖 Model used: {model_used}")

    result = safe_parse_json(raw)
    if result:
        # Ensure company_name is set
        result["company_name"] = result.get("company_name") or company_name
        result["data_source"] = "web"
        result = post_process_financials(result)
        result = fill_missing_with_web(result)
        print(f"  ✅ Web financials extracted successfully")
        return result

    # ── Retry with strict prompt ──
    print("  ⚠️  Parse failed — retrying with strict prompt...")
    strict_prompt = f"""Return ONLY a JSON object. No text before or after. No markdown.
Extract financial data for {company_name} ({year}).
All values in Crores. Set unknown fields to null.

Fields: company_name, year, unit_detected, statement_type,
revenue, net_profit, profit_before_tax, depreciation, finance_costs,
ebitda, long_term_borrowings, short_term_borrowings, total_debt,
total_assets, net_worth

WEB DATA:
{all_content[:5000]}"""

    raw2, model_used2 = smart_llm_call(strict_prompt)
    print(f"  🤖 Retry model: {model_used2}")

    result2 = safe_parse_json(raw2)
    if result2:
        result2["company_name"] = result2.get("company_name") or company_name
        result2["data_source"] = "web"
        result2 = post_process_financials(result2)
        result2 = fill_missing_with_web(result2)
        print(f"  ✅ Web financials extracted on retry")
        return result2

    print("  ❌ Failed to extract financials from web")
    return {"error": "Could not extract financials from web", "company_name": company_name}


def build_extraction_prompt(combined: str) -> str:
    return f"""You are an expert financial analyst reviewing a company's annual report.
Extract key financial figures from the text below.

CRITICAL RULES:
1. ALWAYS prefer STANDALONE financial statements over Consolidated.
2. DO NOT DO ANY MATH OR UNIT CONVERSION. Extract the EXACT raw numbers as they appear in the text.
3. Detect the exact unit used in the document (Lakhs, Millions, or Crores) and output it in `unit_detected`.
4. Revenue = Revenue from Operations ONLY. NOT Total Income.
5. Return ONLY a single valid JSON object.
6. All numeric values must be plain numbers. No expressions, no text.

JSON structure:
{{
  "company_name": "string",
  "year": "string",
  "evidence_unit_string": "string",
  "unit_detected": "Millions or Lakhs or Crores",
  "statement_type": "Standalone or Consolidated",
  "revenue": number,
  "net_profit": number,
  "profit_before_tax": number,
  "depreciation": number,
  "finance_costs": number,
  "ebitda": number,
  "long_term_borrowings": number,
  "short_term_borrowings": number,
  "total_debt": number,
  "total_assets": number,
  "net_worth": number
}}

TEXT:
{combined[:12000]}"""


def extract_financials_with_groq(text: str) -> dict:
    from src.llm_client import smart_llm_call

    pnl_keywords = [
        "revenue from operations", "other income", "total income",
        "profit before tax", "profit after tax", "depreciation",
        "finance costs", "tax expense", "crore", "million", "lakh"
    ]
    bs_keywords = [
        "equity and liabilities", "sources of funds",
        "long-term borrowings", "short-term borrowings",
        "total assets", "net worth", "shareholders fund",
        "non-current assets", "current assets", "crore", "million", "lakh"
    ]

    print("  Finding P&L pages...")
    pnl_text = find_section_pages(text, pnl_keywords, top_n=3)
    print(f"  P&L text: {len(pnl_text)} characters")

    print("  Finding Balance Sheet pages...")
    bs_text = find_section_pages(text, bs_keywords, top_n=3)
    print(f"  Balance Sheet text: {len(bs_text)} characters")

    combined = f"=== PROFIT & LOSS ===\n{pnl_text}\n\n=== BALANCE SHEET ===\n{bs_text}"
    print(f"  Total sending to LLM: {len(combined)} characters")

    prompt = build_extraction_prompt(combined)

    # ── Attempt 1: Normal call ──
    raw, model_used = smart_llm_call(prompt)
    print(f"  Model used: {model_used}")

    result = safe_parse_json(raw)
    if result:
        result = post_process_financials(result)
        result = fill_missing_with_web(result)
        return result

    # ── Attempt 2: Strict retry with smaller text ──
# ── Attempt 2: Strict retry with smaller text ──
    print("  ⚠️  Parse failed — retrying with strict prompt...")
    strict_prompt = f"""Return ONLY a JSON object. No text before or after.
No comments inside JSON. No markdown. Just pure JSON.

Extract for STANDALONE statements only:
company_name, year, evidence_unit_string, unit_detected, statement_type,
revenue, net_profit, profit_before_tax, depreciation, finance_costs,
ebitda, long_term_borrowings, short_term_borrowings, total_debt,
total_assets, net_worth

DO NOT CONVERT UNITS. Extract exact raw numbers as they appear in text.

TEXT: {combined[:4000]}"""

    raw2, model_used2 = smart_llm_call(strict_prompt)
    print(f"  Retry model: {model_used2}")

    result2 = safe_parse_json(raw2)
    if result2:
        result2 = post_process_financials(result2)
        result2 = fill_missing_with_web(result2)
        return result2

    print("  ❌ Both attempts failed")
    return {"error": "Could not parse response", "raw": raw[:300]}


# ---- Quick Test ----
if __name__ == "__main__":
    test_path = "uploads/test.pdf"
    if os.path.exists(test_path):
        print("Step 1: Extracting text from PDF...")
        text = extract_text_from_pdf(test_path)
        print(f"Extracted {len(text)} characters\n")
        print("Step 2: Extracting financials...")
        financials = extract_financials_with_groq(text)
        print("--- Extracted Financials ---")
        for k, v in financials.items():
            print(f"{k}: {v}")
    else:
        print("Place a PDF in uploads/test.pdf")