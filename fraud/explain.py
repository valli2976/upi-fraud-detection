"""Readable reasons from SHAP values, optionally reworded by Gemini."""
import json
import logging
import os
import urllib.request

MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest")


def describe(feature: str, txn: dict) -> str:
    ratio = txn["amount"] / max(txn["user_avg_amount"], 1.0)
    return {
        "log_amount": f"transaction amount of Rs {txn['amount']:,.0f}",
        "amount_ratio": f"amount is {ratio:.1f}x the user's average",
        "hour_sin": f"time of day ({txn['hour']:02d}:00)",
        "hour_cos": f"time of day ({txn['hour']:02d}:00)",
        "new_device": "new device" if txn["new_device"] else "known device",
        "new_payee": "new payee" if txn["new_payee"] else "known payee",
        "txns_last_hour": f"{txn['txns_last_hour']} transactions in the last hour",
    }[feature]


def explain(txn: dict, score: float, contributions: list[dict]) -> tuple[str, str]:
    """Return (text, source). The LLM never changes the decision."""
    raised = list(dict.fromkeys(
        describe(c["feature"], txn) for c in contributions if c["impact"] > 0.01))[:4]
    fallback = ("Main factors raising the score: " + "; ".join(raised) + ".") if raised else (
        "No single factor stands out.")
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return fallback, "shap"
    prompt = ("In two simple sentences, explain to a fraud analyst why this payment "
              f"was marked. Use only these facts. Score: {score:.2f}. Factors: {raised}.")
    request = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
        data=json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            body = json.load(response)
        return body["candidates"][0]["content"]["parts"][0]["text"].strip(), "gemini"
    except Exception as error:  # an LLM outage must not break scoring
        logging.warning("Gemini call failed: %s", type(error).__name__)
        return fallback, "shap"
