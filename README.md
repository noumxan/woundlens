<p align="center"><img src="docs/media/hero.gif" alt="The WoundLens landing page. Living skin cells close around a wound." width="100%"></p>

<h1 align="center">WoundLens</h1>
<p align="center"><b>Is it really healing, or is it just the photo?</b><br>
WoundLens checks whether a wound photo can be trusted before it says what changed.</p>
<p align="center">
<a href="https://woundlens-smoky.vercel.app/#/try"><b>Try a visit</b></a> &nbsp;·&nbsp;
<a href="docs/RESULTS.md">Results</a> &nbsp;·&nbsp;
<a href="docs/NOVELTY.md">What is new</a> &nbsp;·&nbsp;
<a href="docs/MODEL_CARD.md">Model card</a> &nbsp;·&nbsp;
<a href="docs/DESIGN.md">Design</a></p>
<p align="center"><a href="https://github.com/noumxan/woundlens/actions/workflows/ci.yml"><img src="https://github.com/noumxan/woundlens/actions/workflows/ci.yml/badge.svg" alt="Tests"></a></p>

> **Research prototype with fictional patients. Not a medical device. Do not use it for care or put real patient photos in it.**

## The problem

Nurses judge healing by comparing photos and ruler measurements from different days. Tilt the phone, stand further back or change the light, and the wound seems to shrink or grow. A before-and-after picture shows a difference either way. WoundLens first asks whether the difference means anything.

## A visit, start to finish

<p align="center"><img src="docs/media/visit.gif" alt="A nurse submits a blurred photo, is asked to retake it, taps the wound and gets a measured outline." width="100%"></p>

1. **Photo.** The camera screen coaches the nurse. Blur, light, angle and distance are graded on the spot.
2. **Check.** Can today's photo be compared with the last good one? If not, no change is shown.
3. **Trace.** One tap finds the edge. The nurse corrects it.
4. **Look.** Infection signs, vital signs, and prompts from NICE NG253 and NEWS2. Sepsis is never read from the photo.
5. **Measure.** The area, and the chance that the change is real.
6. **Hand over.** An SBAR note, ready to send.

There is also a web app view built for Meta Ray-Ban Display glasses, so the nurse's hands can stay free. It has been tested in a browser, not yet on real glasses.

## Results

<!-- results -->

| Test | On | Result |
|---|---|---|
| Wound outline, automatic | 200 held-out photos | Dice 0.837 (0.81 to 0.86) |
| Wound outline, colour rule only | same photos | Dice 0.275 (0.23 to 0.33) |
| Main wound, automatic, then one tap | 195 held-out photos | Dice 0.845, then **0.880** |
| Main wound, automatic, then one tap | 38 photos from another source | Dice 0.668, then **0.696** |
| Lighter, then darker skin | 116 and 54 photos | Dice 0.880, then 0.786. A gap to fix |
| Area error, marker in 3D | 60 rendered photos | 1.0%, against 12.2% for a plain ruler scale |
| Says it changed when it did not | 300 simulated visits | 1.3%, against 10.7% for an "over 10%" rule |
| Catches a true 20% shrinkage | same visits | 80% |

<!-- /results -->

Dice runs from 0 to 1, where 1 is a perfect match with the expert. Brackets hold the 95% interval. The rendered and simulated tests show the method can work. They do not show that it works in clinics. The weak spots are listed in [RESULTS.md](docs/RESULTS.md).

## What is new

Quality checks, wound measurement and error limits all exist already. I did not find a public wound tool that decides **whether two photos can be compared**, then gives **the chance that this patient's change is real**, with every rule and test result open. [NOVELTY.md](docs/NOVELTY.md) lists who did what first, and what should not be claimed.

## How it works

```mermaid
flowchart LR
  P[Phone or glasses] --> Q{Quality gate}
  Q -- fails --> R[Retake]
  Q -- passes --> C{Comparable with<br/>last good photo?}
  C --> T[Tap to outline<br/>U-Net, ONNX]
  T --> N[Nurse corrects]
  N --> A[Area from the<br/>marker in 3D]
  A --> S[Chance the change<br/>is real]
  O[Signs and vitals] --> G[NG253 and NEWS2]
  S --> H[Handover]
  G --> H
  H --> L[(Hash-chained<br/>audit log)]
```

| Part | Built with |
|---|---|
| Web app | React 19, TypeScript, Motion |
| API | FastAPI, SQLAlchemy 2, Alembic, PostgreSQL |
| Vision | OpenCV, PyTorch, ONNX Runtime on a CPU |
| Hosting | Vercel in London with Neon Postgres, or Docker |

Every team gets its own workspace, and a test fails if a new route forgets to check it. The API keeps no patient data in memory between requests, so more servers can be added. Photos are stored by fingerprint, and moving them to object storage changes one file.

## Run it

Python 3.12+ and Node 22+, in two terminals:

```bash
cd backend && pip install -r requirements-dev.txt && python -m app.seed && uvicorn app.main:app --reload
```
```bash
cd frontend && npm ci && npm run dev
```

Open http://localhost:5173 and choose **Nurse**. For Docker, copy `.env.example` to `.env`, fill it in and run `docker compose up --build`.

```bash
cd backend && pytest      # 120+ tests, also run on PostgreSQL in CI
cd frontend && npm test   # 1,500 safety cases must match the backend exactly
```

## Where things are

| Folder | Contents |
|---|---|
| `backend/app/evidence` | Quality gate, marker, area, comparability, outlines, rendered wounds |
| `backend/app/{certainty,safety,discrepancy,rules}.py` | Is the change real, infection and sepsis prompts, records that disagree, review rules |
| `frontend/src` | Landing page, visit, records, model lab, glasses, user study |
| `ml` | Leakage audit, training, evaluation, GPU notebook |
| `docs` | Results, novelty, model card, design, API, printable test wounds |

## Next

- [ ] Photograph the [printed test wounds](docs/phantom-sheets.pdf) with real phones
- [ ] User study with nurses, evidence view against numbers only
- [ ] More photos of darker skin and close-up wounds, with permission to use them
- [ ] Compare larger encoders over three seeds
- [ ] Clinical safety case (DCB0129) and data protection assessment before any pilot

## Author

Noumaan Syed, BSc Computer Science final-year project, Birmingham City University. The code is public to read. No licence is granted yet, so ask before reusing it.

Training photos: [FUSeg](https://github.com/uwm-bigdata/wound-segmentation) and [DFUTissue](https://github.com/uwm-bigdata/DFUTissueSegNet), not included here.
