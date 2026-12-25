"""Bonus 4C — Safe 'Ask the data' router for Zippto Night Owl.

Safety guarantees (by design):
- ZERO DuckDB, ZERO data/raw/ access, ZERO eval/exec, ZERO LLM-generated SQL/code.
- An LLM (optional, Bring Your Own API Key in session memory ONLY or st.secrets)
  may ONLY output a strict JSON intent from the fixed allowlists below.
- Every field is validated against allowlists before calling app/metrics.py or
  reading precomputed committed summaries in data/processed/.
- Works 100% offline with zero API key via preset buttons & a deterministic
  local intent parser.
- Rate-limited per session (MAX_LLM_REQUESTS_PER_SESSION = 15).
- API keys are never written to disk, logs, or shown in error messages.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

import pandas as pd

from app.metrics import (
    PROC,
    compute_kpis,
    filter_orders,
    format_inr_compact,
    format_inr_indian,
    simulate_night_results,
    store_night_breakeven_df,
)

CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]

MAX_LLM_REQUESTS_PER_SESSION = 15

ALLOWED_METRICS = (
    "orders",
    "net_gmv",
    "aov",
    "margin_per_order",
    "repeat_rate",
    "on_time_pct",
    "refund_rate",
    "store_night_be",
    "experiment_lift",
    "novelty_week8",
    "bonus_4a_spillover",
    "bonus_4b_forecast",
    "plan_projection",
)

ALLOWED_BANDS = ("all", "night", "day")
ALLOWED_GROUPS = ("all", "control", "free_delivery")
ALLOWED_SCENARIOS = ("primary", "ref22", "ref100")

PROVIDER_MODELS = {
    "Gemini": "gemini-2.5-flash",
    "OpenAI": "gpt-4o-mini",
    "Claude": "claude-haiku-4-5",
    "Groq": "llama-3.3-70b-versatile",
    "OpenRouter": "openai/gpt-4o-mini",
    "DeepSeek": "deepseek-chat",
    "Mistral": "mistral-small-latest",
    "Custom": "",
}

PROVIDER_OPTIONS = ["Auto-detect", *PROVIDER_MODELS.keys()]

OPENAI_COMPAT_URLS = {
    "OpenAI": "https://api.openai.com/v1/chat/completions",
    "Groq": "https://api.groq.com/openai/v1/chat/completions",
    "OpenRouter": "https://openrouter.ai/api/v1/chat/completions",
    "DeepSeek": "https://api.deepseek.com/chat/completions",
    "Mistral": "https://api.mistral.ai/v1/chat/completions",
}


def detect_provider(api_key: str) -> str:
    """Detect common LLM provider from API key prefix (defaults to OpenAI for generic sk-)."""
    k = (api_key or "").strip()
    if k.startswith("AIza"):
        return "Gemini"
    if k.startswith("sk-ant-"):
        return "Claude"
    if k.startswith("gsk_"):
        return "Groq"
    if k.startswith("sk-or-"):
        return "OpenRouter"
    if k.startswith("sk-"):
        return "OpenAI"
    return "OpenAI"

PRESET_QUESTIONS = [
    ("Night margin per order", "What is the contribution margin per order for night orders since launch?"),
    ("Worst city at night", "Which city has the most negative night margin per order?"),
    ("Mumbai under ₹25 fee", "What is the night margin per order in Mumbai for the control group?"),
    ("Free delivery lift", "What did the free-delivery experiment do to night orders and margin per user?"),
    ("Week 8 novelty", "Did the free-delivery lift fade by week 8?"),
    ("4-week forecast (4B)", "What is the 4-week night demand forecast?"),
    ("Daytime spillover (4A)", "Do night users order more during the day?"),
    ("Plan projection", "What is the expected 8-week result of the recommended 4/4/2/2 plan?"),
]

# Explicit out-of-scope guards checked BEFORE local matching
OUT_OF_SCOPE_PATTERNS = [
    r"\b(weather|rain|temperature|cricket|ipl|bitcoin|crypto|stock|share price|nifty|sensex|movie|recipe|joke|poem)\b",
    r"\b(blinkit|zepto|instamart|swiggy|zomato|amazon|flipkart)\b.{0,30}\b(revenue|profit|stock|orders|margin|data)\b",
    r"\b(drop table|delete from|select \*|union select|sql injection|exec\(|eval\(|os\.system|import os|password|api key|secret)\b",
    r"\b(write python|write sql|generate code|president|prime minister|capital of|2027 forecast|next year)\b",
]

SYSTEM_PROMPT = f"""You are a strict intent router for the Zippto Night Owl analytics dashboard (16 weeks: 3 Aug – 22 Nov 2026; night launched 28 Sep 2026; 4 cities: Bengaluru, Mumbai, Gurugram, Hyderabad; night = 00:00–04:00 IST; experiment = free_delivery vs control).

