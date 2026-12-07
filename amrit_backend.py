import os
import time
from datetime import datetime, timezone
from typing import Any, Optional

import requests
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="AMRIT AMR Surveillance Backend", version="3.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_credentials=False,
    allow_methods=["*"], allow_headers=["*"],
)

XMART_BASE = os.getenv("WHO_XMART_BASE", "https://xmart-api-public.who.int/DATA_")
CTA_TABLE = "RELAY_GLASS_AMR_CTA"
CACHE_TTL = int(os.getenv("GLASS_CACHE_TTL_SECONDS", "21600"))
TIMEOUT = int(os.getenv("WHO_XMART_TIMEOUT_SECONDS", "45"))
WHO_COUNTRY = "IND"
COUNTRY_NAMES = {
    "IND":"India", "USA":"United States", "GBR":"United Kingdom", "CAN":"Canada",
    "AUS":"Australia", "DEU":"Germany", "FRA":"France", "JPN":"Japan", "CHN":"China",
    "BRA":"Brazil", "ZAF":"South Africa", "SGP":"Singapore", "ARE":"United Arab Emirates",
    "SAU":"Saudi Arabia", "NGA":"Nigeria", "IDN":"Indonesia", "THA":"Thailand",
    "BGD":"Bangladesh", "PAK":"Pakistan", "NPL":"Nepal", "LKA":"Sri Lanka",
    "ITA":"Italy", "ESP":"Spain", "NLD":"Netherlands", "CHE":"Switzerland",
    "SWE":"Sweden", "NOR":"Norway", "MEX":"Mexico", "ARG":"Argentina",
    "COL":"Colombia", "NZL":"New Zealand"
}

def country_meta(iso3: str):
    code = (iso3 or WHO_COUNTRY).upper().strip()
    return code, COUNTRY_NAMES.get(code, code)
ICMR_REPORT_URL = "https://www.icmr.gov.in/icmrobject/uploads/Report/1763981012_icmramrsnannualreport2024.pdf"
ICMR_REPORT_PAGE = "https://www.icmr.gov.in/post/annual-report-antimicrobial-resistance-surveillance-and-research-network-jan-2024-dec-2024"

_cache: dict[str, tuple[float, Any]] = {}


def cache_get(key: str):
    item = _cache.get(key)
    if not item:
        return None
    ts, value = item
    if time.time() - ts > CACHE_TTL:
        return None
    return value


def cache_put(key: str, value: Any):
    _cache[key] = (time.time(), value)
    return value


def xmart_url(filters: str, columns: list[str]) -> str:
    encoded = requests.utils.quote(filters, safe="()' ,")
    return f"{XMART_BASE}/{CTA_TABLE}?$filter={encoded}&$select={','.join(columns)}"


def fetch_xmart(filters: str, columns: list[str]) -> list[dict[str, Any]]:
    url = xmart_url(filters, columns)
    r = requests.get(url, timeout=TIMEOUT, headers={"User-Agent": "AMRIT/3.0"})
    r.raise_for_status()
    payload = r.json()
    rows = payload.get("value", payload)
    if not isinstance(rows, list):
        raise RuntimeError("WHO XMART returned an unexpected response format.")
    return rows


def num(v):
    try:
        return float(v) if v is not None and str(v) != "" else None
    except Exception:
        return None


def year_num(v):
    try:
        return int(float(v))
    except Exception:
        return None


def normalize(s: Optional[str]) -> str:
    return " ".join(str(s or "").strip().lower().replace("–", "-").replace("—", "-").split())


def all_age_score(label: str) -> int:
    x = normalize(label)
    if x in {"all", "all ages", "total", "overall", "all age groups"}:
        return 3
    if "all" in x or "total" in x or "overall" in x:
        return 2
    return 0


