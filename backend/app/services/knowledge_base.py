import json
import re
from functools import cache
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from app.models.design import Design
from app.schemas.chat import IPReuseDecision, KnowledgeBaseMatch
from app.schemas.knowledge_base import EnrichedIPAsset, Sky130Library
from app.schemas.requirements import RequirementsAnalysisResult

_KB_PATH = Path(__file__).resolve().parents[1] / "data" / "reference_ic_kb.json"


@cache
def sky130_library() -> Sky130Library:
    path = _KB_PATH.with_name("sky130_rules.json")
    return Sky130Library.model_validate_json(path.read_bytes())


def _load_reference_kb() -> list[dict]:
    if not _KB_PATH.exists():
        return []
    return json.loads(_KB_PATH.read_text(encoding="utf-8"))


def get_ip_asset(design_id: str) -> Optional[EnrichedIPAsset]:
    """Return a validated EnrichedIPAsset by ID (e.g. 'IC01'), or None."""
    for item in _load_reference_kb():
        if item.get("design_id") == design_id:
            library = sky130_library()
            candidate = library.circuits.get(design_id)
            return EnrichedIPAsset(
                **item,
                sky130_candidate=candidate,
                sky130_profile=library.profile if candidate else None,
            )
    return None


def _normalize_type(value: str) -> str:
    return re.sub(r"\b(?:op[- \u2010-\u2015]?amp|operational amplifier)\b", "op-amp", value.lower())


