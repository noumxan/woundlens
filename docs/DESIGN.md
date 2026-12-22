# Design

## Data model

```mermaid
erDiagram
  USER ||--o{ ASSESSMENT : records
  PATIENT ||--o{ EPISODE : has
  EPISODE ||--o{ ASSESSMENT : contains
  ASSESSMENT ||--|| IMAGE : has
  ASSESSMENT ||--|| QUALITY_REPORT : has
  ASSESSMENT ||--o| MEASUREMENT : may_have
  ASSESSMENT ||--o{ INDICATOR_EVENT : stores
  EPISODE ||--o{ GLASS_SESSION : opens
  PATIENT { string code UK
    string name
    int birth_year }
  EPISODE { string site
    date started_on
    bool active }
  ASSESSMENT { date taken_on UK
    string exudate
    int pain
    json signs
    json red_flags
    json vitals }
  IMAGE { string filename
    string sha256
    string dhash
    date exif_date }
  QUALITY_REPORT { string grade
    json report
    json suggestion }
  MEASUREMENT { json polygon
    float area_cm2
    string method
    string source }
  INDICATOR_EVENT { string rule
    string state
    string rules_version
    json payload }
```

`audit_log` and `study_responses` stand alone. Study answers hold a participant code and never a name.

## API

The full OpenAPI specification is generated at `/docs` when the server runs, and saved as `docs/openapi.json`.

## Decisions worth defending in the viva

| Decision | Why | Evidence |
|---|---|---|
| Area comes from the marker's 3D pose | A flat scale ignores camera tilt | `ml/artifacts/phantom_metrics.json`, `area` |
| Exposure is read from the marker, never the skin | Skin tone cannot move the grade | `test_skin_tone_does_not_change_the_grade` |
| Grade C photos are kept and labelled, not deleted | Deleting evidence would hide the problem | Rule R5 |
| A visit is compared with the last usable visit | One failed photo should not spoil the next | `test_a_failed_photo_does_not_spoil_the_next_comparison` |
| The photo gate ships as thresholds, not a classifier | Compare the two in `quality_metrics.json`, and thresholds can be explained | `ml/train_quality.py` |
| A change is shown with its certainty | Tracing and calibration errors alone can look like healing | `ml/benchmark_certainty.py` |
| Audit entries are chained by hash | Later edits and deletions show up | `test_audit_chain_catches_tampering` |
| Sepsis prompts use observations only | Sepsis cannot be seen in a photo | `app/safety.py` |
| Missing observations are reported, never assumed normal | A false "all clear" is the most dangerous output | `test_missing_observations_are_never_normal` |
| The model suggests an outline and the nurse saves it | Limits automation bias | `Tracer`, discrepancy D1 |
| No wound-type classifier, although data exists | Naming a cause is diagnosis, which is out of scope | Report, section 3.3 |

## Smart glasses

`#/glass` is a Meta Ray-Ban Display web app: a fixed 600 by 600 view, black as see-through, moved with arrow keys and Enter, which is how the glasses deliver band and touchpad input. Pairing uses a one-time code and gives the glasses a key for that visit only.

Camera access for web apps is still rolling out and needs Meta's review. Apps added by URL cannot use the camera, so "Take photo" falls back to opening the phone camera. Test without hardware by opening `#/glass` in a 600 by 600 window.

## Limits

- Every demo wound is rendered. Results on rendered phantoms show the method works in principle, not in clinics.
- The pose method assumes a phone focal length. Calibrating real devices is an open task.
- A marker on a curved limb is caught only when it tips enough to notice. See `curled_marker` in the benchmark.
- Limits in `safety.py` follow NICE NG253 and NEWS2 as read in December 2026. A clinician should check them before any study uses them.