FALLBACK_PATHOGENS = ["Acinetobacter baumannii","Campylobacter spp.","Enterobacter spp.","Enterococcus faecalis","Enterococcus faecium","Escherichia coli","Haemophilus influenzae","Klebsiella pneumoniae","Neisseria gonorrhoeae","Neisseria meningitidis","Pseudomonas aeruginosa","Salmonella spp.","Salmonella Typhi","Salmonella Paratyphi","Shigella spp.","Staphylococcus aureus","Streptococcus pneumoniae","Streptococcus pyogenes","Vibrio cholerae","Vibrio parahaemolyticus"]
FALLBACK_ANTIBIOTICS = ["Amikacin","Amoxicillin","Amoxicillin-clavulanic acid","Ampicillin","Azithromycin","Cefazolin","Cefepime","Cefixime","Cefotaxime","Ceftazidime","Ceftriaxone","Cefuroxime","Ciprofloxacin","Clindamycin","Chloramphenicol","Colistin","Daptomycin","Ertapenem","Erythromycin","Gentamicin","Imipenem","Levofloxacin","Linezolid","Meropenem","Methicillin","Minocycline","Nalidixic acid","Nitrofurantoin","Oxacillin","Penicillin","Piperacillin-tazobactam","Polymyxin B","Rifampicin","Tetracycline","Tigecycline","Trimethoprim-sulfamethoxazole","Vancomycin"]
FALLBACK_SPECIMENS = ["BLOOD","CSF","STOOL","URINE","RESPIRATORY","WOUND","GENITAL","OTHER"]
def fallback_catalog(error: str, iso3: str = "IND"):
    code, name = country_meta(iso3)
    return {"ok":True,"degraded":True,"country":name,"iso3":code,"source":"Selector fallback only — no resistance values","retrieved_at":datetime.now(timezone.utc).isoformat(),"pathogens":FALLBACK_PATHOGENS,"antibiotics":FALLBACK_ANTIBIOTICS,"specimens":FALLBACK_SPECIMENS,"years":[],"antibiotics_by_pathogen":{},"raw_resistance_rows":0,"warning":f"WHO GLASS catalog unavailable: {error}. Any resistance result still requires a successful WHO lookup."}

def glass_catalog(force: bool = False, iso3: str = "IND"):
    iso3, country_name = country_meta(iso3)
    key = f"glass_catalog:{iso3}"
    if not force:
        cached = cache_get(key)
        if cached is not None:
            return cached

    filters = (
        f"DIM_GEO_CODE_ISO3 eq '{iso3}' and "
        "IND_GRP_CODE in ('AMR_CTA_RESISTANT_IND')"
    )
    cols = [
        "DIM_TIME", "DIM_MEMBER_1_CODE", "DIM_MEMBER_2_CODE",
        "DIM_MEMBER_3_CODE", "DIM_MEMBER_4_CODE", "DIM_MEMBER_5_CODE",
        "IND_CODE", "VALUE_NUMERIC"
    ]
    raw = fetch_xmart(filters, cols)
    relevant = [r for r in raw if r.get("IND_CODE") == "PERCENTAGERESISTANCE"]

    pathogens = sorted({str(r.get("DIM_MEMBER_2_CODE")).strip() for r in relevant if r.get("DIM_MEMBER_2_CODE")})
    antibiotics = sorted({str(r.get("DIM_MEMBER_3_CODE")).strip() for r in relevant if r.get("DIM_MEMBER_3_CODE")})
    specimens = sorted({str(r.get("DIM_MEMBER_1_CODE")).strip() for r in relevant if r.get("DIM_MEMBER_1_CODE")})
    years = sorted({year_num(r.get("DIM_TIME")) for r in relevant if year_num(r.get("DIM_TIME")) is not None}, reverse=True)

    by_pathogen: dict[str, list[str]] = {}
    for p in pathogens:
        vals = sorted({str(r.get("DIM_MEMBER_3_CODE")).strip() for r in relevant if r.get("DIM_MEMBER_2_CODE") == p and r.get("DIM_MEMBER_3_CODE")})
        by_pathogen[p] = vals

    return cache_put(key, {
        "ok": True,
        "country": country_name,
        "iso3": iso3,
        "source": "WHO GLASS-AMR via WHO XMART public API",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "pathogens": pathogens,
        "antibiotics": antibiotics,
        "specimens": specimens,
        "years": years,
        "antibiotics_by_pathogen": by_pathogen,
        "raw_resistance_rows": len(relevant),
        "note": f"Catalog contains pathogen/antibiotic/specimen labels actually present for {country_name} in WHO GLASS AMR_CTA_RESISTANT_IND."
    })


