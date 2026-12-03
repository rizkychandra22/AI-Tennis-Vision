"""Arsitektur TrackNet (Huang et al., 2019, arXiv:1907.03698).

Susunan layer & nama parameter sengaja dibuat SAMA dengan implementasi yastrebksv/TrackNet
(juga ada salinannya di datasets/tracknet/model.py) supaya bobot pretrained `models/tracknet.pt`
bisa di-load langsung (strict=True).

Catatan lisensi: repo yastrebksv/TrackNet & bobot pretrained-nya tidak mencantumkan lisensi.
Lihat datasets/README.md sebelum dipakai di luar keperluan riset/eksperimen.
"""
import torch
import torch.nn as nn


class ConvBlock(nn.Module):
    def __init__(self, in_channels: int, out_channels: int, kernel_size: int = 3, pad: int = 1,
                 stride: int = 1, bias: bool = True):
        super().__init__()
        self.block = nn.Sequential(
            nn.Conv2d(in_channels, out_channels, kernel_size, stride=stride, padding=pad, bias=bias),
            nn.ReLU(),
            nn.BatchNorm2d(out_channels),
        )

    def forward(self, x):
        return self.block(x)


class BallTrackerNet(nn.Module):
    """Default: input 3 frame RGB berurutan (9 channel) 640x360, output heatmap 256 kelas per pixel (bola).
    Arsitektur yang sama juga dipakai TennisCourtDetector: in_channels=3 (1 frame), out_channels=15 (titik lapangan).
    """

    def __init__(self, out_channels: int = 256, in_channels: int = 9):
        super().__init__()
        self.out_channels = out_channels
        self.conv1 = ConvBlock(in_channels, 64)
        self.conv2 = ConvBlock(64, 64)
        self.pool1 = nn.MaxPool2d(kernel_size=2, stride=2)
        self.conv3 = ConvBlock(64, 128)
        self.conv4 = ConvBlock(128, 128)
        self.pool2 = nn.MaxPool2d(kernel_size=2, stride=2)
        self.conv5 = ConvBlock(128, 256)
        self.conv6 = ConvBlock(256, 256)
        self.conv7 = ConvBlock(256, 256)
        self.pool3 = nn.MaxPool2d(kernel_size=2, stride=2)
        self.conv8 = ConvBlock(256, 512)
        self.conv9 = ConvBlock(512, 512)
        self.conv10 = ConvBlock(512, 512)
        self.ups1 = nn.Upsample(scale_factor=2)
        self.conv11 = ConvBlock(512, 256)
        self.conv12 = ConvBlock(256, 256)
        self.conv13 = ConvBlock(256, 256)
        self.ups2 = nn.Upsample(scale_factor=2)
        self.conv14 = ConvBlock(256, 128)
        self.conv15 = ConvBlock(128, 128)
        self.ups3 = nn.Upsample(scale_factor=2)
        self.conv16 = ConvBlock(128, 64)
        self.conv17 = ConvBlock(64, 64)
        self.conv18 = ConvBlock(64, out_channels)
        self.softmax = nn.Softmax(dim=1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        b = x.size(0)
        x = self.pool1(self.conv2(self.conv1(x)))
        x = self.pool2(self.conv4(self.conv3(x)))
        x = self.pool3(self.conv7(self.conv6(self.conv5(x))))
        x = self.ups1(self.conv10(self.conv9(self.conv8(x))))
        x = self.ups2(self.conv13(self.conv12(self.conv11(x))))
        x = self.ups3(self.conv15(self.conv14(x)))
        x = self.conv18(self.conv17(self.conv16(x)))
        return x.reshape(b, self.out_channels, -1)
