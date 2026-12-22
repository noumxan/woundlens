# Results so far (22 December 2026)

Every number comes from a file in `ml/artifacts`. Re-run the scripts to reproduce them.

## Wound edge on photos the model never saw

The first model learned from one clinic. The new one is a transformer (PVT v2 B2, 25 million weights) trained on four sources. Dice is 1 for a perfect match.

| Source | Photos | First model | New model | Change (95% interval) |
|---|---|---|---|---|
| Medetec, a source neither model trained on | 38 | 0.698 | **0.858** | +0.160 (0.094 to 0.234) |
| LUTSeg, Colombia, patients kept apart | 30 | 0.428 | **0.739** | +0.311 (0.204 to 0.424) |
| WSeg, United States home visits, rough masks | 120 | 0.245 | **0.612** | +0.367 (0.309 to 0.421) |
| FUSeg, the clinic the first model learned from | 200 | **0.841** | 0.816 | -0.025 (-0.040 to -0.012) |

- **No Medetec outline scored under 0.5 any more.** It was 13% before.
- **Follow-up visits.** On 10 Colombian patients, the first model agreed with the clinician on whether a wound grew or shrank 53% of the time, which is a coin toss. The new model agrees 80% of the time (39 pairs of visits). Five of those patients were used to choose the model, so treat this as early.
- **Darker skin.** 0.484 rose to 0.674, against 0.708 to 0.809 for lighter skin. The gap is smaller and still there. The darker photos also come from the harder sources, so this is a warning and not a clean measurement.
- **90% area range.** Holds the expert's area 90% of the time on FUSeg, 84% on Medetec (was 47%), 71% on LUTSeg and 37% on WSeg. Do not trust it at a new clinic.
- **Spotting its own bad outlines** got slightly worse on FUSeg and LUTSeg together: AUROC 0.884 to 0.819.

**One tap on the wound.** Scored on the largest wound in each photo, with simulated taps near its middle. Real nurses may tap less well.

| Source | Photos | Automatic | After one tap | Gain (95% interval) |
|---|---|---|---|---|
| FUSeg | 195 | 0.828 | 0.859 | +0.031 (0.017 to 0.049) |
| Medetec | 38 | 0.822 | 0.849 | +0.026 (-0.010 to 0.073) |
| LUTSeg | 30 | 0.714 | 0.752 | +0.038 (-0.001 to 0.099) |

How the choice was made: three models were compared on development photos only. The winner was then scored once on the held-out photos above. FUSeg and Medetec had already been scored for the first model, so they have now been looked at twice.

## How much do clinicians disagree?

Five clinicians outlined the same 46 photos on their own (LUTSeg, 9 patients).

| Question | Answer |
|---|---|
| How well do two clinicians' outlines match? | Mean Dice 0.81 |
| How often do two of them differ by more than 10% in area, on the same photo? | **69% of the time** |
| By more than 20%? | 47% |
| False alarms if different clinicians trace each visit, "over 10%" rule | 69% |
| Same, using the measured disagreement | 9% |
| But then a true 50% shrinkage is found only | 21% of the time |

This is the strongest evidence in the project. A 10% change between two nurses means almost nothing. Being honest about that costs sensitivity, so the app compares two visits through one pair of eyes: the same nurse, or the same model on both photos. The false alarm test leaves out one patient at a time and covers tracing only, not camera error. How much one nurse varies from day to day is still an assumption.

## Tissue type

46 test photos. Dice on the Colombian photos: necrotic 0.61, slough 0.37, granulation 0.70, epithelial 0.38. On the US clinic: slough 0.76, granulation 0.91. Shares can be 15 to 22 points off. The app shows it as a rough guess and never uses it in a prompt.

## Photo quality

Three measured limits score 98.4% balanced accuracy on 200 FUSeg photos in 6 versions each, against 98.9% for gradient boosting. The limits were kept because they can be explained. The faults were added by software.

## Tried and dropped

- Close-up crops and skin darkened by software, on the first model. 0.834 against 0.836 on development photos.
- The transformer without the US home-visit photos. Better than the first model elsewhere, but behind on every development set.
- Picking the best of six zoom levels after a tap. Averaging two was better and three times faster.
- An 8-bit version of the model. Only a quarter faster, so not worth the risk.

## Findings about the data

- **Names in public photos.** Some WSeg photos show a patient's name written on a ruler. `ml/screen_labels.py` deleted 1,973 of 2,686 photos that might show writing before training, and cropped the rest to the wound. Anyone using this set should do the same.
- A 2026 data paper lists WSeg as MIT. The original page says CC BY-NC 4.0, which rules out commercial use.
- 32 AZH crops were cut from photos in a held-out set. A normal duplicate check misses crops, so `ml/audit_crops.py` matches keypoints.
- Seven FUSeg training photos were near-copies of test photos. They were removed.
- Medetec as shared has 160 images but only 38 distinct photos.

FUSeg's official test masks are private. These are its public validation photos, so do not compare with the leaderboard.

## Rendered phantoms

| Test | Result |
|---|---|
| Area error, marker's 3D pose | 1.0% |
| Area error, marker corners | 2.5% |
| Area error, plain scale | 12.2% |
| Photo gate | 98.3% balanced accuracy. Catches 82% of curled markers, its weakest case |
| False "it changed" when nothing had | 1.3%, against 10.7% for an "over 10%" rule |
| Real 20% shrinkage caught | 80%. For 10% it is 40% |
| 90% range held the true size | 99.7% of the time, so the range is wider than it needs to be |

These use an exact or simulated outline, a flat wound and a virtual camera. They show the method can work. Printed phantoms and real phones must confirm it.

## Sample cards for phones

Thirteen rendered cards: ten wounds of known area, two healed scars and a bruise. Before any real phone, `ml/sample_cards.py` simulated 12 photos of each, with one tap.

| Test | Result |
|---|---|
| Wounds outlined | 120 of 120 |
| Area error | 3.9% on average, 11.8% at worst |
| Lightest skin against deepest skin | 0.7% against 7.3%. On deep skin the outline is always a little too big |
| Scars and bruise outlined by mistake | 0 of 36. A very tight photo of the bruise does get an outline, marked as unsure |

Rendered wounds are easier than real ones. Real phone results come from the test at `#/test`, which exports a CSV.

# Where it sits against other products

Based on public pages read on 22 December 2026. "Not stated" means not found there. It does not mean the product lacks it.

| | Isla | WoundWatch | WoundLens |
|---|---|---|---|
| Stage | UKCA Class I, 40+ NHS trusts | Prototype, seeking pilots | Student prototype |
| Clinical evidence | Randomised feasibility trial, 120 patients | Modelled economics | None |
| Photo quality checks | Has published on blur detection | Not stated | Blur, light, angle, distance, marker |
| Checks two photos can be compared | Not stated | Not stated | Yes, before showing any change |
| Says how sure it is of a change | Not stated | Not stated | Yes |
| Rules and thresholds open to inspection | Not stated | "Reviewable reasoning" | Yes, all of them |
| Results by skin tone | Published | Not stated | Published, with a gap |

Isla is far ahead on evidence, regulation and reach. The honest claim is narrower and stronger: WoundLens explores one question in the open, whether a measured change is real.