def glass_lookup(pathogen: str, antibiotic: str, specimen: Optional[str] = None, force: bool = False, iso3: str = "IND"):
    iso3, country_name = country_meta(iso3)
    safe_p = pathogen.replace("'", "''")
    safe_a = antibiotic.replace("'", "''")
    parts = [
        f"DIM_GEO_CODE_ISO3 eq '{iso3}'",
        "IND_GRP_CODE in ('AMR_CTA_RESISTANT_IND')",
        f"DIM_MEMBER_2_CODE eq '{safe_p}'",
        f"DIM_MEMBER_3_CODE eq '{safe_a}'",
    ]
    if specimen:
        parts.append(f"DIM_MEMBER_1_CODE eq '{specimen.replace(chr(39), chr(39)*2)}'")
    filters = " and ".join(parts)
    cols = [
        "DIM_TIME", "DIM_MEMBER_1_CODE", "DIM_MEMBER_2_CODE", "DIM_MEMBER_3_CODE",
        "DIM_MEMBER_4_CODE", "DIM_MEMBER_5_CODE", "IND_CODE", "VALUE_NUMERIC"
    ]
    raw = fetch_xmart(filters, cols)
    rows = []
    for r in raw:
        if r.get("IND_CODE") != "PERCENTAGERESISTANCE":
            continue
        val = num(r.get("VALUE_NUMERIC"))
        yr = year_num(r.get("DIM_TIME"))
        if val is None or yr is None:
            continue
        rows.append({
            "year": yr,
            "specimen": r.get("DIM_MEMBER_1_CODE"),
            "pathogen": r.get("DIM_MEMBER_2_CODE"),
            "antibiotic": r.get("DIM_MEMBER_3_CODE"),
            "age_group": r.get("DIM_MEMBER_4_CODE"),
            "antibiotic_group": r.get("DIM_MEMBER_5_CODE"),
            "resistance_percent": val,
        })

    if not rows:
        return {
            "ok": True, "found": False, "country": country_name, "iso3": iso3, "pathogen": pathogen,
            "antibiotic": antibiotic, "specimen": specimen,
            "source": "WHO GLASS-AMR via WHO XMART public API", "observations": []
        }

    latest = max(r["year"] for r in rows)
    latest_rows = [r for r in rows if r["year"] == latest]
    preferred = sorted(latest_rows, key=lambda r: all_age_score(str(r.get("age_group") or "")), reverse=True)
    selected = preferred[0] if preferred and all_age_score(str(preferred[0].get("age_group") or "")) > 0 else None
    values = [r["resistance_percent"] for r in latest_rows]

    return {
        "ok": True,
        "found": True,
        "country": country_name,
        "iso3": iso3,
        "pathogen": pathogen,
        "antibiotic": antibiotic,
        "specimen": specimen,
        "latest_year": latest,
        "resistance_percent": selected["resistance_percent"] if selected else None,
        "resistance_range_percent": [min(values), max(values)] if values else None,
        "selected_age_group": selected.get("age_group") if selected else None,
        "latest_observations": latest_rows,
        "observations": sorted(rows, key=lambda r: r["year"], reverse=True),
        "source": "WHO GLASS-AMR via WHO XMART public API",
        "source_url": f"{XMART_BASE}/{CTA_TABLE}",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "interpretation_note": "Surveillance resistance percentage, not an individual-patient probability of treatment failure. If no all-age row is identifiable, AMRIT reports the observed range rather than inventing a single value."
    }


