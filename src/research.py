import os
from tavily import TavilyClient
from groq import Groq
from dotenv import load_dotenv
import json

load_dotenv()

tavily = TavilyClient(api_key=os.getenv("TAVILY_API_KEY"))
groq = Groq(api_key=os.getenv("GROQ_API_KEY"))


RED_FLAG_KEYWORDS = [
    "fraud", "scam", "ED raid", "CBI investigation", "NCLT",
    "insolvency", "wilful defaulter", "NPA", "bank fraud", "SFIO",
    "money laundering", "pledge invocation", "default", "penalty",
    "RBI penalty", "sebi penalty", "cheating", "arrested"
]


import re # Add this import at the top

def fetch_missing_financials(company_name: str, year: str, missing_fields: list) -> dict:
    """Searches the web to find specific missing financial fields."""
    query = f"{company_name} financial results {year} {' '.join(missing_fields)}"
    results = search_web(query)
    
    if not results:
        return {}
        
    combined = "\n".join([f"{r.get('title', '')}: {r.get('content', '')}" for r in results])
    
    prompt = f"""
    Extract the following missing financial fields for {company_name} for {year}.
    Fields to find: {', '.join(missing_fields)}.
    Return ONLY a valid JSON object with the fields and their numeric values in Crores.
    If a field is not found, do not include it.
    
    Search Context:
    {combined[:4000]}
    """
    
    try:
        response = groq.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"}
        )
        return json.loads(response.choices[0].message.content.strip())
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


def search_web(query: str) -> list:
    """
    Search the web using Tavily and return results.
    """
    try:
        response = tavily.search(
            query=query,
            max_results=3,
            search_depth="basic"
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


def filter_relevant_results(results: list, company_name: str) -> list:
    """Safely filters search results to ensure they mention the company."""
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
        
    relevant = []
    for result in results:
        content = (result.get("title", "") + " " + result.get("content", "")).lower()
        
        # Check if ANY of the core company words appear (better heuristic)
        if any(word in content for word in company_words):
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

    response = groq.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "user", "content": prompt}]
    )

    return response.choices[0].message.content.strip()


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

    print(f"  Total red flags found: {len(all_flags)}")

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