# Models

| Script | What it does |
|---|---|
| `python -c "from woundml.data import build_splits as b; b()"` | Audits for near-duplicate photos and writes `artifacts/splits.json` |
| `python train_seg.py --encoder-weights download` | Trains the wound boundary model on FUSeg |
| `python eval_seg.py` | Tests it, tunes on dev only, exports ONNX for the app |
| `python eval_tap.py` | Automatic outline against one tap. Use `--split dev` while choosing settings |
| `python train_tissue.py` then `python export_tissue.py` | Fine-tunes to fibrin, granulation and callus |
| `python train_quality.py` | Hand-set thresholds against learned classifiers |
| `python benchmark_phantom.py` | Quality gate and area error on rendered phantoms |

## Data

Not included: the photos show real patients and the repositories carry no clear reuse licence, so download them yourself and do not republish them.

```bash
mkdir data && cd data
git clone --depth 1 https://github.com/uwm-bigdata/wound-segmentation
git clone --depth 1 https://github.com/uwm-bigdata/DFUTissueSegNet
```

- **FUSeg** (Wang et al., 2024): 810 training and 200 validation photos have public masks. The official 200 test masks are private, so the validation folder is the held-out test here and a dev set is cut from training. Say this in the report: scores are not comparable with the official leaderboard.
- **Medetec** (160 masked photos): never trained on. The external test.
- **DFUTissue** (Dhar et al., 2024): 78 train, 16 validation, 16 test. Same clinic as FUSeg. A perceptual hash found no shared photos, but it cannot detect a close-up cropped from a wider FUSeg photo.

## Bigger models on a GPU

`gpu_experiments.ipynb` compares encoders over three seeds on a free Colab GPU.
