---
name: Stitching Quality Issues
description: Known quality issues in the panorama stitching pipeline and their root causes, with version history
type: project
---

## Version History

### v2.0 Baseline (panorama_corrected2.0.jpg) - Before gain compensation
- **Critical**: Severe global color/brightness gradient left to right (R/G ratio 1.22->0.96, B channel 31.7->129.4). R/B gradient delta = 0.750.
- **Major**: Two visible seams at ~25% and ~60% width, brightness jumps L2=65.4 and L2=14.3
- **Major**: 39.7% black pixels, lens-shaped content area from cumulative warp
- **Major**: Bottom region content collapse (right boundary drops from col 1462 to 1052)

### v3.0 (panorama_corrected3.0.jpg) - Per-channel gain compensation (FAILED)
- **Result**: Color consistency WORSENED significantly
- R/B gradient delta: 1.643 (+119% vs v2.0)
- Left quarter R/B=2.628 (extreme warm cast from overcorrection)
- Color inversion, saturation clipping introduced
- Worst seams: L2=82.7 and L2=90.8

### v3.1 (panorama_corrected3.1.jpg) - Luminance-only gain compensation
- **Result**: No color inversion, seams improved, but R/B gradient still worse than baseline
- R/B gradient delta: 1.251 (+67% vs v2.0 baseline)
- Left quarter R/B=1.823, Right quarter R/B=1.011
- Q2 R/B=1.999 (anomalously high, gain=1.6 amplified original imbalance)
- Seam quality: All L2 < 25, max ~11-25 (MASSIVELY improved from v2.0's 65.4)
- No saturation clipping (max pixel=243), no color inversion
- Black pixels: 38.4% (unchanged)
- Bottom content collapse persists (right side bottom drops from 1180 to 814)
- New issue: Non-monotonic brightness curve (peak 139 at 50%, valley 50 at 60%, rise to 107 at 70%)
- Gain params: Pair1 gain=1.6 (hit ceiling, lum1=64.7->lum2=109.0), Pair2 gain=0.861 (lum1=92.8->lum2=80.0)

### v3.2 (panorama_corrected3.2.jpg) - White balance R/B normalization + narrowed gain 0.8-1.2
- **Result**: Mixed. Seams improved further, but R/B gradient WORSENED vs v3.1
- R/B gradient delta: 1.482 (worse than v3.1's 1.251, approaching v3.0 failure level)
- R/B range: [0.919, 2.402] across 10 strips (std=0.545)
- Q1 R/B=2.336 (warm), Q2 R/B=1.828, Q3 R/B=1.361, Q4 R/B=0.971 (neutral-cool)
- Seam L2: Seam1=3.94 (excellent), Seam2=19.52 (good, improved from v3.1's ~25)
- R channel saturation: 6493 pixels >=250, 101 pixels ==255 (R clipping introduced)
- Gain params: Pair1 gain=1.200, Pair2 gain=0.847

### v3.3 (panorama_corrected3.3.jpg) - Bidirectional WB + dark pixel exclusion + saturation protection (CURRENT)
- **Result**: R/B gradient improved vs v3.2 but Seam2 severely degraded
- R/B gradient delta: 1.209 (improved from v3.2's 1.482, still 61% worse than v2.0 baseline 0.750)
- R/B range: [0.919, 2.129] across 10 strips (std=0.448)
- Q1 R/B=2.156, Q2 R/B=1.818, Q3 R/B=1.333, Q4 R/B=0.986
- Seam L2: Seam1=6.61 (acceptable), Seam2=41.79 (SEVERE regression from v3.2's 19.52)
- Seam2 breakdown: B-L2=48.83, B mean_diff=-19.32 (blue jump at col 999)
- R/B at Seam2: 1.25->0.84 (warm-to-cool color temperature jump)
- Saturation: 0 pixels >=250 (protection working), max R=254
- Black pixels: 39.62%
- Brightness gradient: Left=63.6, Center=94.9, Right=134.5 (2.1x ratio)
- Bottom collapse: width 1563->612->479px at 50%/80%/95% height
- Gain params: Pair1 gain=1.200, Pair2 gain=0.950
- WB params: img1 blend=0.6, img2 blend=0.3, dark exclusion <30, saturation clip=245
- Key finding: img2 blend=0.3 too weak to fix Seam2 R/B mismatch

### Root Cause Analysis
1. Luminance-only gain preserves color temperature (good -- avoids v3.0 disaster) but does NOT fix R/B imbalance
2. When gain=1.2 multiplies low-brightness pixels with high R/B, the warm cast persists
3. The +/-15% R/B correction limit is too conservative - source images have R/B ratios of 2.0-3.0+ that need much larger corrections
4. Sequential stitching accumulates: img1 corrected twice, img2 corrected once, asymmetric error
5. Original source images have inherent R/B imbalance that requires white-balance correction, not brightness scaling
6. Dark/black boundary pixels have extremely high R/B ratios (3.0-5.5) that may contaminate overlap region statistics
7. Bottom content collapse persists (geometric warp issue, not color)

### v3.4 (panorama_corrected3.4.jpg) - LAB histogram matching (CATASTROPHIC FAILURE)
- **Result**: All metrics are worst across all versions. B channel collapsed near 0 on left side.
- R/B gradient delta: 18.042 (+2396% vs v2.0 baseline, +1393% vs v3.3)
- R/B range: [0.920, 18.962] across 10 strips -- strip 1 has R/B=18.962
- Strip 0-1: 99.7-99.8% of B channel values < 25, median B = 1-2
- Seam1 L2: 65.23 (back to v2.0 baseline level, worst since v2.0)
- Seam2 L2: 48.46 (worse than v3.3's 41.79)
- R saturation: 57,347 pixels == 255 (catastrophic, vs 0 in v3.3)
- G saturation: 28,835 pixels == 255
- LAB A/B deviation: Strip 1 A=138.5, B=144.6 (extreme warm shift from neutral 128)
- LAB B max reaches 201 in strips 2-4
- Root cause: Histogram matching maps entire img1 including non-overlap regions. When img1 B channel in overlap is already low, CDF matching compresses it further to near-zero. The mapping applies to ALL pixels of img1, not just overlap -- dark boundary pixels with B~0 stay at B~0 while brighter pixels get their B reduced.
- Key lesson: Histogram matching in LAB space is fundamentally unsuitable when source images have very different B channel distributions. It amplifies rather than corrects the imbalance.

### v4.0 (panorama_corrected4.0.jpg) - Post-stitching segmented white balance
- **Strategy**: Stitch without color correction (v2.0 behavior), then post-process: divide into 4 segments by width, normalize brightness and WB to match rightmost segment (R/B=0.99)
- **R/B gradient delta**: 0.421 (BEST EVER, 56% improvement vs v2.0 baseline 0.750/0.962)
- **R/B range**: [0.550, 0.971] across 10 strips
- **Critical overshoot**: R/B everywhere < 1.0 (entire image is COOL/blue-shifted). v2.0 was warm (R/B 0.92-1.69), v4.0 overcorrected to cool (R/B 0.55-0.97)
- **Seam L2**: Seam1=26.7, Seam2=42.98 (actual stitching seam). Segment boundaries L2: 26.7/27.0/26.9
- **B channel saturation**: 92,055 pixels >=250 (7.47% of content). Seg1 has 16% B>=250 (severe blue clipping). Strip 4 has 27.3% B>=250
- **Key problem: Seam-segment misalignment**: Stitching seam2 at col 1030 falls INSIDE post-processing segment 2 (col 866-1299). Uniform per-segment correction cannot fix intra-segment color jumps. R/B at seam2 jumps from 0.679 to 0.490 (0.189 jump)
- **Segment boundary 2->3**: Severe R/B jump from 0.754 to 1.062 (0.308 jump) -- overshoot at col 1299
- **Brightness gradient**: 60.7 -> 102.1 -> 115.9 -> 132.8 (2.19x, slightly worse than v3.3's 2.1x)
- **Correction params**: ref=seg3, lum=133.1, R/B=0.99. seg0: lum_gain=1.400, r_scale=0.600, b_scale=1.600. seg1: lum_gain=1.276, r_scale=0.623, b_scale=1.600
- **Non-monotonic R/B**: 4 inversions across 10 strips (not smooth gradient)
- **Black pixels**: 39.8% (unchanged across all versions -- geometric issue)
- **Bottom collapse**: 1585 -> 626 -> 501 px at 50%/80%/95% height (unchanged)

### v5.0 (panorama_corrected5.0.jpg) - Seam-aligned 2-segment correction with conservative params (CURRENT)
- **Strategy**: Auto-detect seam at col 410, 2 segments (not 4). Conservative: b_scale cap 1.15, r_scale floor 0.85. Saturation clamp [0,245]. 100px gradient transition.
- **R/B gradient delta**: 0.911 (WORSENED 116% vs v4.0's 0.421, worse than v2.0 baseline 0.750)
- **R/B range**: [0.927, 1.838] across 10 strips (std=0.298). Entire image is warm (R/B > 0.9).
- **Seam1 at col 410 (detected)**: Overall L2=9.73 (good), R/B jump=0.421 (moderate). R/B transitions from 1.60 to 2.02.
- **Seam2 at col 1030 (ORIGINAL stitch seam)**: Overall L2=55.93 (SEVERE), B-L2=70.94 (B channel crash). R/B jumps from 0.999 to 0.661 (extreme cool shift).
- **Transition zone at col 410**: NOT gradual -- R/B jumps from 1.56 to 1.97 within 10px (col 400->410). The 100px gradient is invisible in R/B profile.
- **Saturation**: B>=250: 64 (0.01%, excellent). R>=250: 691 (0.06%, minimal). Saturation protection working perfectly.
- **Brightness gradient**: 72.8 -> 115.7 (1.59x ratio, best since v2.0)
- **Non-monotonicity**: 15 inversions in 57 samples (SEVERE oscillation, worst across all versions)
- **Critical col 1050 anomaly**: R/B=0.590 (extreme cool spike, 40% below neighbors). B mean=100.1 vs R mean=44.6. This is at seam2 boundary.
- **Black pixels**: 38.7% (unchanged)
- **Bottom collapse**: 1615 -> 629 -> 504 at 50%/80%/95% height (unchanged)
- **Correction params**: ref=seg1 (R/B=1.25, lum=118.8). seg0: lum_gain=1.500, r_scale=0.874, b_scale=1.145
- **Root problem**: Only corrected segment 0 (left of col 410). The RIGHT side (col 410-1733) was NOT corrected despite having R/B=1.43-2.14 in center and dropping to 0.93 at right edge. The v4.0 approach of correcting ALL segments to match the reference was better.

### v5.1 (panorama_corrected5.1.jpg) - 6-segment correction with color jump detection (CURRENT BEST)
- **Strategy**: Color-jump seam detection found 5 seams at [402, 696, 845, 946, 1059], creating 6 segments. All segments corrected to reference segment 5 (rightmost). Conservative params: r_scale [0.80, 1.20], b_scale [0.80, 1.30]. Saturation clamp [0,245], 100px transition.
- **R/B gradient delta**: 0.350 (BEST EVER, 17% better than v4.0's 0.421, 53% better than v2.0's 0.750)
- **R/B range**: [0.920, 1.270] across 10 strips (std=0.109). NO cold overshoot (entire image R/B > 0.9).
- **Quadrant R/B**: Q1=1.172, Q2=1.183, Q3=1.175, Q4=0.989. Left 75% is mildly warm, right 25% neutral.
- **Seam quality**: All seams L2 < 19. col 402: L2=4.92, col 696: L2=9.09, col 845: L2=11.22, col 946: L2=14.76, col 1059: L2=18.59. BEST seam quality across all versions.
- **Saturation**: B>=250: 808 pixels (0.07%), R>=250: 65 pixels (0.01%). Excellent, near-zero clipping.
- **Col 1059 zone**: R/B dips to 0.806 at col 1040 (cool pocket), then jumps to 1.385 at col 1115. This is the transition from Seg4 to Seg5, which is the original stitching seam boundary.
- **Vertical R/B gradient**: Significant. Row 30%: R/B=0.881, Row 50%: R/B=1.145, Row 70%: R/B=1.642, Row 80%: R/B=1.822. Bottom region is much warmer than top. Horizontal correction cannot fix this vertical component.
- **Oscillation in Strip 4-6**: R/B goes 1.169->1.129->1.247 across strips. Per-row analysis shows huge vertical variation (Strip 4: R/B=0.728 at 30% vs 2.119 at 70%).
- **Brightness**: range [66.2, 144.2], ratio=2.18x. Strip 0 is darkest (lum=66.2), Strip 7 is brightest (lum=144.2). Brightness gradient still present but not a color artifact.
- **Black pixels**: 39.4% (unchanged across all versions -- geometric issue)
- **Bottom collapse**: 1586->1083->642->567->511 at 50%/70%/80%/90%/95% height (unchanged)
- **Overall score**: 76.5/100

### Recommended Fix Strategy (Updated Priority for v6.0)
1. **Major: Address vertical R/B gradient**. Horizontal correction has reached near-optimal (R/B delta=0.350). Remaining gradient has significant vertical component: R/B varies from 0.88 (top) to 1.82 (bottom). This is the dominant remaining color inconsistency.
2. **Major: Fix col 1030-1060 cool pocket**. R/B dips to 0.80 at col 1040, jumps to 1.38 at col 1115. This zone straddles the Seg4/Seg5 boundary and the original stitching seam. The 100px transition may be too narrow for this large R/B difference.
3. **Minor: Investigate narrow segments (Seg2-4)**. Seg2 (149px), Seg3 (101px), Seg4 (113px) may have noisy statistics. Consider merging adjacent segments with similar correction needs.
4. **Long-term**: Vertical color correction (per-segment, per-row or per-block), multi-band blending, geometric correction for bottom collapse.

## Why:
Eight iterations have converged: 6-segment horizontal correction (v5.1) achieves the best R/B delta (0.350) and best seam quality (max L2=18.6) simultaneously. The remaining color inconsistency is dominated by a VERTICAL R/B gradient (0.88 at top to 1.82 at bottom) that horizontal-only correction cannot address. The col 1030-1060 transition zone still shows a cool pocket artifact.

## How to apply:
When analyzing new stitching outputs, compare against these targets: R/B delta <0.35 (v5.1 best=0.350), Seam L2 <20 (v5.1 max=18.59), max pixel <250, R/B per quadrant 0.9-1.2. CRITICAL: now also check VERTICAL R/B gradient as it's the dominant remaining issue. The panorama has 5 detected seams at approximately col 402/696/845/946/1059. NEVER use histogram matching. For segmented correction, correct ALL segments.
