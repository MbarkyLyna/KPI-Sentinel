"""Optional local LLM summary. Rejected if it states a number that is not in the facts."""
import json
import os
import re

import requests


def numbers(text: str) -> set:
    return {n.replace(",", "").rstrip(".") for n in re.findall(r"\d[\d,]*\.?\d*", text)}


def explain(facts: dict) -> dict:
    fallback = (f"On {facts['date']}, {facts['kpi']} was {facts['actual']}, against an expected "
                f"{facts['expected']}. Largest revenue movement by product: {facts['top_product']}; "
                f"by country: {facts['top_country']}.")
    prompt = ("Write 3 short sentences for a business manager using only these facts. Copy numbers "
              "exactly, compute nothing, and never claim causation.\n" + json.dumps(facts))
    try:
        r = requests.post(os.getenv("OLLAMA_URL", "http://localhost:11434") + "/api/generate",
                          json={"model": os.getenv("OLLAMA_MODEL", "granite4:3b"), "prompt": prompt,
                                "stream": False, "options": {"temperature": 0}}, timeout=120)
        r.raise_for_status()
        text = r.json()["response"].strip()
        if text and numbers(text) <= numbers(json.dumps(facts)):
            return {"text": text, "source": "local LLM, numbers verified"}
    except (requests.RequestException, KeyError, ValueError):
        pass
    return {"text": fallback, "source": "template"}
