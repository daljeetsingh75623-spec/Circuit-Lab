"""Conversational multi-turn Requirements agent with code-enforced validation."""

import json
import re
import time
from typing import Any, Optional

from app.services.llm_provider import LLMProvider, get_llm_provider
from app.services.requirements_analyzer import analyze_requirements

CTLE_REQUIRED = [
    "supply_voltage",
    "low_freq_gain_db",
    "min_peaking_db",
    "peak_freq_range",
]
OPAMP_REQUIRED = [
    "supply_voltage",
    "dc_gain_db",
    "bandwidth_hz",
    "load_capacitance",
    "phase_margin_deg",
]
LDO_REQUIRED = [
    "supply_voltage",
    "output_voltage",
    "load_current",
    "dropout_voltage",
    "load_capacitance",
]
OPTIONAL_FIELDS = ["pdk_name", "power_mw"]


def parse_voltage(val: Any) -> Optional[float]:
    if val is None:
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:mV|V)?", str(val), re.I)
    if not m:
        return None
    num = float(m.group(1))
    if "mv" in str(val).lower():
        num /= 1000.0
    return num if 0.3 <= num <= 12.0 else None


def check_pdk_supply_compatible(pdk: Optional[str], supply_v: Optional[float]) -> Optional[str]:
    if not pdk or supply_v is None:
        return None
    from app.services.compatibility import SKY130A_MAX_SUPPLY_V, resolve_pdk

    resolved = resolve_pdk(pdk)
    if resolved and resolved[0] == "SKY130A" and supply_v > SKY130A_MAX_SUPPLY_V:
        return f"Supply {supply_v} V exceeds sky130 nominal 1.8 V limit (max {SKY130A_MAX_SUPPLY_V} V)."
    return None


def required_fields_for(circuit_type: Optional[str]) -> list[str]:
    ct = (circuit_type or "").lower()
    if "ctle" in ct:
        return CTLE_REQUIRED
    if "op-amp" in ct or "opamp" in ct or "op amp" in ct:
        return OPAMP_REQUIRED
    if "ldo" in ct or "low-dropout" in ct:
        return LDO_REQUIRED
    return ["circuit_type", "supply_voltage"]


def available_pdks() -> list[str]:
    from app.services.compatibility import status as pdk_status
    st = pdk_status()
    opts = ["1. Generic (approximate)"]
    if st.get("pdk_available"):
        opts.append("2. SKY130A")
    opts.append(f"{len(opts) + 1}. Upload your own")
    return opts


def compute_missing_fields(reqs: dict[str, Any]) -> list[str]:
    """Code-only check for which required fields are still missing."""
    if not reqs.get("circuit_type"):
        return ["circuit_type", "supply_voltage", "pdk_name"]
    missing: list[str] = []
    for field in required_fields_for(reqs.get("circuit_type")):
        if field == "supply_voltage":
            if parse_voltage(reqs.get("supply_voltage")) is None:
                missing.append("supply_voltage")
        elif reqs.get(field) in (None, "", []):
            missing.append(field)
    if not reqs.get("pdk_name"):
        missing.append("pdk_name")
    return missing


def format_summary(reqs: dict[str, Any], sources: dict[str, str]) -> str:
    ordered = ["circuit_type"] + [
        k for k in reqs.keys() if k not in ("circuit_type", "pdk_name", "power_mw")
    ] + ["pdk_name", "power_mw"]
    lines = ["Requirements Summary:"]
    seen = set()
    for f in ordered:
        if f in seen:
            continue
        seen.add(f)
        val = reqs.get(f)
        if f == "pdk_name" and not val:
            val = "generic Level 1 models"
            src = "default"
        elif val is None:
            continue
        else:
            src = sources.get(f, "user")
        lines.append(f"- {f}: {val} ({src})")
    lines.append("Test limits: Verify all required specs under nominal PVT.")
    lines.append("Reply 'yes' or 'confirm' to proceed, or tell me what to change.")
    return "\n".join(lines)