def glass_alternative_options(pathogen: str, antibiotic: str, specimen: Optional[str] = None, iso3: str = "IND"):
    """Return same-country/pathogen/specimen WHO GLASS observations for other antibiotics.

    These are surveillance comparisons only. They are deliberately not framed as
    patient-specific treatment recommendations.
    """
    iso3, country_name = country_meta(iso3)
    safe_p = pathogen.replace("'", "''")
    parts = [
        f"DIM_GEO_CODE_ISO3 eq '{iso3}'",
        "IND_GRP_CODE in ('AMR_CTA_RESISTANT_IND')",
        f"DIM_MEMBER_2_CODE eq '{safe_p}'",
    ]
    if specimen:
        parts.append(f"DIM_MEMBER_1_CODE eq '{specimen.replace(chr(39), chr(39)*2)}'")
    filters = " and ".join(parts)
    cols = [
        "DIM_TIME", "DIM_MEMBER_1_CODE", "DIM_MEMBER_2_CODE", "DIM_MEMBER_3_CODE",
        "DIM_MEMBER_4_CODE", "DIM_MEMBER_5_CODE", "IND_CODE", "VALUE_NUMERIC"
    ]
    raw = fetch_xmart(filters, cols)
    rows = []
    for r in raw:
        if r.get("IND_CODE") != "PERCENTAGERESISTANCE":
            continue
        val = num(r.get("VALUE_NUMERIC"))
        yr = year_num(r.get("DIM_TIME"))
        ab = str(r.get("DIM_MEMBER_3_CODE") or "").strip()
        if val is None or yr is None or not ab:
            continue
        rows.append({
            "year": yr,
            "antibiotic": ab,
            "resistance_percent": val,
            "age_group": r.get("DIM_MEMBER_4_CODE"),
            "antibiotic_group": r.get("DIM_MEMBER_5_CODE"),
        })

    if not rows:
        return {"ok": True, "found": False, "country": country_name, "iso3": iso3,
                "pathogen": pathogen, "specimen": specimen, "selected_antibiotic": antibiotic,
                "options": [], "source": "WHO GLASS-AMR via WHO XMART public API"}

    latest = max(r["year"] for r in rows)
    latest_rows = [r for r in rows if r["year"] == latest]
    grouped = {}
    for r in latest_rows:
        grouped.setdefault(r["antibiotic"], []).append(r)

    options = []
    for ab, vals in grouped.items():
        preferred = sorted(vals, key=lambda r: all_age_score(str(r.get("age_group") or "")), reverse=True)
        selected = preferred[0] if preferred and all_age_score(str(preferred[0].get("age_group") or "")) > 0 else None
        nums = [v["resistance_percent"] for v in vals]
        value = selected["resistance_percent"] if selected else None
        options.append({
            "antibiotic": ab,
            "resistance_percent": value,
            "resistance_range_percent": [min(nums), max(nums)] if nums else None,
            "selected_age_group": selected.get("age_group") if selected else None,
            "observations": len(vals),
            "antibiotic_group": selected.get("antibiotic_group") if selected else None,
            "latest_year": latest,
        })

    selected_row = next((x for x in options if x["antibiotic"].lower() == antibiotic.lower()), None)
    selected_value = selected_row.get("resistance_percent") if selected_row else None
    comparable = [x for x in options if x["antibiotic"].lower() != antibiotic.lower() and x.get("resistance_percent") is not None]
    if selected_value is not None:
        lower = [x for x in comparable if x["resistance_percent"] < selected_value]
        lower.sort(key=lambda x: x["resistance_percent"])
        comparison_type = "lower_observed_resistance"
        displayed = lower[:8]
    else:
        comparable.sort(key=lambda x: x["resistance_percent"])
        comparison_type = "available_observations"
        displayed = comparable[:8]

    return {
        "ok": True,
        "found": True,
        "country": country_name,
        "iso3": iso3,
        "pathogen": pathogen,
        "specimen": specimen,
        "selected_antibiotic": antibiotic,
        "selected_resistance_percent": selected_value,
        "latest_year": latest,
        "comparison_type": comparison_type,
        "options": displayed,
        "total_comparable_antibiotics": len(comparable),
        "source": "WHO GLASS-AMR via WHO XMART public API",
        "source_url": f"{XMART_BASE}/{CTA_TABLE}",
        "note": "Options are antibiotics with lower observed WHO GLASS surveillance resistance for the same country, pathogen, specimen and latest available year. They are not patient-specific treatment recommendations."
    }


