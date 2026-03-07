import os
from tavily import TavilyClient
from dotenv import load_dotenv
import json

load_dotenv()

tavily = TavilyClient(api_key=os.getenv("TAVILY_API_KEY"))


RED_FLAG_KEYWORDS = [
    "fraud", "scam", "ED raid", "CBI investigation", "NCLT",
    "insolvency", "wilful defaulter", "NPA", "bank fraud", "SFIO",
    "money laundering", "pledge invocation", "default", "penalty",
    "RBI penalty", "sebi penalty", "cheating", "arrested"
]


import re # Add this import at the top

def fetch_missing_financials(company_name: str, year: str, missing_fields: list) -> dict:
    """Searches the web to find specific missing financial fields."""
    
    # Build targeted queries for the specific missing fields
    queries = []
    
    balance_sheet_fields = {"total_assets", "net_worth", "long_term_borrowings", "short_term_borrowings", "total_debt"}
    pnl_fields = {"revenue", "net_profit", "profit_before_tax", "ebitda", "depreciation", "finance_costs"}
    
    missing_bs = [f for f in missing_fields if f in balance_sheet_fields]
    missing_pnl = [f for f in missing_fields if f in pnl_fields]
    
    if missing_bs:
        queries.append(f"{company_name} balance sheet {year} total assets net worth borrowings crores")
        queries.append(f"{company_name} annual report {year} shareholders equity total debt")
    if missing_pnl:
        queries.append(f"{company_name} profit loss statement {year} revenue EBITDA net profit crores")
    if not queries:
        queries.append(f"{company_name} financial results {year} {' '.join(missing_fields)}")
    
    all_results = []
    for query in queries:
        results = search_web(query, max_results=5, search_depth="advanced")
        all_results.extend(results)
    
    if not all_results:
        return {}
        
    combined = "\n".join([f"{r.get('title', '')}: {r.get('content', '')}" for r in all_results])
    
    prompt = f"""
    You are an expert Indian financial analyst. Extract the following missing financial fields for {company_name} for {year}.
    Fields to find: {', '.join(missing_fields)}.
    
    RULES:
    - Return ONLY a valid JSON object with the fields and their numeric values in CRORES (₹ Cr).
    - If values are in Millions, divide by 10 to convert to Crores.
    - If values are in Lakhs, divide by 100 to convert to Crores.
    - If a field is genuinely not found in the context, do not include it.
    - Prefer STANDALONE figures over Consolidated.
    - net_worth = Total Shareholders' Equity / Shareholders' Funds
    - total_debt = long_term_borrowings + short_term_borrowings
    - total_assets = Total Assets from the balance sheet
    
    Search Context:
    {combined[:6000]}
    """
    
    try:
        from src.llm_client import smart_llm_call
        from src.parser import safe_parse_json
        raw_response, model_used = smart_llm_call(prompt)
        print(f"  ✅ Fetched missing financials using {model_used}")
        
        # Use safe_parse_json instead of raw json.loads — handles markdown
        # wrappers, comments, trailing commas, and other LLM JSON quirks
        result = safe_parse_json(raw_response)
        if result:
            return result
        
        print(f"  ⚠️  Could not parse LLM response for missing financials")
        return {}
    except Exception as e:
        print(f"  ❌ Failed to fetch missing financials: {e}")
        return {}

def build_search_queries(company_name: str, promoter_name: str = None) -> list:
    """
    Build targeted search queries for the company.
    """
    queries = [
        f"{company_name} fraud case India",
        f"{company_name} NCLT insolvency",
        f"{company_name} RBI SEBI penalty",
        f"{company_name} NPA default bank",
        f"{company_name} court case litigation",
        f"{company_name} latest news 2024 2025",
    ]

    if promoter_name:
        queries.append(f"{promoter_name} fraud ED CBI")
        queries.append(f"{promoter_name} court case India")

    return queries


def search_web(query: str, max_results: int = 3, search_depth: str = "basic") -> list:
    """
    Search the web using Tavily and return results.
    """
    try:
        response = tavily.search(
            query=query,
            max_results=max_results,
            search_depth=search_depth
        )
        return response.get("results", [])
    except Exception as e:
        print(f"  Search error for '{query}': {e}")
        return []


def scan_for_red_flags(results: list) -> list:
    """
    Scan search results for red flag keywords.
    """
    flags = []
    for result in results:
        content = (result.get("content", "") + result.get("title", "")).lower()
        for keyword in RED_FLAG_KEYWORDS:
            if keyword.lower() in content:
                flags.append({
                    "keyword": keyword,
                    "source": result.get("url", ""),
                    "title": result.get("title", ""),
                    "excerpt": result.get("content", "")[:300]
                })
                break  # One flag per result is enough

    return flags