def run_requirements_turn(
    user_text: str,
    history: list[dict[str, str]],
    state: dict[str, Any],
    provider: Optional[LLMProvider] = None,
) -> dict[str, Any]:
    """Run one conversational turn for Requirements using 1 LLM call + code validation."""
    llm = provider or get_llm_provider()
    reqs = dict(state.get("requirements") or {})
    sources = dict(state.get("sources") or {})
    pending_suggestions = dict(state.get("pending_suggestions") or {})
    summary_shown = bool(state.get("summary_shown", False))

    parsed = analyze_requirements(user_text).model_dump()
    changed = False
    for k in ("circuit_type", "supply_voltage", "pdk_name"):
        v = parsed.get(k)
        if v not in (None, "", [], {}) and not reqs.get(k):
            reqs[k] = v
            sources[k] = "user"
            changed = True

    if user_text.strip().lower() in {"1", "generic", "generic (approximate)", "generic_level1"}:
        reqs["pdk_name"] = "generic_level1"
        sources["pdk_name"] = "user"
        changed = True
    elif user_text.strip().lower() in {"2", "sky130", "sky130a"}:
        reqs["pdk_name"] = "sky130"
        sources["pdk_name"] = "user"
        changed = True

    missing_before = compute_missing_fields(reqs)
    confirmed = False
    reply = ""
    used_llm = False

    if not missing_before and summary_shown and user_text.strip().lower() in {
        "yes", "y", "confirm", "confirmed", "proceed", "ok", "okay", "sure", "go ahead"
    }:
        return {
            "state": {
                "requirements": reqs,
                "sources": sources,
                "pending_suggestions": pending_suggestions,
                "summary_shown": True,
            },
            "missing_fields": [],
            "confirmed": True,
            "reply": "Requirements confirmed. Proceeding to the next stage.",
            "used_llm": False,
        }

    if llm and llm.is_configured():
        system_prompt = (
            "You are Circuit Lab's analog IC design assistant. "
            "1. If the user asks a question, answer it in simple words, then return to the pending requirement. "
            "2. If a value is missing or the user is unsure ('I don't know'), offer 2-3 options with the trade-off of each, recommend one, and put the recommended value in `suggestions` (NOT `extracted`)—never save a suggestion until accepted. "
            "3. If a value looks unrealistic or conflicts with another, explain why and ask. "
            "4. Ask at most 1-2 questions per turn. Never re-ask a confirmed value. "
            "5. If the user changes a value, update only that one. "
            "6. Only set intent='confirm_summary' if summary_shown is true and user says yes/confirm. "
            "Return ONLY JSON: {intent, extracted, accepted_suggestions, suggestions, reply}."
        )
        user_prompt = json.dumps(
            {
                "user_message": user_text,
                "history": history[-6:],
                "collected": reqs,
                "pending_suggestions": pending_suggestions,
                "missing_required_fields": missing_before,
                "summary_shown": summary_shown,
            }
        )
        llm_res = None
        for attempt in range(3):
            try:
                llm_res = llm.extract_json(system_prompt, user_prompt)
                if llm_res is not None:
                    break
            except Exception:
                pass
            if attempt < 2:
                time.sleep(1.0 * (2**attempt))

        if isinstance(llm_res, dict):
            used_llm = True
            for k, v in (llm_res.get("extracted") or {}).items():
                if v not in (None, ""):
                    if k == "supply_voltage" and parse_voltage(v) is None:
                        continue
                    reqs[k] = v
                    sources[k] = "user"
                    changed = True
            for k in llm_res.get("accepted_suggestions") or []:
                if k in pending_suggestions:
                    reqs[k] = pending_suggestions.pop(k)
                    sources[k] = "accepted suggestion"
                    changed = True
            for k, v in (llm_res.get("suggestions") or {}).items():
                if v not in (None, ""):
                    pending_suggestions[k] = v
            reply = str(llm_res.get("reply") or "").strip()
            intent = str(llm_res.get("intent") or "provide_info")
        else:
            intent = "rate_limited"
            reply = "The LLM is temporarily rate-limited. Your progress is saved—please retry in a moment."
    else:
        intent = "fallback"

    if changed:
        summary_shown = False

    # Normalize supply aliases (vin, vdd, supply_V -> supply_voltage)
    alias_conflict = None
    supply_aliases = [k for k in ("supply_voltage", "vin", "vdd", "supply_V") if reqs.get(k) not in (None, "")]
    if supply_aliases:
        parsed_vals = {k: parse_voltage(reqs[k]) for k in supply_aliases}
        unique_nums = {v for v in parsed_vals.values() if v is not None}
        if len(unique_nums) > 1:
            alias_conflict = f"Conflicting supply values ({', '.join(f'{k}={reqs[k]}' for k in supply_aliases)}). Which supply voltage should I use?"
        elif "supply_voltage" not in reqs or reqs.get("supply_voltage") in (None, ""):
            first_k = supply_aliases[0]
            reqs["supply_voltage"] = reqs[first_k]
            sources["supply_voltage"] = sources.get(first_k, "user")

    compat_err = alias_conflict or check_pdk_supply_compatible(reqs.get("pdk_name"), parse_voltage(reqs.get("supply_voltage")))
    missing_after = compute_missing_fields(reqs)

    if compat_err:
        reply = f"{compat_err} Please adjust the supply voltage or PDK."
        summary_shown = False
    elif not missing_after:
        if summary_shown and (intent == "confirm_summary" or user_text.strip().lower() in {"yes", "confirm", "y"}):
            confirmed = True
            if not reply:
                reply = "Requirements confirmed. Proceeding to the next stage."
        else:
            summary_shown = True
            reply = format_summary(reqs, sources)
    elif not reply:
        reply = f"Please provide: {', '.join(missing_after[:2])}."

    return {
        "state": {
            "requirements": reqs,
            "sources": sources,
            "pending_suggestions": pending_suggestions,
            "summary_shown": summary_shown,
        },
        "missing_fields": missing_after,
        "confirmed": confirmed,
        "reply": reply,
        "used_llm": used_llm,
    }
