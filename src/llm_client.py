import os
import time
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


def call_groq(prompt: str, model: str) -> str:
    from groq import Groq
    client = Groq(api_key=os.getenv("GROQ_API_KEY"))
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=2000
    )
    return response.choices[0].message.content.strip()


def call_gemini(prompt: str, model: str) -> str:
    import google.generativeai as genai
    genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
    gemini_model = genai.GenerativeModel(model)
    response = gemini_model.generate_content(prompt)
    return response.text.strip()


def is_rate_limit_error(e: Exception) -> bool:
    """Detect rate limit errors across Groq and Gemini."""
    error_str = str(e).lower()
    error_type = type(e).__name__.lower()

    rate_limit_signals = [
        "rate limit", "429", "quota", "resource exhausted",
        "resourceexhausted", "too many requests", "retry"
    ]
    return any(signal in error_str or signal in error_type
               for signal in rate_limit_signals)


def smart_llm_call(prompt: str) -> tuple:
    """
    Tries models in order:
    Groq 70B → Groq 8B → Gemini 2.0 Flash → Gemini 1.5 Flash
    → Gemini 1.5 Flash 8B → Gemini 1.5 Pro

    Returns: (response_text, model_used)
    """

    # ── Try Groq first ──
    for model in GROQ_MODELS:
        try:
            print(f"  🤖 Trying Groq: {model}...")
            result = call_groq(prompt, model)
            print(f"  ✅ Success: groq/{model}")
            return result, f"groq/{model}"
        except Exception as e:
            if is_rate_limit_error(e):
                print(f"  ⚠️  Groq {model} rate limited — skipping...")
            else:
                print(f"  ❌ Groq {model} error: {type(e).__name__} — skipping...")

    # ── Try Gemini models ──
    print("  🔄 Groq exhausted — switching to Gemini...")

    for model in GEMINI_MODELS:
        try:
            print(f"  🤖 Trying Gemini: {model}...")
            result = call_gemini(prompt, model)
            print(f"  ✅ Success: gemini/{model}")
            return result, f"gemini/{model}"
        except Exception as e:
            if is_rate_limit_error(e):
                print(f"  ⚠️  Gemini {model} rate limited — skipping...")
                time.sleep(2)
            else:
                print(f"  ❌ Gemini {model} error: {type(e).__name__}: {str(e)[:100]} — skipping...")

    raise Exception("❌ All models exhausted. Please wait and retry.")


# ── Quick Test ──
if __name__ == "__main__":
    response, model_used = smart_llm_call("Say: LLM fallback is working!")
    print(f"\nResponse: {response}")
    print(f"Model used: {model_used}")