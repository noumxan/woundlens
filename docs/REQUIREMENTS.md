# Requirements

Each requirement has a priority from Table 3.1 of the interim report, where it came from, and the test that proves it. "Extension" marks work added after the report. Agree those with your supervisor.

| ID | Requirement | Priority | Source | Proof |
|---|---|---|---|---|
| F1 | Staff sign in, and each role can do only its own tasks | Must | O3 | `test_api.py` |
| F2 | Keep patient, wound and visit records | Must | O3 | `test_api.py` |
| F3 | Upload a dated photo, and refuse a future date | Must | O3 | `test_api.py` |
| F4 | Trace the edge and get an area from a printed marker | Must | Rogers et al. (2010) | `test_evidence.py` |
| F5 | Show visits on a timeline and side by side | Must | Sheehan et al. (2003) | Browser walk-through |
| F6 | Grade each photo A, B or C and say why | Must | NWCSP (2021) | `test_evidence.py` |
| F7 | Raise R1 to R5, each with an explanation | Must | Table 5.1 | `test_rules.py` |
| F8 | Judge whether two photos can be compared before showing a change | Should | Gap in section 2.1 | `test_evidence.py` |
| F9 | Show weak evidence as weak on every chart and card | Should | Goddard et al. (2012) | `test_rules.py`, walk-through |
| F10 | Record who did what, so edits show up | Should | O3 | `test_audit_chain_catches_tampering` |
| F11 | Export a summary of one wound | Should | Table 3.1 | `test_api.py` |
| F12 | Suggest an outline that the user can edit | Could | Wang et al. (2024) | `test_visit.py`, `seg_metrics.json` |
| F13 | Estimate tissue from colour and texture | Could | Table 3.1 | `tissue_metrics.json` |
| F14 | Give the chance that a change is real | Extension | O4, gap in 2.1 | `test_certainty.py` |
| F15 | Allow for two people tracing differently | Extension | LUTSeg, five clinicians | `test_two_people_need_a_bigger_change` |
| F16 | Prompt on infection signs and sepsis criteria, from observations only | Extension | IWII (2022), NICE NG253, NEWS2 | `test_safety.py` |
| F17 | Flag records that disagree with each other | Extension | Design decision | `test_visit.py`, `test_api.py` |
| F18 | Record tissue, skin, edge, smell, fluid and probed depth | Extension | NWCSP minimum data set | `test_nursing.py` |
| F19 | Record dressings, compression, pain and referrals | Extension | NWCSP (2024) | `test_nursing.py` |
| F20 | Prompt when an assessment, referral or dressing change is late | Extension | NWCSP (2024), NICE NG19 | `test_nursing.py` |
| F21 | Warn when a recorded dressing clashes with an allergy | Extension | Record check | `test_nursing.py` |
| F22 | Write a handover note from recorded facts only | Extension | SBAR | `test_visit.py` |
| F23 | Write a plain page for the patient | Extension | NHS 111 and 999 advice | `test_nursing.py` |
| F24 | Test the measurement on any phone against cards of known size, without storing photos | Extension | Weak point in `RESULTS.md` | `test_phone.py` |
| F25 | Show the comparison problem to the public in one minute, with no connection and no personal data | Extension | Innovation Fest | `test_tools.py`, browser walk-through |
| F26 | Take a pain score, or a reason it is missing, before a visit can continue | Should | User testing, December 2026 (problem A) | `test_visit.py` |
| N1 | One team can never open another's records | Must | Table 5.2 | `test_workspaces.py` |
| N2 | Use fictional patients and public or rendered images only | Must | Ethics 13740 | `ml/screen_labels.py`, review |
| N3 | Skin tone must not change a photo's grade | Must | Cassidy et al. (2025b) | `test_skin_tone_does_not_change_the_grade` |
| N4 | At least 80% of backend code is tested | Must | O3 | CI |
| N5 | Scan dependencies for known faults on every push | Must | Table 5.2 | CI |
| N6 | Work on a phone, by keyboard and with reduced motion | Should | WCAG 2.2 | Browser walk-through |

## Every threshold

| Threshold | Value | Status |
|---|---|---|
| R1 slow healing | Under 50% smaller at 4 weeks | Sheehan et al. (2003) |
| R2 growth | Over 10% | Exploratory. Real clinicians differ by more than this on the same photo, so it is only raised when growth is beyond measurement error |
| R4 gap between visits | Over 14 days | Service design |
| Leg ulcer assessment | 14 days | NWCSP (2024) |
| Urgent vascular referral | ABPI under 0.5 | NWCSP (2024) |
| Full reassessment | 12 weeks | NWCSP (2024) |
| Pain rise | 3 points or more | Exploratory |
| Two local signs suggest infection | 2 | Exploratory |
| Sepsis and NEWS2 limits | As published | NICE NG253, RCP (2017) |
| Photo grade limits | See `evidence/quality.py` | Exploratory, tuned on development photos |

## Left out on purpose

Diagnosis or treatment advice, real patient data, links to NHS records, depth from a photo, a native phone app, and certification. These match the report.
