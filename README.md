# WoundLens

Checks whether a wound photo can be trusted before saying what changed. Final-year project, BSc Computer Science, Birmingham City University.

**Research prototype. Fictional records only. Not a medical device and not for clinical use.**

## Run it

Two terminals, Python 3.12+ and Node 22+:

```bash
cd backend
pip install -r requirements-dev.txt
python -m app.seed
uvicorn app.main:app --reload
```

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. Sign in as `maya@demo.woundlens` (nurse), `daniel@demo.woundlens` (specialist) or `admin@demo.woundlens`, password `woundlens-demo`.

With Docker and PostgreSQL: copy `.env.example` to `.env`, fill in both values, then `docker compose up --build` and open http://localhost:8080. Load the demo records with `docker compose exec api python -m app.seed`.

`npm run build:demo` makes a version that needs no server, for Vercel or GitHub Pages.

## What is in it

| Folder | Contents |
|---|---|
| `backend/app/evidence` | Marker, quality gate, area, comparability, model inference, phantom renderer |
| `backend/app/rules.py` | Review indicators R1 to R5 |
| `backend/app/safety.py` | Infection signs, NICE sepsis criteria, NEWS2 |
| `backend/app/certainty.py` | Whether a change is real, healing forecast, edge speed |
| `backend/app/discrepancy.py` | Checks D1 to D6 for records that do not agree |
| `frontend` | Landing page, nurse visit, records, model lab, glasses view, user study |
| `ml` | Training, leakage audit, evaluation, GPU notebook |
| `tools` | Printable phantoms, demo export, study analysis |
| `docs` | Results, design decisions, API specification, phantom sheets |

## Test it

```bash
cd backend && pytest --cov=app
cd frontend && npm test
```

## Your next steps

The boundary model learned from real photos, so it often refuses the rendered demo wounds. To see it work, download FUSeg (see `ml/README.md`) and upload photos in the model lab. `python ml/examples.py` draws a page of good and bad examples.

1. Print `docs/phantom-sheets.pdf` at 100%, check the 100 mm line, and photograph each phantom on at least two phones.
2. Paste your approved SUS wording into `frontend/src/study-sus.json`.
3. Run `ml/gpu_experiments.ipynb` for the encoder comparison.
