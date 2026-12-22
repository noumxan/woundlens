# Design

## Data model

```mermaid
erDiagram
  WORKSPACE ||--o{ USER : has
  WORKSPACE ||--o{ PATIENT : owns
  WORKSPACE ||--o{ AUDIT_LOG : chains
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
  IMAGE { string sha256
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

`study_responses` stands alone. Study answers hold a participant code and never a name.

## API

The full OpenAPI specification is generated at `/docs` when the server runs, and saved as `docs/openapi.json`.

## Decisions worth defending in the viva

| Decision | Why | Evidence |
|---|---|---|
| Every record belongs to a workspace | One team can never open another's records | `test_other_workspace_gets_404_everywhere` |
| Photos are named by their own SHA-256 | A changed photo cannot keep its old name, and the same photo is stored once | `app/storage.py` |
| One tap picks the wound | The model misses small and distant wounds, and a tap costs a second | `ml/artifacts/tap_metrics.json` |
| A failed photo can be retaken the same day | The nurse is still at the bedside. The audit log keeps the failed photo's fingerprint | `test_failed_photo_can_be_retaken_same_day` |
| Area comes from the marker's 3D pose | A flat scale ignores camera tilt | `ml/artifacts/phantom_metrics.json`, `area` |
| Exposure is read from the marker, never the skin | Skin tone cannot move the grade | `test_skin_tone_does_not_change_the_grade` |
| A grade C photo that is not retaken stays, labelled | Hiding it would hide the problem | Rule R5 |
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
