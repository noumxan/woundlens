# Model card

## Wound boundary

| | |
|---|---|
| Task | Outline an open wound in a photo |
| Design | U-Net decoder on a PVT v2 B2 transformer, 320 x 320 input, 25 million weights, 52 MB as ONNX. About 1 to 2 seconds on two CPU cores |
| Training data | 706 FUSeg photos, 92 LUTSeg photos, 148 crops with no wound, and 522 screened WSeg photos that count half |
| Test data | FUSeg 200, Medetec 38, LUTSeg 30 and WSeg 120, all held out |
| Two ways to run | Automatic on the whole photo, or after one tap on the wound, which averages two zoom levels |
| Self-check | Views of the photo must agree. The cut-offs were set on development photos |
| Results | [RESULTS.md](RESULTS.md) |

**Use it for** suggesting an outline that a nurse checks and corrects.

**Do not use it for** diagnosis, unattended measurement, or any real patient. It is not a medical device.

**Known failures**

- About 1 in 6 Colombian photos and 1 in 10 US foot photos are still badly outlined.
- It does worse on photos measured as darker skin.
- Its 90% area range fails outside the sources it was tuned on.
- It does slightly worse on foot ulcers than the smaller model it replaced.

## Tissue type

U-Net on PVT v2 B0, 256 x 256, trained on 92 LUTSeg and 78 DFUTissue photos. Weak on slough and new skin. Shown as a rough guess, never used in a prompt.

## Photo quality

Three measured limits: sharpness, brightness and clipping. A gradient boosting model scored about the same, so the version that can be explained was kept.

## Data rights

| Source | Licence | Commercial use |
|---|---|---|
| [LUTSeg](https://huggingface.co/datasets/ksanchez84/LUTSeg) | CC BY 4.0 | Yes, with credit |
| [WSeg](https://huggingface.co/datasets/subbareddyoota/wseg_dataset) | CC BY-NC 4.0 | **No** |
| [FUSeg](https://github.com/uwm-bigdata/wound-segmentation), [DFUTissue](https://github.com/uwm-bigdata/DFUTissueSegNet), [AZH](https://github.com/uwm-bigdata/wound-classification-using-images-and-locations) | None stated | Ask first |

So **the model in this repository is for research and study only**. `python train_v3.py --name v3_open --mix open` trains a version without WSeg, but FUSeg still needs permission. No patient photo is stored in this repository. The five outlines on the landing page come from LUTSeg.