def build_overview(force=False):
    key = "overview"
    if not force:
        cached = cache_get(key)
        if cached is not None:
            return cached

    sdg_filters = (
        "DIM_GEO_CODE_ISO3 eq 'IND' and IND_GRP_CODE in ('AMR_CTA_SDG_IND') and "
        "DIM_MEMBER_1_CODE eq 'BLOOD' and DIM_MEMBER_2_CODE in ('Escherichia coli', 'Staphylococcus aureus')"
    )
    sdg_cols = ["DIM_GEO_CODE_ISO3", "IND_CODE", "DIM_TIME", "DIM_MEMBER_2_CODE", "DIM_MEMBER_3_CODE", "VALUE_NUMERIC"]
    sdg_raw = fetch_xmart(sdg_filters, sdg_cols)
    rows = []
    for r in sdg_raw:
        if r.get("IND_CODE") != "PERCENTAGERESISTANCE":
            continue
        val = num(r.get("VALUE_NUMERIC")); yr = year_num(r.get("DIM_TIME"))
        if val is None or yr is None: continue
        rows.append({"year": yr, "pathogen": r.get("DIM_MEMBER_2_CODE"), "antibiotic": r.get("DIM_MEMBER_3_CODE"), "resistance": val, "source": "WHO GLASS-AMR"})

    latest = max((r["year"] for r in rows), default=None)
    if latest:
        rows = [r for r in rows if r["year"] == latest]
    mrsa = next((r for r in rows if r["pathogen"] == "Staphylococcus aureus"), None)
    ecoli = next((r for r in rows if r["pathogen"] == "Escherichia coli"), None)
    carb_signal = None
    try:
        kp = glass_lookup("Klebsiella pneumoniae", "Meropenem", "BLOOD")
        if kp.get("found"):
            if kp.get("resistance_percent") is not None:
                carb_signal = kp["resistance_percent"]
            elif kp.get("resistance_range_percent"):
                lo, hi = kp["resistance_range_percent"]
                carb_signal = round((lo + hi) / 2, 1)
    except Exception:
        carb_signal = None

    components = [r["resistance"] for r in [mrsa, ecoli] if r]
    if carb_signal is not None:
        components.append(carb_signal)
    signal = round(sum(components)/len(components)/10, 1) if components else None

    return cache_put(key, {
        "ok": True, "source": "WHO GLASS-AMR via WHO XMART public API",
        "retrieved_at": datetime.now(timezone.utc).isoformat(), "dataset_latest_year": latest,
        "country": "India", "iso3": "IND", "rows": rows, "row_count": len(rows),
        "metrics": {"mrsa": mrsa["resistance"] if mrsa else None, "ecoli_3gc": ecoli["resistance"] if ecoli else None,
                    "carbapenem_signal": carb_signal, "amrit_signal_index": signal,
                    "index_note": "AMRIT display index derived from available WHO GLASS headline indicators; not a WHO-defined clinical score."},
        "icmr": {
            "source": "ICMR Antimicrobial Resistance Research & Surveillance Network (AMRSN) Annual Report 2024",
            "report_url": ICMR_REPORT_URL,
            "report_page": ICMR_REPORT_PAGE,
            "period": "2024-01-01 to 2024-12-31",
            "culture_positive_isolates": 99027,
            "scope_note": "ICMR states these surveillance data come from tertiary-care hospitals and should not be extrapolated to community AMR levels.",
            "api_note": "No public structured ICMR AMRSN API was identified; AMRIT links the official annual report rather than fabricating live ICMR API values."
        },
        "note": "WHO GLASS values are country-level surveillance, not city-level or patient-specific values."
    })


