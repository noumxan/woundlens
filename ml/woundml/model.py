"""U-Net decoder on any timm encoder. The default, MobileNetV2, is small enough for a laptop CPU."""

from __future__ import annotations

import timm
import torch
import torch.nn.functional as F
from torch import nn


def _sep(i: int, o: int) -> nn.Sequential:
    return nn.Sequential(
        nn.Conv2d(i, i, 3, padding=1, groups=i, bias=False),
        nn.BatchNorm2d(i),
        nn.ReLU6(True),
        nn.Conv2d(i, o, 1, bias=False),
        nn.BatchNorm2d(o),
        nn.ReLU6(True),
    )


class Up(nn.Module):
    def __init__(self, i: int, skip: int, o: int):
        super().__init__()
        self.body = nn.Sequential(_sep(i + skip, o), _sep(o, o))

    def forward(self, x, skip):
        x = F.interpolate(x, scale_factor=2.0, mode="bilinear", align_corners=False)
        return self.body(torch.cat([x, skip], 1))


class WoundUNet(nn.Module):
    def __init__(self, classes: int = 1, encoder_weights: str | None = None, encoder: str = "mobilenetv2_100"):
        """encoder_weights: a local file, "file:<path>" for original release files, "download", or None for random."""
        super().__init__()
        release = encoder_weights and encoder_weights.startswith("file:")
        self.enc = timm.create_model(
            encoder,
            features_only=True,
            pretrained=encoder_weights == "download" or bool(release),
            **({"pretrained_cfg_overlay": {"file": encoder_weights[5:]}} if release else {}),
        )
        if encoder_weights and encoder_weights != "download" and not release:
            missing, _ = self.enc.load_state_dict(torch.load(encoder_weights, map_location="cpu"), strict=False)
            if missing:
                raise RuntimeError(f"encoder weights do not fit: {missing[:3]}")
        c = self.enc.feature_info.channels()
        self.stride = self.enc.feature_info.reduction()[0]  # 2 for most CNNs, 4 for ConvNeXt and PVT
        w = [128, 96, 64, 48][: len(c) - 1]
        self.ups = nn.ModuleList([Up(a, s, o) for a, s, o in zip([c[-1], *w[:-1]], c[-2::-1], w)])
        self.drop = nn.Dropout2d(0.1)
        self.head = nn.Conv2d(w[-1], classes, 1)

    def forward(self, x):
        f = self.enc(x)
        y = f[-1]
        for up, skip in zip(self.ups, f[-2::-1]):
            y = up(y, skip)
        return F.interpolate(
            self.head(self.drop(y)), scale_factor=float(self.stride), mode="bilinear", align_corners=False
        )
