# AMRIT — WHO GLASS + ICMR surveillance build (v3)

This build replaces the old simulated triage calculations with a real surveillance lookup workflow.

## What now works

- **WHO GLASS India catalog**: the backend asks the public WHO XMART table used by the WHO GLASS dashboard for pathogen, antibiotic and specimen labels reported for India.
- **Dynamic pathogen list**: the dropdown is populated from WHO GLASS rather than a short hard-coded list.
- **Dynamic antibiotic list**: after a pathogen is selected, AMRIT shows antibiotics actually present for that pathogen in the WHO GLASS India dataset.
- **Specimen selection**: the triage now includes the GLASS specimen/sample type.
- **Real resistance lookup**: the selected pathogen + antibiotic + specimen is queried against WHO GLASS. The latest year is shown. If an all-age value is identifiable, AMRIT shows it; otherwise it shows the observed range rather than inventing one number.
- **ICMR source connection**: AMRIT links the official ICMR AMRSN Annual Report 2024 and exposes its report metadata in the API. ICMR reports 99,027 culture-positive isolates in 2024.
- **No fake clinical probabilities**: the old random/simulated "failure probability" and made-up efficacy alternatives were removed.

## Important data-source distinction

WHO GLASS is accessed as structured public surveillance data through WHO XMART.

ICMR AMRSN publishes official annual surveillance reports, but this project did not identify a public structured AMRSN API. Therefore AMRIT **does not pretend ICMR has a live API**. It links the official 2024 report and identifies it clearly as an annual tertiary-care surveillance source.

The triage is a **surveillance lookup**, not a treatment recommender. A national resistance percentage is not an individual patient's probability of treatment failure.

## Run on Windows

1. Extract this ZIP.
2. Double-click `start_amrit_backend.bat`.
3. Keep the terminal window open.
4. Check `http://localhost:8000/api/health` — it should show `"ok": true`.
5. Check `http://localhost:8000/api/glass/catalog` — when WHO XMART is reachable it will show the India pathogen/antibiotic/specimen catalog.
6. Open `amrit_dashboard_source.html`.
7. Wait for the catalog to load, then select region, pathogen, specimen and antibiotic.
8. Click **Run Triage Analysis**.

## Useful API endpoints

- `/api/health`
- `/api/sources`
- `/api/glass/status`
- `/api/glass/india`
- `/api/glass/catalog`
- `/api/glass/lookup?pathogen=Klebsiella%20pneumoniae&antibiotic=Meropenem&specimen=BLOOD`
- `/api/triage?region=Lucknow&pathogen=Klebsiella%20pneumoniae&antibiotic=Meropenem&specimen=BLOOD`

## GitHub Pages / online frontend

A GitHub Pages page cannot run FastAPI itself. Deploy `amrit_backend.py` to a Python host (Render/Railway/Fly.io/etc.), then open the dashboard with:

`amrit_dashboard_source.html?api=https://YOUR-BACKEND-DOMAIN`

or in the browser console once:

`localStorage.setItem('amrit_api_url','https://YOUR-BACKEND-DOMAIN')`

Then reload.

## Source URLs

- WHO GLASS: https://www.who.int/initiatives/glass
- WHO AMR dashboard: https://data.who.int/dashboards/amr
- WHO public XMART table used by this backend: https://xmart-api-public.who.int/DATA_/RELAY_GLASS_AMR_CTA
- ICMR AMRSN Annual Report 2024: https://www.icmr.gov.in/icmrobject/uploads/Report/1763981012_icmramrsnannualreport2024.pdf


## v6 visual update
The dashboard uses a clean, airy Google/Gemini-inspired visual language: soft neutral surfaces, rounded cards, subtle borders, restrained shadows, and blue-violet accents. This is a custom AMRIT design, not a copy of any third-party product UI.

## Country-aware triage
The Patient Region / Country selection is passed to the backend as a WHO GLASS ISO3 code. India=IND, United States=USA, United Kingdom=GBR, etc. The backend queries the selected country when WHO data are available.

## V6.1 WHO GLASS alternative comparison
The triage panel now performs a WHO GLASS surveillance comparison for the selected country, pathogen and specimen. When the selected antibiotic has an observed resistance percentage, AMRIT retrieves the latest available observations for other antibiotics and displays those with lower observed resistance. This is a surveillance comparison only, not a patient-specific treatment recommendation. Final antibiotic selection requires patient-level AST/MIC, infection site, allergies, renal/hepatic status, local antibiogram and current clinical guidance.