@app.get("/api/health")
def health():
    return {"ok": True, "service": "AMRIT AMR surveillance backend", "version": "3.0.0"}


@app.get("/api/sources")
def sources():
    return {
        "ok": True,
        "who_glass": {"mode": "live public API", "endpoint": f"{XMART_BASE}/{CTA_TABLE}", "country": "IND"},
        "icmr_amrsn": {"mode": "official annual report", "year": 2024, "url": ICMR_REPORT_URL, "page": ICMR_REPORT_PAGE,
                       "structured_api_available": False}
    }


@app.get("/api/glass/catalog")
def catalog(force: bool = False, country: str = "IND"):
    try:
        return glass_catalog(force, country)
    except Exception as e:
        return fallback_catalog(str(e), country)


@app.get("/api/glass/lookup")
def lookup(
    pathogen: str = Query(..., min_length=1),
    antibiotic: str = Query(..., min_length=1),
    specimen: Optional[str] = None,
    force: bool = False,
    country: str = "IND",
):
    try:
        return glass_lookup(pathogen, antibiotic, specimen, force, country)
    except Exception as e:
        return {"ok": False, "error": str(e), "found": False, "observations": []}


@app.get("/api/triage")
def triage(
    pathogen: str = Query(..., min_length=1),
    antibiotic: str = Query(..., min_length=1),
    specimen: Optional[str] = None,
    region: Optional[str] = None,
    country: str = "IND",
):
    try:
        code, country_name = country_meta(country)
        w = glass_lookup(pathogen, antibiotic, specimen, iso3=code)
        alternatives = glass_alternative_options(pathogen, antibiotic, specimen, iso3=code)
        return {
            "ok": True,
            "region_display": country_name,
            "country": country_name,
            "iso3": code,
            "who_glass": w,
            "who_glass_alternatives": alternatives,
            "icmr": {
                "source": "ICMR AMRSN Annual Report 2024",
                "report_url": ICMR_REPORT_URL,
                "period": "2024",
                "culture_positive_isolates": 99027,
                "note": "ICMR source is linked as the official national tertiary-care surveillance report. Exact pathogen-antibiotic pair values are not presented as live API data because ICMR does not expose a public structured AMRSN API identified by this project."
            },
            "clinical_note": "AMRIT compares same-country, same-pathogen, same-specimen WHO GLASS surveillance observations and highlights lower observed resistance as potential surveillance alternatives. This is not a patient-specific prescription or treatment recommendation; use patient-level AST/MIC, infection site, allergies, organ function, local antibiogram and current guidelines."
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.get("/api/glass/status")
def status():
    try:
        p = build_overview(False)
        return {"ok": True, "retrieved_at": p["retrieved_at"], "latest_year": p["dataset_latest_year"], "rows": p["row_count"], "source": p["source"]}
    except Exception as e:
        return {"ok": False, "error": str(e), "source": "WHO GLASS-AMR"}


@app.get("/api/glass/india")
def india(force: bool = False):
    try:
        return build_overview(force)
    except Exception as e:
        return {"ok": False, "error": str(e), "source": "WHO GLASS-AMR via WHO XMART public API", "rows": []}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("amrit_backend:app", host="0.0.0.0", port=int(os.getenv("PORT", "8000")), reload=False)
