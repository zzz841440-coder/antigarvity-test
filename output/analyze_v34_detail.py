import numpy as np
import cv2

img_path = r'E:\研究生\毕业相关\大论文\代码\第一步技术选型\全景图拼接复现\output\panorama_corrected3.4.jpg'
img_array = np.fromfile(img_path, dtype=np.uint8)
img = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
h, w = img.shape[:2]
gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

# Check left edge more carefully - why is R/B so high?
print('=== Left edge pixel analysis ===')
for col in [0, 5, 10, 20, 50, 100, 150, 166, 200, 250, 300]:
    col_data = img[:, col]
    col_gray = gray[:, col]
    valid = col_gray >= 10
    if valid.sum() > 0:
        mean_b = col_data[valid, 0].astype(float).mean()
        mean_g = col_data[valid, 1].astype(float).mean()
        mean_r = col_data[valid, 2].astype(float).mean()
        rb = mean_r / max(mean_b, 1)
        print(f'  col {col:>4}: R={mean_r:>6.1f}, G={mean_g:>6.1f}, B={mean_b:>6.1f}, R/B={rb:.3f}, brightness={col_gray[valid].mean():.1f}, valid={valid.sum()}')

# Check how many pixels are very dark (B < 5) in strip 0 and 1
print()
print('=== Dark pixel analysis in left strips ===')
for strip_idx in range(4):
    x0 = strip_idx * (w // 10)
    x1 = (strip_idx + 1) * (w // 10)
    strip = img[:, x0:x1]
    strip_gray = gray[:, x0:x1]
    strip_mask = strip_gray >= 10

    if strip_mask.sum() == 0:
        continue

    b_vals = strip[:,:,0].astype(np.float32)[strip_mask]
    r_vals = strip[:,:,2].astype(np.float32)[strip_mask]

    very_low_b = (b_vals < 5).sum()
    very_low_b_pct = very_low_b / strip_mask.sum() * 100
    zero_b = (b_vals == 0).sum()
    zero_b_pct = zero_b / strip_mask.sum() * 100

    print(f'  Strip {strip_idx} ({x0}-{x1}):')
    print(f'    B<5: {very_low_b} ({very_low_b_pct:.1f}%), B=0: {zero_b} ({zero_b_pct:.1f}%)')
    print(f'    B distribution: min={b_vals.min():.0f}, p25={np.percentile(b_vals,25):.1f}, median={np.median(b_vals):.1f}, p75={np.percentile(b_vals,75):.1f}, max={b_vals.max():.0f}')
    print(f'    R distribution: min={r_vals.min():.0f}, p25={np.percentile(r_vals,25):.1f}, median={np.median(r_vals):.1f}, p75={np.percentile(r_vals,75):.1f}, max={r_vals.max():.0f}')

# Analyze the histogram matching artifact more closely
# Compare with what v3.3 produced
print()
print('=== Comparison: v3.4 vs v3.3 expected behavior ===')
print('v3.3 R/B gradient delta: 1.209')
print('v3.4 R/B gradient delta: 18.042')
print(f'v3.4 R/B at strip 0 (leftmost): 8.308')
print(f'v3.4 R/B at strip 1: 18.962')
print(f'v3.4 R/B at strip 9 (rightmost): 0.920')
print()

# Check what the original source images look like
# The key issue: histogram matching maps the ENTIRE distribution
# If img1 overlap region has B values concentrated near 0, and img2 overlap has higher B
# The CDF matching will map img1 B=0 -> img2 B=some_value
# But for pixels OUTSIDE overlap that also have B=0, they get the same mapping
# This creates an artificial warm cast where dark pixels suddenly get boosted

# Check if G and R are saturating at 255
print('=== Saturation detail ===')
r_saturated = (img[:,:,2] == 255)
g_saturated = (img[:,:,1] == 255)
r_near_sat = (img[:,:,2] >= 250)
g_near_sat = (img[:,:,1] >= 250)
content = gray >= 10

print(f'R==255: {r_saturated.sum()} ({r_saturated[content].sum()} in content area)')
print(f'G==255: {g_saturated.sum()} ({g_saturated[content].sum()} in content area)')
print(f'R>=250: {r_near_sat.sum()} ({r_near_sat[content].sum()} in content area)')
print(f'G>=250: {g_near_sat.sum()} ({g_near_sat[content].sum()} in content area)')

# Where are the saturated pixels?
for strip_idx in range(10):
    x0 = strip_idx * (w // 10)
    x1 = (strip_idx + 1) * (w // 10) if strip_idx < 9 else w
    strip_r = img[:, x0:x1, 2]
    strip_g = img[:, x0:x1, 1]
    strip_gray = gray[:, x0:x1]
    strip_content = strip_gray >= 10
    r255 = (strip_r == 255).sum()
    g255 = (strip_g == 255).sum()
    r250 = (strip_r >= 250).sum()
    g250 = (strip_g >= 250).sum()
    print(f'  Strip {strip_idx}: R>=250={r250}, R==255={r255}, G>=250={g250}, G==255={g255}')

# LAB histogram matching specific check
# The A/B channels in LAB should be around 128 (neutral). Check deviation
print()
print('=== LAB A/B deviation from neutral (128) ===')
lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
for strip_idx in range(10):
    x0 = strip_idx * (w // 10)
    x1 = (strip_idx + 1) * (w // 10) if strip_idx < 9 else w
    strip_lab = lab[:, x0:x1]
    strip_gray = gray[:, x0:x1]
    strip_mask = strip_gray >= 10
    if strip_mask.sum() < 10:
        continue
    A = strip_lab[:,:,1].astype(np.float32)[strip_mask]
    B = strip_lab[:,:,2].astype(np.float32)[strip_mask]
    print(f'  Strip {strip_idx}: A_mean={A.mean():.1f} (dev={A.mean()-128:.1f}), B_mean={B.mean():.1f} (dev={B.mean()-128:.1f}), A_max={A.max():.0f}, B_max={B.max():.0f}')

# Key diagnostic: what happened to the B channel specifically?
print()
print('=== B channel distribution per strip ===')
for strip_idx in range(5):
    x0 = strip_idx * (w // 10)
    x1 = (strip_idx + 1) * (w // 10)
    strip_b = img[:, x0:x1, 0].astype(np.float32)
    strip_gray = gray[:, x0:x1]
    strip_mask = strip_gray >= 10
    if strip_mask.sum() < 10:
        continue
    b_vals = strip_b[strip_mask]
    hist, _ = np.histogram(b_vals, bins=10, range=(0, 255))
    total = hist.sum()
    print(f'  Strip {strip_idx}: B histogram (0-25: {hist[0]/total*100:.1f}%, 26-51: {hist[1]/total*100:.1f}%, 52-76: {hist[2]/total*100:.1f}%, 77-102: {hist[3]/total*100:.1f}%, 103-127: {hist[4]/total*100:.1f}%, 128-153: {hist[5]/total*100:.1f}%, 154-178: {hist[6]/total*100:.1f}%, 179-204: {hist[7]/total*100:.1f}%, 205-229: {hist[8]/total*100:.1f}%, 230-255: {hist[9]/total*100:.1f}%)')