def search_knowledge_base(
    db: Session,
    reqs: Optional[RequirementsAnalysisResult] = None,
    query_text: str = "",
    exclude_design_id: Optional[str] = None,
) -> IPReuseDecision:
    """Search persisted designs in SQLite for reusable IP/IC blocks and rank matches."""
    candidates = db.query(Design).all()
    matches: list[KnowledgeBaseMatch] = []

    target_ctype = _normalize_type((reqs.circuit_type or "") if reqs else query_text)
    # A named sub-block (e.g. a mirror load) is not the requested circuit.
    allow_keyword_search = not reqs or not target_ctype or target_ctype == "analog"
    target_pdk = (reqs.pdk_name or "").lower() if reqs else ""
    target_vdd = (reqs.supply_voltage or "").lower() if reqs else ""

    for d in candidates:
        if exclude_design_id and d.id == exclude_design_id:
            continue

        d_ctype = _normalize_type(d.circuit_type or "")
        d_name = (d.design_name or "").lower()
        d_reqs = d.requirements_json or {}
        d_pdk = str(d_reqs.get("pdk_name") or "").lower()
        d_vdd = str(d_reqs.get("supply_voltage") or "").lower()

        score = 0.0
        reusable: list[str] = []
        mods: list[str] = []
        gaps: list[str] = []

        if target_ctype and (target_ctype in d_ctype or d_ctype in target_ctype or target_ctype in d_name):
            score += 0.5
        elif allow_keyword_search and any(tok in d_ctype or tok in d_name for tok in ("amp", "ota", "ctle", "ldo", "bandgap") if tok in query_text.lower()):
            score += 0.4

        if score == 0.0:
            continue

        if target_pdk and d_pdk:
            if target_pdk == d_pdk:
                score += 0.25
            else:
                gaps.append(f"PDK mismatch: existing is {d_pdk}, requested is {target_pdk}.")
                mods.append("Port devices to target PDK.")

        if target_vdd and d_vdd:
            if target_vdd == d_vdd:
                score += 0.15
            else:
                gaps.append(f"Supply mismatch: existing is {d_vdd}, requested is {target_vdd}.")
                mods.append("Re-size bias and headroom for target supply.")

        arch = d.architecture_json or {}
        if arch.get("blocks"):
            reusable.extend(b["name"] for b in arch["blocks"][:4] if isinstance(b, dict) and "name" in b)
        if arch.get("sub_cells"):
            reusable.extend(s["name"] for s in arch["sub_cells"][:3] if isinstance(s, dict) and "name" in s)

        verif = d.verification_json or {}
        if verif.get("signoff_ready"):
            score += 0.1
            ev = "signoff_ready"
        elif (d.schematic_json or {}).get("approved"):
            ev = "schematic_approved"
        elif arch.get("approved"):
            ev = "architecture_approved"
        else:
            ev = "unverified"
            gaps.append("Existing design has not completed verification.")

        matches.append(
            KnowledgeBaseMatch(
                design_id=d.id,
                design_name=d.design_name,
                circuit_type=d.circuit_type,
                pdk_name=d_reqs.get("pdk_name"),
                supply_voltage=d_reqs.get("supply_voltage"),
                similarity_score=round(min(score, 1.0), 2),
                reusable_blocks=reusable,
                required_modifications=mods,
                compatibility_gaps=gaps,
                verification_evidence=ev,
            )
        )

    referenced_ids = set(re.findall(r"\bIC\d+\b", query_text.upper()))
    sky130 = target_pdk in {"sky130", "sky130a"} or (
        not target_pdk and re.search(r"\bsky130a?\b", query_text, re.I)
    )
    browse_sky130 = sky130 and not referenced_ids and query_text.strip().lower() in {"sky130", "sky130a"}
    for ref in _load_reference_kb():
        r_ctype = ref["circuit_type"].lower()
        r_name = ref["design_name"].lower()
        if ref["design_id"] in referenced_ids:
            score = 1.0
        elif browse_sky130:
            score = 0.25
        elif target_ctype and (target_ctype in r_ctype or r_ctype in target_ctype or target_ctype in r_name):
            score = 0.65
        elif allow_keyword_search and any(tok in r_ctype or tok in r_name for tok in ("amp", "op-amp", "ctle", "comparator", "oscillator", "mirror") if tok in query_text.lower()):
            score = 0.55
        else:
            continue

        candidate = sky130_library().circuits.get(ref["design_id"]) if sky130 else None
        if candidate:
            name = f"{candidate.design_name} (SKY130-Five-Circuits.pdf p. {candidate.source_page})"
            gaps = ["SKY130A simulation pending. " + sky130_library().profile.geometry_note]
        else:
            name = f"{ref['design_name']} (PDF pp. {ref['pages'][0]}-{ref['pages'][-1]})"
            gaps = [f"Reference uses {ref['pdk_name']} (educational Level 1); {ref['checks_still_required']}"]
        matches.append(
            KnowledgeBaseMatch(
                design_id=ref["design_id"],
                design_name=name,
                circuit_type=ref["circuit_type"],
                pdk_name=sky130_library().profile.process if candidate else ref["pdk_name"],
                supply_voltage=ref["supply_voltage"],
                similarity_score=score,
                reusable_blocks=ref["reusable_blocks"],
                required_modifications=[candidate.design_rules if candidate else ref["design_rules"]],
                compatibility_gaps=gaps,
                verification_evidence="simulation_pending" if candidate else ref["verification_evidence"],
            )
        )

    matches.sort(key=lambda m: m.similarity_score, reverse=True)

    if not matches:
        return IPReuseDecision(
            decision="NEW_DESIGN",
            rationale="No matching reusable IP found in the knowledge base; recommending a new design.",
            matches=[],
        )

    best = matches[0]
    if best.similarity_score >= 0.85 and not best.compatibility_gaps and best.verification_evidence == "signoff_ready":
        return IPReuseDecision(
            decision="REUSE",
            rationale=f"Design '{best.design_name}' matches topology, PDK, and supply with verified signoff.",
            recommended_source_design_id=best.design_id,
            matches=matches,
        )

    return IPReuseDecision(
        decision="MODIFY",
        rationale=f"Found similar IP '{best.design_name}' (score {best.similarity_score}); recommend deriving a modified revision to address: {', '.join(best.compatibility_gaps) or 'sizing/verification'}.",
        recommended_source_design_id=best.design_id,
        matches=matches,
    )
