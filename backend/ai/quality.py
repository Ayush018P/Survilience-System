"""
NeuroGuard AI - Image Quality Assessment & Selective Preprocessing
===================================================================
Deterministic, lightweight quality scoring (blur, luminance, contrast, size)
and selective CLAHE low-light normalization without generative alteration.
"""

from dataclasses import dataclass
from typing import Optional, Tuple

import cv2
import numpy as np


@dataclass
class QualityReport:
    quality_score: float
    blur_score: float
    brightness: float
    contrast: float
    min_dim: int
    is_acceptable: bool
    rejection_reason: Optional[str] = None


class FaceQualityAssessor:
    """Evaluates face crop quality and applies selective low-light enhancement."""

    def __init__(
        self,
        min_face_size: int = 40,
        min_blur_variance: float = 35.0,
        min_brightness: float = 20.0,
        max_brightness: float = 245.0,
        min_contrast: float = 12.0,
    ) -> None:
        self.min_face_size = min_face_size
        self.min_blur_variance = min_blur_variance
        self.min_brightness = min_brightness
        self.max_brightness = max_brightness
        self.min_contrast = min_contrast

    def assess_face_crop(self, crop_rgb: np.ndarray) -> QualityReport:
        """Compute quality metrics for a detected face crop and check acceptance criteria."""
        if crop_rgb is None or crop_rgb.size == 0:
            return QualityReport(0.0, 0.0, 0.0, 0.0, 0, False, "empty_crop")

        h, w = crop_rgb.shape[:2]
        min_dim = min(h, w)
        gray = cv2.cvtColor(crop_rgb, cv2.COLOR_RGB2GRAY)

        blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        brightness = float(np.mean(gray))
        contrast = float(np.std(gray))

        # Normalized component scores [0, 1]
        blur_norm = min(1.0, blur_score / 200.0)
        bright_norm = max(0.0, 1.0 - abs(brightness - 128.0) / 128.0)
        contrast_norm = min(1.0, contrast / 60.0)
        size_norm = min(1.0, min_dim / 120.0)
        quality_score = round(
            0.40 * blur_norm + 0.25 * bright_norm + 0.20 * contrast_norm + 0.15 * size_norm,
            4,
        )

        reason = None
        if min_dim < self.min_face_size:
            reason = f"face_too_small ({min_dim}px < {self.min_face_size}px)"
        elif blur_score < self.min_blur_variance:
            reason = f"motion_blur ({blur_score:.1f} < {self.min_blur_variance:.1f})"
        elif brightness < self.min_brightness:
            reason = f"underexposed ({brightness:.1f} < {self.min_brightness:.1f})"
        elif brightness > self.max_brightness:
            reason = f"overexposed ({brightness:.1f} > {self.max_brightness:.1f})"
        elif contrast < self.min_contrast:
            reason = f"low_contrast ({contrast:.1f} < {self.min_contrast:.1f})"

        return QualityReport(
            quality_score=quality_score,
            blur_score=round(blur_score, 2),
            brightness=round(brightness, 2),
            contrast=round(contrast, 2),
            min_dim=min_dim,
            is_acceptable=(reason is None),
            rejection_reason=reason,
        )

    @staticmethod
    def selective_enhance_low_light(
        frame_rgb: np.ndarray, force: bool = False, luminance_threshold: float = 70.0
    ) -> Tuple[np.ndarray, bool]:
        """
        Apply CLAHE on luminance channel ONLY when the frame is genuinely dark
        or explicitly requested. Leaves well-lit frames untouched.
        """
        if frame_rgb is None or frame_rgb.size == 0:
            return frame_rgb, False

        ycrcb = cv2.cvtColor(frame_rgb, cv2.COLOR_RGB2YCrCb)
        y_channel = ycrcb[:, :, 0]
        mean_lum = float(np.mean(y_channel))

        if not force and mean_lum >= luminance_threshold:
            return frame_rgb, False

        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        ycrcb[:, :, 0] = clahe.apply(y_channel)
        enhanced_rgb = cv2.cvtColor(ycrcb, cv2.COLOR_YCrCb2RGB)
        return enhanced_rgb, True

