# Results so far (22 December 2026)

Every number comes from a file in `ml/artifacts`. Re-run the scripts to reproduce them.

## Real wound photos

| Test | Photos | Result |
|---|---|---|
| Wound edge, held-out FUSeg | 200 | Mean Dice 0.837 (95% CI 0.808 to 0.864), pooled Dice 0.910 |
| Wound edge, Medetec, never trained on | 38 | Mean Dice 0.671 (0.586 to 0.750), recall only 0.48 |
| Main wound, automatic then one tap, FUSeg | 195 | Mean Dice 0.845, then 0.880. Gain 0.035 (0.013 to 0.058). Outlines under 0.5 halve, 9.2% to 4.6% |
| Main wound, automatic then one tap, Medetec | 38 | Mean Dice 0.668, then 0.696. Gain 0.028 (0.007 to 0.051) |
| Spotting its own bad outlines | 200 | AUROC 0.893. Accepts 62.5% of photos, mean Dice 0.914 on those |
| Darker against lighter skin | 54, 116 | Mean Dice 0.786 (0.717 to 0.846) against 0.880 (0.855 to 0.901) |
| 90% area range, FUSeg | 122 | Held the expert area 91.8% of the time |
| 90% area range, Medetec | 15 | Held it only 40% of the time. Do not trust this range at a new clinic |
| Photo quality, thresholds against gradient boosting | 200 x 6 versions | 98.4% against 98.9% balanced accuracy |
| Tissue type | 16 | Mean Dice 0.79. Too few photos to conclude anything |

Three things to raise yourself before an examiner does:

1. FUSeg's official test masks are private. These are the public validation photos, so do not compare with the leaderboard.
2. The skin tone groups come from uncontrolled photos, so treat the gap as a warning sign and not a measurement of it.
3. Faults in the quality test were added by software.

4. The taps were simulated: a point inside the expert outline, moved at random. Nurses may tap less well. Zoom levels were set on development photos before the test photos were scored.

**An experiment that did not work.** A second version was trained with close-up crops and with skin darkened by software, to fix the two weakest results. On development photos it reached 0.834 against 0.836 for the first version, so the first version stayed and the second was never run on the test photos. More varied real photos are the likelier fix.

Two findings about the data:

- Seven FUSeg training photos are near-copies of validation photos. They were removed.
- Medetec as shared has 160 images, but only 38 distinct photos. The rest are flipped copies. Treating them as 160 makes intervals look about twice as tight as they should be.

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
