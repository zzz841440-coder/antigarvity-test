---
name: Stitching Quality Issues
description: Known quality issues in the panorama stitching pipeline and their root causes
type: project
---

Current stitching pipeline has critical quality issues identified in panorama_corrected2.0.jpg analysis (2026-05-05):

**Critical**: Severe global color/brightness gradient from left to right across stitched panorama (R/G ratio varies 1.22 to 0.96, B channel ranges 31.7 to 129.4). Root cause: no gain compensation or color normalization in the pipeline. `USE_HISTOGRAM_EQUALIZATION = False` in StitchingConfig.

**Major**: 38.3% black pixels remain after cropping, producing a "lens-shaped" content area. Root cause: cumulative perspective warp distortion from sequential pairwise stitching without bundle adjustment.

**Major**: Bottom region content collapses sharply (right boundary drops from col 1462 to col 1052 between y=75% and y=80%). Suspected cause: poor feature matching in the last few image pairs.

**Major**: Two visible seams at ~25% and ~60% of image width with brightness discontinuities (mean diff ~22 gray levels). Root cause: simple distance-weighted blending insufficient for large color differences between source images.

**How to apply**: When analyzing new stitching outputs, compare against these known issues to track improvement. Priority fixes are: (1) gain compensation, (2) multi-band blending, (3) bundle adjustment.
