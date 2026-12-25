"""The networks that were compared. Every network takes the 0/1/2 map as two on/off layers: die present, die failed."""
import os

import torch
from torch import nn

from .common import CLASSES, MODELS

K = len(CLASSES)


def to_layers(maps: torch.Tensor) -> torch.Tensor:
    """uint8 maps (N, H, W) with 0 outside, 1 pass, 2 fail -> float layers (N, 2, H, W)."""
    return torch.stack([(maps > 0), (maps == 2)], dim=1).float()


def conv(i, o, stride=1):
    return nn.Sequential(nn.Conv2d(i, o, 3, stride, 1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True))


class SmallCNN(nn.Module):
    def __init__(self, width=32, drop=0.2):
        super().__init__()
        w = width
        self.features = nn.Sequential(conv(2, w), nn.MaxPool2d(2), conv(w, 2 * w), nn.MaxPool2d(2),
                                      conv(2 * w, 4 * w), nn.MaxPool2d(2), conv(4 * w, 8 * w))
        self.head = nn.Sequential(nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Dropout(drop), nn.Linear(8 * w, K))

    def forward(self, x):
        return self.head(self.features(x))


class Block(nn.Module):
    def __init__(self, i, o, stride):
        super().__init__()
        self.a = conv(i, o, stride)
        self.b = nn.Sequential(nn.Conv2d(o, o, 3, 1, 1, bias=False), nn.BatchNorm2d(o))
        self.skip = (nn.Identity() if i == o and stride == 1 else
                     nn.Sequential(nn.Conv2d(i, o, 1, stride, bias=False), nn.BatchNorm2d(o)))

    def forward(self, x):
        return torch.relu(self.b(self.a(x)) + self.skip(x))


class SmallResNet(nn.Module):
    """A ResNet for small pictures: the first layer keeps the full size, so thin scratches are not lost."""

    def __init__(self, width=32, depth=2, drop=0.2):
        super().__init__()
        w = [width, 2 * width, 4 * width, 8 * width]
        layers, i = [conv(2, width)], width
        for s, o in enumerate(w):
            for d in range(depth):
                layers.append(Block(i, o, 2 if s and d == 0 else 1))
                i = o
        self.features = nn.Sequential(*layers)
        self.head = nn.Sequential(nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Dropout(drop), nn.Linear(i, K))

    def forward(self, x):
        return self.head(self.features(x))


class PretrainedResNet18(nn.Module):
    """ResNet18 that already learned from normal photos (ImageNet). The first layer keeps the full size.
    fine: the last stage does not shrink the picture again, so the heatmap has 8 x 8 cells and not 4 x 4 (at 64 px)."""

    def __init__(self, drop=0.2, pretrained=True, fine=False):
        super().__init__()
        os.environ.setdefault("TORCH_HOME", str(MODELS / "torch_cache"))
        from torchvision.models import ResNet18_Weights, resnet18

        net = resnet18(weights=ResNet18_Weights.IMAGENET1K_V1 if pretrained else None)
        old = net.conv1.weight.data
        net.conv1 = nn.Conv2d(2, 64, 7, 1, 3, bias=False)
        net.conv1.weight.data = old.mean(1, keepdim=True).repeat(1, 2, 1, 1) * 1.5
        if fine:
            net.layer4[0].conv1.stride = net.layer4[0].downsample[0].stride = (1, 1)
        self.features = nn.Sequential(net.conv1, net.bn1, net.relu, net.maxpool,
                                      net.layer1, net.layer2, net.layer3, net.layer4)
        self.head = nn.Sequential(nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Dropout(drop), nn.Linear(512, K))

    def forward(self, x):
        return self.head(self.features(x))


def build(name: str, width: int = 32, depth: int = 2, drop: float = 0.2, pretrained: bool = True,
          fine: bool = False) -> nn.Module:
    if name == "small_cnn":
        return SmallCNN(width, drop)
    if name == "small_resnet":
        return SmallResNet(width, depth, drop)
    if name == "resnet18":
        return PretrainedResNet18(drop, pretrained, fine)
    raise ValueError(f"unknown model: {name}")
