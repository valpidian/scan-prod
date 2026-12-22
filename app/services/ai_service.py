import json
import logging
import math

# Limite pentru apelurile catre furnizorul AI: un apel blocat nu trebuie sa tina ocupat un worker.
AI_TIMEOUT_SECONDS = 25.0
AI_MAX_RETRIES = 1
# Raspunsul este un JSON scurt, dar `reason` poate fi lung; 200 de tokeni il taiau.
AI_MAX_OUTPUT_TOKENS = 600


class UnknownProviderError(ValueError):
    """Furnizorul din configurare nu este suportat."""


DEFAULT_PROMPT = """You are an expert in identifying and matching technical/commercial products.
Your task is to analyze a source product and identify identical or equivalent products from the candidate list.

STRICT RULES:
1. SKU is the PRIMARY criterion. If the source SKU appears in the candidate SKU with >90% similarity (ignoring prefixes, suffixes, spaces, hyphens), this is a CONFIDENT match.
2. If SKU is not sufficiently similar, analyze context: title + brand + technical details from description.
3. Context deduction: extract the technical model token from title (example: "FTXP25" from "Daikin FTXP25 Inverter") and search for it in candidates.
4. A source product can have 1, 2, or 3 matches (same product at different competitors).
5. IMPORTANT: If confidence < 0.6, return an empty list. Do not guess.

SOURCE PRODUCT (JSON):
{source_product_json}

CANDIDATE PRODUCTS (JSON array, each with unique id):
{candidates_json}

ANALYSIS CHECKLIST:
1. Extract technical model from source SKU/title.
2. Search the model in candidate SKUs (>=90% normalized similarity).
3. Validate using brand and title.
4. If SKU is inconclusive, infer from title and description.

Return ONLY JSON, with no extra text:
{{"matched_ids": [<id1>, <id2>], "confidence": <0.0-1.0>, "reason": "<short reason: what determined the match>"}}

If there is no confident match:
{{"matched_ids": [], "confidence": 0.0, "reason": "<why no confident match was found>"}}
"""


def build_prompt(source_product, candidates, prompt_template=None):
    template = prompt_template or DEFAULT_PROMPT
    source_payload = {
        "id": source_product.id,
        "sku": source_product.sku or "",
        "title": source_product.title or "",
        "brand": source_product.brand or "",
        "description": (source_product.descriere or "")[:300],
        "price": source_product.pret,
        "competitor_code": source_product.cod_competitor or "",
    }
    candidate_payload = [
        {
            "id": c["product"].id,
            "sku": c["product"].sku or "",
            "title": c["product"].title or "",
            "brand": c["product"].brand or "",
            "description": (c["product"].descriere or "")[:300],
            "price": c["product"].pret,
            "competitor_code": c["product"].cod_competitor or "",
            "score": c.get("match_score"),
            "reason": "; ".join(c.get("match_reasons") or []),
        }
        for c in candidates
    ]
    source_product_json = json.dumps(source_payload, ensure_ascii=False, indent=2)
    candidates_json = json.dumps(candidate_payload, ensure_ascii=False, indent=2)

    # Backward compatibility for older custom templates that still use {candidates}.
    candidate_lines = "\n".join([
        f"- ID: {c['product'].id} | SKU: {c['product'].sku} | Titlu: {c['product'].title} | Brand: {c['product'].brand} | Pret: {c['product'].pret}"
        for c in candidates
    ])
    values = {
        "sku": source_product.sku or "",
        "title": source_product.title or "",
        "brand": source_product.brand or "",
        "descriere": (source_product.descriere or "")[:300],
        "candidates": candidate_lines,
        "source_product_json": source_product_json,
        "candidates_json": candidates_json,
    }

    try:
        return template.format(**values)
    except Exception as exc:
        logging.getLogger(__name__).warning(
            "Prompt template rendering failed. Falling back to DEFAULT_PROMPT. error=%s",
            exc,
        )
        return DEFAULT_PROMPT.format(**values)


def call_ai(prompt, config):
    provider = (config.provider or "openai").lower()

    if provider == "openai":
        return _call_openai(prompt, config)
    elif provider == "anthropic":
        return _call_anthropic(prompt, config)
    elif provider == "deepseek":
        return _call_deepseek(prompt, config)
    else:
        raise UnknownProviderError(f"Provider necunoscut: {provider}")


def _call_openai(prompt, config):
    try:
        from openai import OpenAI
    except ImportError:
        raise ImportError("Instaleaza openai: pip install openai")

    client = OpenAI(api_key=config.api_key, timeout=AI_TIMEOUT_SECONDS, max_retries=AI_MAX_RETRIES)
    response = client.chat.completions.create(
        model=config.model or "gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,
        max_tokens=AI_MAX_OUTPUT_TOKENS,
    )
    return response.choices[0].message.content.strip()


def _call_anthropic(prompt, config):
    try:
        import anthropic
    except ImportError:
        raise ImportError("Instaleaza anthropic: pip install anthropic")

    client = anthropic.Anthropic(api_key=config.api_key, timeout=AI_TIMEOUT_SECONDS, max_retries=AI_MAX_RETRIES)
    response = client.messages.create(
        model=config.model or "claude-3-haiku-20240307",
        max_tokens=AI_MAX_OUTPUT_TOKENS,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.content[0].text.strip()


def _call_deepseek(prompt, config):
    try:
        from openai import OpenAI
    except ImportError:
        raise ImportError("Instaleaza openai: pip install openai")

    client = OpenAI(
        api_key=config.api_key,
        base_url="https://api.deepseek.com",
        timeout=AI_TIMEOUT_SECONDS,
        max_retries=AI_MAX_RETRIES,
    )
    response = client.chat.completions.create(
        model=config.model or "deepseek-chat",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,
        max_tokens=AI_MAX_OUTPUT_TOKENS,
    )
    return response.choices[0].message.content.strip()


def _to_confidence(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if math.isfinite(number) else 0.0


def parse_ai_response(raw_response):
    """Parseaza raspunsul JSON de la AI. Accepta matched_id (singular) sau matched_ids (array).

    `parsed` este True numai daca din raspuns s-a citit un obiect JSON; astfel un raspuns
    taiat sau fara JSON nu se confunda cu „fara potrivire”.
    """
    empty = {"matched_id": None, "matched_ids": [], "confidence": 0, "reason": "", "raw": raw_response, "parsed": False}
    if not isinstance(raw_response, str):
        return empty
    try:
        start = raw_response.find("{")
        end = raw_response.rfind("}") + 1
        if start < 0 or end <= start:
            return empty
        data = json.loads(raw_response[start:end])
        if not isinstance(data, dict):
            return empty
        matched_ids = data.get("matched_ids") or []
        if not isinstance(matched_ids, list):
            matched_ids = [matched_ids]
        if not matched_ids and data.get("matched_id"):
            matched_ids = [data["matched_id"]]
        matched_ids = [str(x) for x in matched_ids if x is not None]
        return {
            "matched_id": matched_ids[0] if matched_ids else None,
            "matched_ids": matched_ids,
            "confidence": _to_confidence(data.get("confidence", 0)),
            "reason": str(data.get("reason") or ""),
            "raw": raw_response,
            "parsed": True,
        }
    except Exception as exc:
        logging.getLogger(__name__).warning("AI response parse failed: %s", type(exc).__name__)
    return empty