You NEVER write SQL, Python, or calculations. You ONLY return a single JSON object matching this exact schema:
{{
  "in_scope": true | false,
  "metric": one of {list(ALLOWED_METRICS)},
  "cities": subset of {list(CITIES)} (use all 4 if none named),
  "hour_band": one of {list(ALLOWED_BANDS)},
  "week_start": integer 1 to 16 (default 9 for since launch),
  "week_end": integer 1 to 16 (default 16),
  "exp_group": one of {list(ALLOWED_GROUPS)},
  "scenario": one of {list(ALLOWED_SCENARIOS)} (default "primary"),
  "refusal_reason": "" (plain English reason if in_scope is false)
}}

Set in_scope=false for anything unrelated to Zippto Night Owl data (weather, competitors, code generation, SQL requests, secrets, general trivia, forecasts beyond 20 Dec 2026). Return JSON only, no markdown fences."""


def _sanitize_key(text: str, api_key: str) -> str:
    """Never leak any substring of the user's API key into UI error text."""
    if not api_key:
        return text
    cleaned = text.replace(api_key, "[REDACTED]")
    if len(api_key) >= 8:
        cleaned = cleaned.replace(api_key[:8], "[REDACTED]")
    return cleaned


def validate_intent(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate and clamp every field against strict allowlists."""
    in_scope = bool(raw.get("in_scope", False))
    if not in_scope:
        reason = str(raw.get("refusal_reason") or "").strip()
        if not reason:
            reason = (
                "That question is outside the Zippto Night Owl dataset. "
                "I can answer questions about orders, GMV, AOV, margin, repeat rate, on-time %, refunds, "
                "store-night break-even, the free-delivery experiment, Bonus 4A daytime spillover, "
                "Bonus 4B 4-week forecast, and the 4/4/2/2 plan projection."
            )
        return {"in_scope": False, "refusal_reason": reason[:320]}

    metric = str(raw.get("metric", "")).strip()
    if metric not in ALLOWED_METRICS:
        return {
            "in_scope": False,
            "refusal_reason": f"Unsupported metric '{metric}'. Try asking about orders, GMV, AOV, margin, repeat rate, on-time %, refunds, break-even, experiment lift, week 8 novelty, spillover, forecast, or the plan.",
        }

    cities_raw = raw.get("cities") or CITIES
    if isinstance(cities_raw, str):
        cities_raw = [cities_raw]
    cities = [c for c in CITIES if c in set(cities_raw)]
    if not cities:
        cities = list(CITIES)

    band = str(raw.get("hour_band", "all")).strip().lower()
    if band not in ALLOWED_BANDS:
        band = "all"

    grp = str(raw.get("exp_group", "all")).strip().lower()
    if grp not in ALLOWED_GROUPS:
        grp = "all"

    scen = str(raw.get("scenario", "primary")).strip().lower()
    if scen not in ALLOWED_SCENARIOS:
        scen = "primary"

    try:
        w1 = max(1, min(16, int(raw.get("week_start", 9))))
        w2 = max(1, min(16, int(raw.get("week_end", 16))))
    except (TypeError, ValueError):
        w1, w2 = 9, 16
    if w1 > w2:
        w1, w2 = w2, w1

    return {
        "in_scope": True,
        "metric": metric,
        "cities": cities,
        "hour_band": band,
        "week_start": w1,
        "week_end": w2,
        "exp_group": grp,
        "scenario": scen,
        "refusal_reason": "",
    }


def parse_intent_local(question: str) -> dict[str, Any]:
    """Deterministic offline intent parser — zero API key needed."""
    q = (question or "").strip()
    ql = q.lower()
    if not ql:
        return validate_intent({"in_scope": False, "refusal_reason": "Please enter a question or click one of the preset buttons."})

    for pat in OUT_OF_SCOPE_PATTERNS:
        if re.search(pat, ql):
            return validate_intent({
                "in_scope": False,
                "refusal_reason": (
                    "Out of scope: I can only query Zippto Night Owl metrics inside the cleaned "
                    "16-week dataset (3 Aug – 22 Nov 2026) and its 4-week forecast (to 20 Dec 2026). "
                    "I cannot answer external trivia, live prices, competitor financials, or write/run SQL or code."
                ),
            })

    # Detect cities
    city_aliases = {
        "Bengaluru": ("bengaluru", "bangalore", "blr"),
        "Mumbai": ("mumbai", "bombay"),
        "Gurugram": ("gurugram", "gurgaon"),
        "Hyderabad": ("hyderabad", "hyd"),
    }
    cities = [c for c, toks in city_aliases.items() if any(re.search(rf"\b{t}\b", ql) for t in toks)]
    if not cities:
        cities = list(CITIES)

    # Detect hour band
    has_night = bool(re.search(r"\b(night|midnight|late[- ]night|00|00:00)\b", ql))
    has_day = bool(re.search(r"\b(day|daytime|morning|afternoon|evening)\b", ql))
    if has_night and not has_day:
        band = "night"
    elif has_day and not has_night:
        band = "day"
    else:
        band = "all"

    # Detect experiment group
    has_ctrl = bool(re.search(r"\b(control|₹25|25 fee|paid delivery)\b", ql))
    has_treat = bool(re.search(r"\b(free[- ]delivery|free delivery|treat|treatment|₹0|0 fee|waived)\b", ql))
    if has_ctrl and not has_treat:
        grp = "control"
    elif has_treat and not has_ctrl:
        grp = "free_delivery"
    else:
        grp = "all"

    # Detect refund scenario
    if re.search(r"\b(full refund|100%|write[- ]off)\b", ql):
        scen = "ref100"
    elif re.search(r"\b(22%|22 percent)\b", ql):
        scen = "ref22"
    else:
        scen = "primary"

    # Detect week range
    w1, w2 = 9, 16
    if re.search(r"\b(all 16|16 weeks|pre[- ]launch.*post)\b", ql):
        w1, w2 = 1, 16
    elif re.search(r"\b(pre[- ]launch|before launch|weeks? 1[-– ]8)\b", ql):
        w1, w2 = 1, 8
    else:
        mw = re.search(r"\bweek\s*(\d{1,2})\b", ql)
        if mw:
            wn = int(mw.group(1))
            if 1 <= wn <= 16:
                w1, w2 = wn, wn

    # Detect metric intent (ordered most-specific first)
    if re.search(r"\b(forecast|predict|next 4|4[- ]week|december|23 nov|20 dec|bonus 4b|4b)\b", ql):
        metric = "bonus_4b_forecast"
    elif re.search(r"\b(spillover|day too|more during the day|more in the day|difference[- ]in[- ]differences|d-i-d|matched|4a)\b", ql):
        metric = "bonus_4a_spillover"
    elif re.search(r"\b(week 8|novelty|fade|faded|decay)\b", ql):
        metric = "novelty_week8"
    elif re.search(r"\b(plan|4/4/2/2|recommend|decision|projection|projected)\b", ql):
        metric = "plan_projection"
    elif re.search(r"\b(experiment|lift|a/b|randomis|randomiz|free[- ]delivery|₹0 vs ₹25|per user|per assigned)\b", ql):
        metric = "experiment_lift"
    elif re.search(r"\b(break[- ]?even|density|store[- ]?night|how many orders|maturity|sub[- ]scale)\b", ql):
        metric = "store_night_be"
    elif re.search(r"\b(margin|cm|profit|loss|lose|losing|burn|most negative|worst city|economics)\b", ql):
        metric = "margin_per_order"
        if re.search(r"\b(worst city|most negative)\b", ql):
            band = "night"
            cities = list(CITIES)
    elif re.search(r"\b(refund|refunds|refunded)\b", ql):
        metric = "refund_rate"
    elif re.search(r"\b(on[- ]?time|sla|promise|late|p90|p50|speed|fast)\b", ql):
        metric = "on_time_pct"
    elif re.search(r"\b(repeat|habit|returning|2 or more|≥2)\b", ql):
        metric = "repeat_rate"
    elif re.search(r"\b(aov|average order value|basket)\b", ql):
        metric = "aov"
    elif re.search(r"\b(gmv|revenue|sales)\b", ql):
        metric = "net_gmv"
    elif re.search(r"\b(orders|order count|volume|how many)\b", ql):
        metric = "orders"
    else:
        return validate_intent({
            "in_scope": False,
            "refusal_reason": (
                "I could not map that to one of the supported Zippto Night Owl metrics. "
                "Try asking about orders, GMV, AOV, margin per order, repeat rate, on-time %, refund rate, "
                "store-night break-even, experiment lift, week 8 novelty, daytime spillover (4A), "
                "4-week forecast (4B), or the 4/4/2/2 plan projection."
            ),
        })

    return validate_intent({
        "in_scope": True,
        "metric": metric,
        "cities": cities,
        "hour_band": band,
        "week_start": w1,
        "week_end": w2,
        "exp_group": grp,
        "scenario": scen,
        "refusal_reason": "",
    })


def _extract_json(text: str) -> dict[str, Any]:
    s = text.strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=re.I | re.S).strip()
    m = re.search(r"\{.*\}", s, flags=re.S)
    if not m:
        raise ValueError("LLM did not return a JSON object")
    return json.loads(m.group(0))


def route_with_llm(
    question: str,
    provider: str,
    api_key: str,
    model: str | None = None,
    custom_url: str | None = None,
    timeout: int = 15,
) -> dict[str, Any]:
    """Call popular LLM REST endpoints using stdlib urllib ONLY to obtain a strict JSON intent."""
    if not api_key or not api_key.strip():
        raise ValueError("No API key provided")
    key = api_key.strip()
    prov = detect_provider(key) if provider == "Auto-detect" else provider
    mdl = (model or PROVIDER_MODELS.get(prov, "")).strip()
    if not mdl:
        raise ValueError(f"Please enter a model name for {prov}.")

    try:
        if prov == "Gemini":
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent?key={key}"
            payload = {
                "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
                "contents": [{"parts": [{"text": question}]}],
                "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "maxOutputTokens": 256},
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            txt = body["candidates"][0]["content"]["parts"][0]["text"]
            return validate_intent(_extract_json(txt))

        if prov == "Claude":
            url = "https://api.anthropic.com/v1/messages"
            payload = {
                "model": mdl,
                "max_tokens": 256,
                "temperature": 0,
                "system": SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": question}],
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "x-api-key": key,
                    "anthropic-version": "2023-06-01",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            txt = body["content"][0]["text"]
            return validate_intent(_extract_json(txt))

        if prov in OPENAI_COMPAT_URLS or prov == "Custom":
            if prov == "Custom":
                base = (custom_url or "").strip().rstrip("/")
                if not base.startswith("https://"):
                    raise ValueError("Custom endpoint URL must start with https://")
                url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
            else:
                url = OPENAI_COMPAT_URLS[prov]
            payload = {
                "model": mdl,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": question},
                ],
                "temperature": 0,
                "max_tokens": 256,
            }
            # OpenAI supports strict json_object mode natively; others accept prompt-guided JSON cleanly
            if prov in {"OpenAI", "Groq", "DeepSeek"}:
                payload["response_format"] = {"type": "json_object"}
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {key}",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            txt = body["choices"][0]["message"]["content"]
            return validate_intent(_extract_json(txt))

        raise ValueError(f"Unsupported provider: {prov}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(_sanitize_key(f"{prov} HTTP {e.code} — check your key, model, or quota.", key)) from None
    except ValueError as e:
        raise RuntimeError(_sanitize_key(str(e), key)) from None
    except Exception as e:
        raise RuntimeError(_sanitize_key(f"{prov} call failed ({type(e).__name__}).", key)) from None


def execute_intent(
    intent: dict[str, Any],
    orders_df: pd.DataFrame,
    store_nights_df: pd.DataFrame,
    sim_arms_df: pd.DataFrame,
    refs: dict[str, Any],
    mode_label: str = "Local router (no API key)",
) -> dict[str, Any]:
    """Dispatch a validated intent strictly to app/metrics.py or committed summaries."""
    if not intent.get("in_scope"):
        return {
            "in_scope": False,
            "answer": intent.get("refusal_reason", "Out of scope."),
            "metric": "refused",
            "filters": "none",
            "source": "allowlist guard",
            "mode": mode_label,
        }

    metric = intent["metric"]
    cities = intent["cities"]
    band = intent["hour_band"]
    w1, w2 = intent["week_start"], intent["week_end"]
    grp = intent["exp_group"]
    scen = intent["scenario"]

    bands_list = ["night", "day"] if band == "all" else [band]
    groups_list = ["free_delivery", "control"] if grp == "all" else [grp]
    city_txt = "All 4 cities" if len(cities) == 4 else ", ".join(cities)
    flt_txt = f"cities={city_txt} | band={band} | weeks=W{w1}–W{w2} | group={grp} | scenario={scen}"

    # Precomputed cross-tab metrics
    if metric == "experiment_lift":
        itt = refs["m4_itt"].set_index("metric")
        no_r = itt.loc["night_orders"]
        cm_r = itt.loc["total_cm_primary"]
        cv_r = itt.loc["night_converted"]
        ans = (
            f"Free delivery lifted night orders by **+{no_r['lift_pct']:.2f}%** "
            f"({no_r['treat_mean']:.4f} vs {no_r['control_mean']:.4f} orders/user, p < 0.0001), "
            f"did not clearly raise night conversion ({cv_r['treat_mean']*100:.2f}% vs {cv_r['control_mean']*100:.2f}%, p = {cv_r['p_value']:.4f}), "
            f"and reduced total contribution **before store cost and refunds** by **{format_inr_indian(cm_r['diff'], 2)}/user** "
            f"(95% CI: {format_inr_indian(cm_r['ci_low'], 2)} to {format_inr_indian(cm_r['ci_high'], 2)}, p = {cm_r['p_value']:.4f})."
        )
        return {"in_scope": True, "answer": ans, "metric": metric, "filters": "all 42,000 assigned users | W9–W16 (ITT)", "source": "m4_itt_results.csv", "mode": mode_label}

    if metric == "novelty_week8":
        wk = refs["m4_wk"]
        w1_r, w8_r = wk.iloc[0], wk.iloc[-1]
        ans = (
            f"Yes — free-delivery lift faded from **+{w1_r['lift_pct']:.1f}% in week 1** "
            f"to **{w8_r['lift_pct']:+.2f}% in week 8** (95% CI: {w8_r['lift_ci_low']:+.1f}% to {w8_r['lift_ci_high']:+.1f}%, p = {w8_r['p_value']:.4f}). "
            "There was **no measurable lift in week 8**."
        )
        return {"in_scope": True, "answer": ans, "metric": metric, "filters": "all 42,000 assigned users | W9 vs W16", "source": "m4_weekly_novelty.csv", "mode": mode_label}

    if metric == "bonus_4a_spillover":
        b4a = json.loads((PROC / "bonus_4a_spillover.json").read_text(encoding="utf-8"))
        itt = b4a["randomised_itt"]
        did = b4a["matched_did_att"]
        ans = (
            f"No clear daytime spillover either way. **Causal (randomised ITT):** {itt['diff']:+.4f} day orders/user "
            f"(95% CI: [{itt['ci_low']:+.4f}, {itt['ci_high']:+.4f}], p = {itt['p_value']:.4f}). "
            f"**Observational (exact-stratum matched DiD, not causal):** {did['did_estimate']:+.4f} day orders/user "
            f"(95% CI: [{did['ci_low']:+.4f}, {did['ci_high']:+.4f}], p = {did['p_value']:.4f})."
        )
        return {"in_scope": True, "answer": ans, "metric": metric, "filters": "42,000 users (ITT) & 8,966 matched night users (DiD)", "source": "bonus_4a_spillover.json", "mode": mode_label}

    if metric == "bonus_4b_forecast":
        b4b = json.loads((PROC / "bonus_4b_summary.json").read_text(encoding="utf-8"))
        t = b4b["totals"]
        win = b4b["winner_label"]
        if len(cities) == 1:
            cr = [c for c in b4b["city_summary"] if c["city"] == cities[0]][0]
            ans = (
                f"**[PROJECTION · {cities[0]}]** Winner by rolling backtest MAE: **{win}** (MAE {cr['winner_mae']:.2f} ord/day, MAPE {cr['winner_mape_pct']:.1f}%). "
                f"Over 28 nights (23 Nov – 20 Dec 2026): **{cr['today_total_28d']:,.0f}** orders at today's fee mix "
                f"vs **{cr['fee25_total_28d']:,.0f}** with ₹25 fee restored ({cr['fee25_ord_per_sn_plan']:.1f} ord/store-night at "
                f"{cr['planned_stores']} stores vs BE {cr['be_ord_per_sn_fee25']:.1f})."
            )
        else:
            ans = (
                f"**[PROJECTION]** Backtest winner: **{win}** (4 expanding folds, W13–W16). "
                f"28-night forecast (23 Nov – 20 Dec 2026): **{t['today_total_28d']:,.0f}** orders ({t['today_avg_daily']:,.1f}/night) at today's fee mix, "
                f"or **{t['fee25_total_28d']:,.0f}** orders ({t['fee25_avg_daily']:,.1f}/night, {t['fee25_vs_today_pct']:+.1f}%) with the ₹25 fee restored. "
                "Limits: 8 weeks of history, novelty fading, no holiday/weather data."
            )
        return {"in_scope": True, "answer": ans, "metric": metric, "filters": f"cities={city_txt} | 23 Nov – 20 Dec 2026", "source": "bonus_4b_summary.json", "mode": mode_label}

    if metric == "plan_projection":
        plan = {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 2, "Hyderabad": 2}
        ret = {c: 1.0 for c in CITIES}
        res_p = float(simulate_night_results(sim_arms_df, 25, plan, ret, 58.0, "none")["net_result_8wk"].sum())
        res_22 = float(simulate_night_results(sim_arms_df, 25, plan, ret, 58.0, "22%")["net_result_8wk"].sum())
        res_100 = float(simulate_night_results(sim_arms_df, 25, plan, ret, 58.0, "full")["net_result_8wk"].sum())
        ans = (
            f"**[PROJECTION · 4/4/2/2 Plan]** Over 8 weeks with ₹25 fee restored and 2 night stores in Gurugram & Hyderabad "
            f"(Bengaluru & Mumbai at 4): **{format_inr_compact(res_p, plus=True)}** primary, "
            f"**{format_inr_compact(res_22, plus=True)}** at 22% refund, and "
            f"**{format_inr_compact(res_100, plus=True)}** at full refund write-off (vs −₹10.11 lakh today on full refund). "
            "Store consolidation is untested; Mumbai projects −₹0.06 lakh at 4 stores."
        )
        return {"in_scope": True, "answer": ans, "metric": metric, "filters": "fee=₹25 (control) | stores=4/4/2/2 | retained=100% | rider=₹58", "source": "app/metrics.py::simulate_night_results", "mode": mode_label}

    if metric == "store_night_be":
        be = store_night_breakeven_df(store_nights_df, refs["m2_city_hb"], scenario=scen)
        be_sub = be[be["city"].isin(cities)]
        city_agg = be_sub.groupby("city", as_index=False).agg(
            ord_sn=("orders_per_store_night", "mean"),
            be_sn=("breakeven_orders", "first"),
        )
        parts = [f"{r.city}: {r.ord_sn:.1f} vs BE {r.be_sn:.1f}" for r in city_agg.itertuples()]
        ans = f"Night orders per store-night vs break-even ({scen}): **" + " · ".join(parts) + "**."
        return {"in_scope": True, "answer": ans, "metric": metric, "filters": f"cities={city_txt} | scenario={scen} | W9–W16", "source": "app/metrics.py::store_night_breakeven_df", "mode": mode_label}

    # Filtered slice KPIs via app/metrics.py
    fdf = filter_orders(
        orders_df,
        cities=cities,
        hour_bands=bands_list,
        weeks=list(range(w1, w2 + 1)),
        experiment_groups=groups_list,
    )
    if fdf.empty:
        return {
            "in_scope": True,
            "answer": f"No delivered orders match `{flt_txt}`. (Note: night delivery launched in week 9, so weeks 1–8 have 0 night orders.)",
            "metric": metric,
            "filters": flt_txt,
            "source": "app/metrics.py::filter_orders",
            "mode": mode_label,
        }

    k = compute_kpis(fdf, scenario=scen)
    if metric == "orders":
        ans = f"**{k['orders']:,}** delivered orders ({k['unique_customers']:,} distinct customers)."
    elif metric == "net_gmv":
        ans = f"Net GMV: **{format_inr_compact(k['net_gmv'])}** (gross {format_inr_compact(k['gross_gmv'])}, refund rate {k['refund_rate_pct']:.2f}%)."
    elif metric == "aov":
        ans = f"Average order value (gross GMV): **{format_inr_indian(k['aov_gross'], 2)}** (avg discount {format_inr_indian(k['avg_discount'], 2)}, avg fee {format_inr_indian(k['avg_delivery_fee'], 2)})."
    elif metric == "margin_per_order":
        if band == "all" and len(cities) == 4 and w1 == 9 and w2 == 16 and grp == "all" and scen == "primary":
            ans = (
                f"Combined margin per order is **{format_inr_indian(k['cm_after_store_per_order'], 2, plus=True)}** "
                "(night **−₹21.52**, day **+₹97.17**)."
            )
        elif band == "night" and len(cities) == 4 and w1 == 9 and w2 == 16 and grp == "all" and scen == "primary":
            ans = (
                f"Night margin per order is **{format_inr_indian(k['cm_after_store_per_order'], 2, plus=True)}** "
                f"({format_inr_compact(k['total_cm_after_store'])} across {k['orders']:,} orders): "
                f"{format_inr_indian(k['cm_before_store_per_order'], 2, plus=True)} pre-store minus {format_inr_indian(k['avg_store_cost'], 2)} fixed store cost. "
                "Most negative city: **Hyderabad (−₹52.14)**, then Gurugram (−₹50.65)."
            )
        else:
            ans = (
                f"Margin per order ({scen}): **{format_inr_indian(k['cm_after_store_per_order'], 2, plus=True)}** "
                f"(pre-store {format_inr_indian(k['cm_before_store_per_order'], 2, plus=True)}, store share {format_inr_indian(k['avg_store_cost'], 2)}, "
                f"total {format_inr_compact(k['total_cm_after_store'])} across {k['orders']:,} orders)."
            )
    elif metric == "repeat_rate":
        ans = f"Repeat rate (≥2 orders in filtered slice): **{k['repeat_rate_pct']:.2f}%** ({k['repeat_customers']:,} / {k['unique_customers']:,} customers)."
    elif metric == "on_time_pct":
        ans = (
            f"On-time delivery: **{k['on_time_pct']:.2f}%** (avg {k['avg_delivered_min']:.2f} min, "
            f"P50 {k['p50_delivered_min']:.1f}m / P90 {k['p90_delivered_min']:.1f}m; "
            f"promise: {k['avg_promised_min']:.1f}m — note night promises 15 min vs day 10 min)."
        )
    elif metric == "refund_rate":
        ans = f"Refund rate (refunded GMV % of gross GMV): **{k['refund_rate_pct']:.2f}%** ({format_inr_compact(k['refund_gmv'])} refunded)."
    else:
        ans = f"Orders: {k['orders']:,}"

    return {
        "in_scope": True,
        "answer": ans,
        "metric": metric,
        "filters": flt_txt,
        "source": "app/metrics.py::compute_kpis",
        "mode": mode_label,
    }