def deduplicate_red_flags(red_flags: list) -> list:
    """Remove duplicate red flags based on URL and similar titles."""
    seen_urls = set()
    seen_titles = set()
    unique = []

    for flag in red_flags:
        url = flag.get("source", "").strip().rstrip("/")
        # Normalize title for comparison — lowercase, strip whitespace
        title_key = flag.get("title", "").lower().strip()[:80]

        if url and url in seen_urls:
            continue
        if title_key and title_key in seen_titles:
            continue

        seen_urls.add(url)
        if title_key:
            seen_titles.add(title_key)
        unique.append(flag)

    removed = len(red_flags) - len(unique)
    if removed > 0:
        print(f"  🧹 Deduplication removed {removed} duplicate flag(s)")
    return unique


def validate_red_flags_with_llm(red_flags: list, company_name: str) -> list:
    """
    Use LLM to validate whether each red flag is a GENUINE risk to the company
    or a false positive (e.g., company is the victim, outcome was favorable).
    """
    if not red_flags:
        return []

    from src.llm_client import smart_llm_call

    # Build a numbered list of flags for the LLM
    flag_descriptions = ""
    for i, flag in enumerate(red_flags, 1):
        flag_descriptions += (
            f"\n{i}. Keyword: {flag['keyword']}\n"
            f"   Title: {flag.get('title', 'N/A')}\n"
            f"   Context: {flag.get('excerpt', 'N/A')[:200]}\n"
        )

    prompt = f"""You are a credit risk analyst evaluating **{company_name}** for a bank loan.

Below are potential red flags found from web searches. For EACH flag, determine:
- Is this a GENUINE credit risk for **{company_name}** specifically? (the company or its promoters did something wrong)
- Or is it a FALSE POSITIVE? Common false positives include:
  * The news is about a DIFFERENT company with a similar name (e.g., "Reliance Communications" vs "Reliance Industries" are completely different companies)
  * The company is the VICTIM of fraud (e.g., customers/workers defrauding the company)
  * The company CAUGHT or FOUGHT fraud (shows good governance)
  * A legal case was DISMISSED or resolved in the company's favor
  * The keyword match is coincidental / out of context

CRITICAL: Be very careful about entity confusion. "{company_name}" is the ONLY company being evaluated.
News about subsidiaries, sister companies, or similarly-named but different companies should be marked as false positives
UNLESS they directly involve {company_name} itself.

Return ONLY a valid JSON array. For each flag, return:
{{"index": number, "is_genuine": true/false, "reason": "brief explanation"}}

RED FLAGS TO VALIDATE:
{flag_descriptions}

Return ONLY the JSON array, no other text."""

    try:
        raw, model_used = smart_llm_call(prompt)
        print(f"  🧠 Red flag validation using {model_used}")

        # Parse the response
        import json as _json
        # Find the JSON array in the response
        start = raw.find('[')
        end = raw.rfind(']')
        if start == -1 or end == -1:
            print("  ⚠️  Could not parse LLM validation — keeping all flags")
            return red_flags

        validations = _json.loads(raw[start:end + 1])

        # Build a lookup of validation results
        validation_map = {}
        for v in validations:
            idx = v.get("index")
            if idx is not None:
                validation_map[idx] = v

        # Filter flags based on validation
        validated_flags = []
        for i, flag in enumerate(red_flags, 1):
            v = validation_map.get(i, {})
            is_genuine = v.get("is_genuine", True)  # Default to keeping it if unclear
            reason = v.get("reason", "")

            if is_genuine:
                flag["validation"] = "confirmed"
                flag["validation_reason"] = reason
                validated_flags.append(flag)
                print(f"  ✅ Flag #{i} [{flag['keyword']}] CONFIRMED: {reason[:60]}")
            else:
                flag["validation"] = "false_positive"
                flag["validation_reason"] = reason
                print(f"  🗑️  Flag #{i} [{flag['keyword']}] FALSE POSITIVE: {reason[:60]}")

        print(f"  📊 Validation result: {len(validated_flags)}/{len(red_flags)} flags are genuine risks")
        return validated_flags

    except Exception as e:
        print(f"  ⚠️  LLM validation failed ({e}) — keeping all flags as-is")
        return red_flags


def filter_relevant_results(results: list, company_name: str) -> list:
    """Safely filters search results to ensure they mention the EXACT company."""
    suffixes = ["limited", "ltd", "corporation", "corp", "inc", "company"]
    clean_name = company_name.lower()
    
    # Safely remove suffixes using regex word boundaries
    for suffix in suffixes:
        clean_name = re.sub(rf'\b{suffix}\b', '', clean_name).strip()
        
    # Keep words > 1 char (preserves "HP", "BF")
    company_words = [w for w in clean_name.split() if len(w) > 1]
    
    # Fallback if name was entirely stripped
    if not company_words:
        company_words = [company_name.lower().split()[0]]

    # Build the full company phrase for strict matching
    full_phrase = " ".join(company_words)  # e.g. "reliance industries"
        
    relevant = []
    for result in results:
        content = (result.get("title", "") + " " + result.get("content", "")).lower()
        
        # STRICT: If company name has 2+ words, require the full phrase
        # This prevents "Reliance Communications" matching "Reliance Industries"
        if len(company_words) >= 2 and full_phrase in content:
            relevant.append(result)
        # For single-word company names, require that word
        elif len(company_words) == 1 and company_words[0] in content:
            relevant.append(result)
        # FALLBACK: If full phrase not found, check if ALL words appear (not just any)
        elif len(company_words) >= 2 and all(word in content for word in company_words):
            relevant.append(result)
        else:
            print(f"  🗑️  Filtered out irrelevant result: {result.get('title','')[:60]}")

    return relevant


