import os
import time
import requests
from dotenv import load_dotenv

load_dotenv()

GROQ_MODELS = [
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
]

GEMINI_MODELS = [
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
    "gemini-2.5-flash-preview-05-20",
    "gemini-2.5-pro-preview-05-06",
]

# ── Rate-limit backoff config ──
GROQ_RATE_LIMIT_SLEEP = 2      # seconds to wait between Groq models on 429
GEMINI_RATE_LIMIT_SLEEP = 3    # seconds to wait between Gemini models on 429
OPENROUTER_RATE_LIMIT_SLEEP = 5


def _has_api_key(env_var: str) -> bool:
    """Check if an API key is set and non-empty."""
    val = os.getenv(env_var)
    return bool(val and val.strip())


def call_groq(prompt: str, model: str) -> str:
    from groq import Groq
    client = Groq(api_key=os.getenv("GROQ_API_KEY"))
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=2000
    )
    text = response.choices[0].message.content
    if not text or not text.strip():
        raise ValueError("Groq returned an empty response")
    return text.strip()


def call_gemini(prompt: str, model: str) -> str:
    import google.generativeai as genai
    genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
    gemini_model = genai.GenerativeModel(model)
    response = gemini_model.generate_content(prompt)

    # response.text raises ValueError if content was blocked by safety filters
    # Check candidates first to detect blocked responses gracefully
    if not response.candidates:
        raise ValueError("Gemini returned no candidates (content may have been blocked)")
    candidate = response.candidates[0]
    if hasattr(candidate, "finish_reason") and candidate.finish_reason not in (None, 1, "STOP"):
        raise ValueError(f"Gemini blocked response: finish_reason={candidate.finish_reason}")

    text = response.text  # safe now that we checked candidates
    if not text or not text.strip():
        raise ValueError("Gemini returned an empty response")
    return text.strip()


def call_openrouter(prompt: str, model: str) -> str:
    openrouter_key = os.getenv("OPENROUTER_API_KEY")
    response = requests.post(
        url="https://openrouter.ai/api/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {openrouter_key}",
            "Content-Type": "application/json"
        },
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}]
        },
        timeout=60
    )
    response.raise_for_status()
    data = response.json()
    text = data["choices"][0]["message"]["content"]
    if not text or not text.strip():
        raise ValueError("OpenRouter returned an empty response")
    return text.strip()


def is_rate_limit_error(e: Exception) -> bool:
    """Detect rate limit errors across providers."""
    error_str = str(e).lower()
    error_type = type(e).__name__.lower()

    # Precise signals — avoid overly broad terms like "retry" which match
    # urllib3.exceptions.RetryError and generic connection issues
    rate_limit_signals = [
        "rate_limit", "rate limit", "ratelimit",
        "429", "quota", "resource_exhausted", "resource exhausted",
        "resourceexhausted", "too many requests",
    ]
    return any(signal in error_str or signal in error_type
               for signal in rate_limit_signals)


def smart_llm_call(prompt: str) -> tuple:
    """
    Tries models in order:
    Groq → Gemini → OpenRouter (Free Llama 3)
    
    Returns: (response_text, model_used)
    """

    # ── Try Groq first ──
    if _has_api_key("GROQ_API_KEY"):
        for model in GROQ_MODELS:
            try:
                print(f"  🤖 Trying Groq: {model}...")
                result = call_groq(prompt, model)
                print(f"  ✅ Success: groq/{model}")
                return result, f"groq/{model}"
            except Exception as e:
                if is_rate_limit_error(e):
                    print(f"  ⚠️  Groq {model} rate limited — sleeping {GROQ_RATE_LIMIT_SLEEP}s...")
                    time.sleep(GROQ_RATE_LIMIT_SLEEP)
                else:
                    print(f"  ❌ Groq {model} error: {type(e).__name__}: {str(e)[:100]} — skipping...")
    else:
        print("  ⏭️  GROQ_API_KEY not set — skipping Groq...")

    # ── Try Gemini models ──
    if _has_api_key("GEMINI_API_KEY"):
        print("  🔄 Switching to Gemini...")
        for model in GEMINI_MODELS:
            try:
                print(f"  🤖 Trying Gemini: {model}...")
                result = call_gemini(prompt, model)
                print(f"  ✅ Success: gemini/{model}")
                return result, f"gemini/{model}"
            except Exception as e:
                if is_rate_limit_error(e):
                    print(f"  ⚠️  Gemini {model} rate limited — sleeping {GEMINI_RATE_LIMIT_SLEEP}s...")
                    time.sleep(GEMINI_RATE_LIMIT_SLEEP)
                else:
                    print(f"  ❌ Gemini {model} error: {type(e).__name__}: {str(e)[:100]} — skipping...")
    else:
        print("  ⏭️  GEMINI_API_KEY not set — skipping Gemini...")

    # ── Try OpenRouter (Free Tier) ──
    if _has_api_key("OPENROUTER_API_KEY"):
        print("  🔄 Switching to OpenRouter (Free Tier)...")
        free_model = "meta-llama/llama-3-8b-instruct:free"
        try:
            print(f"  🤖 Trying OpenRouter: {free_model}...")
            result = call_openrouter(prompt, free_model)
            print(f"  ✅ Success: openrouter/{free_model}")
            return result, f"openrouter/{free_model}"
        except Exception as e:
            if is_rate_limit_error(e):
                print(f"  ⚠️  OpenRouter rate limited — sleeping {OPENROUTER_RATE_LIMIT_SLEEP}s...")
                time.sleep(OPENROUTER_RATE_LIMIT_SLEEP)
            print(f"  ❌ OpenRouter {free_model} error: {type(e).__name__}: {str(e)[:100]}")
    else:
        print("  ⏭️  OPENROUTER_API_KEY not set — skipping OpenRouter...")

    raise Exception("❌ All LLM providers exhausted. Check your API keys and rate limits, then retry.")

# ── Quick Test ──
if __name__ == "__main__":
    response, model_used = smart_llm_call("Say: LLM fallback is working!")
    print(f"\nResponse: {response}")
    print(f"Model used: {model_used}")