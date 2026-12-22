"""Exports the tissue model for the app."""

from eval_seg import ROOT, export
from woundml import data as D

export(D.OUT / "tissue.pt", ROOT / "backend/models/tissue.onnx", 4, 256)