def summarize_research_with_groq(all_results: list, company_name: str) -> str:
    """
    Ask Groq to summarize all research findings.
    """
    # Combine all results into one text
    combined = ""
    for r in all_results:
        combined += f"\nTitle: {r.get('title', '')}\n"
        combined += f"Content: {r.get('content', '')[:300]}\n"
        combined += f"URL: {r.get('url', '')}\n"
        combined += "---"

    prompt = f"""
You are a credit risk analyst. Based on the web search results below about {company_name},
write a short risk summary (5-8 lines).

Mention:
- Any legal or regulatory issues found
- Any financial stress signals
- Any promoter related concerns
- Overall risk level: LOW / MEDIUM / HIGH

If nothing concerning is found, say "No major red flags found in secondary research."

SEARCH RESULTS:
{combined[:6000]}

Write only the summary, no extra formatting.
"""

    from src.llm_client import smart_llm_call
    try:
        summary, model_used = smart_llm_call(prompt)
        print(f"  ✅ Research summarized using {model_used}")
        return summary
    except Exception as e:
        print(f"  ❌ Failed to summarize research: {e}")
        return "Unable to generate risk summary — all LLM providers were unavailable."


def sort_red_flags_by_severity(red_flags: list) -> list:
    """Sort red flags from most serious to least serious."""
    
    HIGH   = ["fraud", "ed raid", "cbi", "arrested", "money laundering", 
               "sfio", "wilful defaulter"]
    MEDIUM = ["nclt", "insolvency", "npa", "bank fraud", "default"]
    LOW    = ["penalty", "fine", "litigation", "court case"]

    def severity_score(flag):
        kw = flag["keyword"].lower()
        if any(h in kw for h in HIGH):   return 0  # Sort first
        if any(m in kw for m in MEDIUM): return 1
        return 2                                     # LOW sorts last

    return sorted(red_flags, key=severity_score)

def run_research_agent(company_name: str, promoter_name: str = None) -> dict:
    """
    Main function — runs the full research agent.
    """
    print(f"\n🔍 Starting Research Agent for: {company_name}")
    print("=" * 50)

    queries = build_search_queries(company_name, promoter_name)
    all_results = []
    all_flags = []

    for query in queries:
        print(f"  Searching: {query}")
        results = search_web(query)
        all_results.extend(results)

    print(f"\n  Total results collected: {len(all_results)}")

    # Filter FIRST
    all_results = filter_relevant_results(all_results, company_name)
    print(f"  Relevant results after filtering: {len(all_results)}")

    # Scan for red flags AFTER filtering
    for result in all_results:
        flags = scan_for_red_flags([result])
        if flags:
            print(f"  ⚠️  Red flag found: {flags[0]['keyword']} — {result.get('title','')[:50]}")
            all_flags.extend(flags)

    print(f"  Total raw red flags found: {len(all_flags)}")

    # Deduplicate flags (remove same URL / same title)
    all_flags = deduplicate_red_flags(all_flags)
    print(f"  Unique flags after dedup: {len(all_flags)}")

    # Validate flags with LLM (remove false positives)
    if all_flags:
        print("\n  🧠 Validating red flags with LLM...")
        all_flags = validate_red_flags_with_llm(all_flags, company_name)
        print(f"  Genuine flags after validation: {len(all_flags)}")

    print("\n  Summarizing with Groq...")
    summary = summarize_research_with_groq(all_results, company_name)

    all_flags = sort_red_flags_by_severity(all_flags)  

    return {
        "company_name": company_name,
        "total_sources_searched": len(all_results),
        "red_flags": all_flags,
        "risk_summary": summary,
        "raw_results": all_results
    }


# ---- Quick Test ----
if __name__ == "__main__":
    result = run_research_agent(
        company_name="BF Utilities Limited",
        promoter_name="B N Kalyani"  # From the annual report we parsed
    )

    print("\n" + "=" * 50)
    print("📋 RESEARCH REPORT")
    print("=" * 50)
    print(f"Sources searched: {result['total_sources_searched']}")

    print(f"\n⚠️  Red Flags ({len(result['red_flags'])}):")
    if result['red_flags']:
        for flag in result['red_flags']:
            print(f"  - [{flag['keyword'].upper()}] {flag['title']}")
            print(f"    Source: {flag['source']}")
    else:
        print("  None found")

    print(f"\n📊 Risk Summary:")
    print(result['risk_summary'])