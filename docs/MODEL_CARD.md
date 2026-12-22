# Model card

## Wound boundary

| | |
|---|---|
| Task | Outline an open wound in a photo |
| Design | U-Net with a MobileNetV2 encoder, 320 x 320 input, 7.7 MB as ONNX, runs on a CPU |
| Training data | 706 photos from FUSeg, after removing 7 near-copies of test photos. Foot ulcers, one clinic network in the United States |
| Test data | 200 FUSeg photos held out, and 38 distinct Medetec photos from a different source |
| Two ways to run | Automatic on the whole photo, or after one tap on the wound, which tries five zoom levels |
| Self-check | Four flipped copies of the photo must agree. The cut-off was set on development photos |
| Results | [RESULTS.md](RESULTS.md) |

**Use it for** suggesting an outline that a nurse checks and corrects.

**Do not use it for** diagnosis, unattended measurement, burns, stitched wounds, or any real patient. It is not a medical device.

**Known failures**

- It misses part of large wounds photographed close up. On outside photos it finds under half of the wound area on average.
- It does worse on photos measured as darker skin. The groups come from uncontrolled photos, so this shows a problem and not its exact size.
- Its 90% area range holds on FUSeg and fails on outside photos.
- Black eschar, wet glare and dressings confuse it.

## Tissue type

Same design at 256 x 256, fine-tuned on 78 photos from DFUTissue. Tested on 16. That is too few to trust, so the app shows it as rough context and no rule uses it.

## Photo quality

Three measured limits: sharpness, brightness and clipping. A gradient boosting model scored about the same, so the version that can be explained was kept.

## Data rights

The training photos show real patients and their repositories give no clear reuse licence. They are not in this repository. Before any commercial use, get written permission or retrain on licensed data.
