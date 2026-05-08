import numpy as np
import cv2
import os

# Read the image
img_path = r'E:\研究生\毕业相关\大论文\代码\第一步技术选型\全景图拼接复现\output\panorama_corrected3.4.jpg'
img_array = np.fromfile(img_path, dtype=np.uint8)
img = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
if img is None:
    print('FAILED to read image')
    exit()

h, w = img.shape[:2]
print(f'Image size: {w} x {h}')
print(f'Channels: {img.shape[2] if len(img.shape)==3 else 1}')
print(f'Dtype: {img.dtype}')
print()

# Black pixel analysis
gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
black_mask = gray < 10
black_pct = black_mask.sum() / (h * w) * 100
print(f'Black pixels: {black_mask.sum()} / {h*w} = {black_pct:.2f}%')

content_mask = ~black_mask
print(f'Content pixels: {content_mask.sum()} = {(100-black_pct):.2f}%')
print()

# Divide into 10 vertical strips, analyze R/B ratio
n_strips = 10
strip_w = w // n_strips
print('=== Per-strip R/B analysis ===')
print(f'{"Strip":>5} {"x_range":>12} {"MeanL":>7} {"MeanR":>7} {"MeanG":>7} {"MeanB":>7} {"R/B":>7} {"pix_cnt":>8}')

r_b_values = []
for i in range(n_strips):
    x0 = i * strip_w
    x1 = (i+1) * strip_w if i < n_strips-1 else w
    strip = img[:, x0:x1]
    strip_gray = gray[:, x0:x1]
    strip_mask = strip_gray >= 10

    if strip_mask.sum() < 10:
        print(f'{i:>5} {x0:>5}-{x1:>5}   (no content)')
        continue

    r = strip[:,:,2].astype(np.float32)
    g = strip[:,:,1].astype(np.float32)
    b = strip[:,:,0].astype(np.float32)

    mean_r = r[strip_mask].mean()
    mean_g = g[strip_mask].mean()
    mean_b = b[strip_mask].mean()
    mean_l = strip_gray[strip_mask].mean()

    rb_ratio = mean_r / max(mean_b, 1)
    r_b_values.append(rb_ratio)

    print(f'{i:>5} {x0:>5}-{x1:>5} {mean_l:>7.1f} {mean_r:>7.1f} {mean_g:>7.1f} {mean_b:>7.1f} {rb_ratio:>7.3f} {strip_mask.sum():>8}')

# R/B gradient delta
if len(r_b_values) >= 2:
    rb_max = max(r_b_values)
    rb_min = min(r_b_values)
    rb_delta = rb_max - rb_min
    rb_std = np.std(r_b_values)
    print(f'\nR/B range: [{rb_min:.3f}, {rb_max:.3f}]')
    print(f'R/B gradient delta (max-min): {rb_delta:.3f}')
    print(f'R/B std: {rb_std:.3f}')

    q_size = n_strips // 4
    q1 = np.mean(r_b_values[:q_size])
    q2 = np.mean(r_b_values[q_size:2*q_size])
    q3 = np.mean(r_b_values[2*q_size:3*q_size])
    q4 = np.mean(r_b_values[3*q_size:])
    print(f'\nQuadrant R/B: Q1={q1:.3f}, Q2={q2:.3f}, Q3={q3:.3f}, Q4={q4:.3f}')

print()

# Seam analysis
print('=== Seam L2 analysis ===')

def find_seam_l2(img, gray, center_x, search_radius_pct=0.1):
    """Find the seam with highest L2 around center_x"""
    h, w = img.shape[:2]
    search_start = max(0, center_x - int(w * search_radius_pct))
    search_end = min(w, center_x + int(w * search_radius_pct))

    best_x = center_x
    best_l2 = 0

    for x in range(search_start + 2, search_end - 2):
        # Sample 3-pixel bands on each side
        left_band = img[:, max(0, x-3):x]
        right_band = img[:, x:min(w, x+3)]
        left_gray_band = gray[:, max(0, x-3):x]
        right_gray_band = gray[:, x:min(w, x+3)]

        # Only compare rows where both sides have content
        left_has = (left_gray_band >= 10).any(axis=1)
        right_has = (right_gray_band >= 10).any(axis=1)
        both_rows = left_has & right_has

        if both_rows.sum() < 10:
            continue

        row_indices = np.where(both_rows)[0]

        # For each valid row, compute mean pixel diff between left and right band
        diffs = []
        for row in row_indices:
            left_px = left_band[row]
            right_px = right_band[row]
            left_valid = left_gray_band[row] >= 10
            right_valid = right_gray_band[row] >= 10

            if left_valid.sum() > 0 and right_valid.sum() > 0:
                left_mean = left_px[left_valid].astype(np.float32).mean(axis=0)
                right_mean = right_px[right_valid].astype(np.float32).mean(axis=0)
                d = left_mean - right_mean
                diffs.append(d)

        if len(diffs) == 0:
            continue

        diffs = np.array(diffs)
        l2_per_row = np.sqrt((diffs**2).sum(axis=1))
        avg_l2 = l2_per_row.mean()

        if avg_l2 > best_l2:
            best_l2 = avg_l2
            best_x = x

    return best_x, best_l2

for seam_label, expected_pct in [('Seam1', 0.25), ('Seam2', 0.60)]:
    center_x = int(w * expected_pct)
    best_x, best_l2 = find_seam_l2(img, gray, center_x)

    print(f'{seam_label}: detected at col {best_x} ({best_x/w*100:.1f}% of width), L2={best_l2:.2f}')

    # Per-channel analysis at the seam
    left_band = img[:, max(0, best_x-3):best_x]
    right_band = img[:, best_x:min(w, best_x+3)]
    left_gray_band = gray[:, max(0, best_x-3):best_x]
    right_gray_band = gray[:, best_x:min(w, best_x+3)]

    left_has = (left_gray_band >= 10).any(axis=1)
    right_has = (right_gray_band >= 10).any(axis=1)
    both_rows = left_has & right_has
    row_indices = np.where(both_rows)[0]

    for ch_name, ch_idx in [('B', 0), ('G', 1), ('R', 2)]:
        diffs = []
        for row in row_indices:
            left_px = left_band[row, :, ch_idx]
            right_px = right_band[row, :, ch_idx]
            left_valid = left_gray_band[row] >= 10
            right_valid = right_gray_band[row] >= 10

            if left_valid.sum() > 0 and right_valid.sum() > 0:
                diffs.append(left_px[left_valid].mean() - right_px[right_valid].mean())

        if diffs:
            diffs = np.array(diffs, dtype=np.float32)
            ch_l2 = np.sqrt((diffs**2).mean())
            ch_diff = diffs.mean()
            print(f'  {ch_name}-L2: {ch_l2:.2f}, mean_diff: {ch_diff:.2f}')

    # R/B at the seam
    left_rb = []
    right_rb = []
    for row in row_indices[:20]:  # sample 20 rows
        left_px = left_band[row]
        right_px = right_band[row]
        left_valid = left_gray_band[row] >= 10
        right_valid = right_gray_band[row] >= 10

        if left_valid.sum() > 0:
            lm = left_px[left_valid].mean(axis=0)
            left_rb.append(lm[2] / max(lm[0], 1))
        if right_valid.sum() > 0:
            rm = right_px[right_valid].mean(axis=0)
            right_rb.append(rm[2] / max(rm[0], 1))

    if left_rb and right_rb:
        print(f'  R/B: left={np.mean(left_rb):.3f}, right={np.mean(right_rb):.3f}')
    print()

# Saturation check
print('=== Saturation ===')
for ch_name, ch_idx in [('B', 0), ('G', 1), ('R', 2)]:
    ch = img[:,:,ch_idx]
    print(f'{ch_name}: max={ch.max()}, >=250: {(ch>=250).sum()}, ==255: {(ch==255).sum()}')

# Bottom content collapse analysis
print()
print('=== Bottom content collapse ===')
for pct in [0.5, 0.8, 0.9, 0.95]:
    row_idx = int(h * pct)
    row_gray = gray[row_idx, :]
    content_cols = np.where(row_gray >= 10)[0]
    if len(content_cols) > 0:
        print(f'  At {pct*100:.0f}% height (row {row_idx}): content spans col {content_cols[0]}-{content_cols[-1]}, width={content_cols[-1]-content_cols[0]}px')
    else:
        print(f'  At {pct*100:.0f}% height (row {row_idx}): no content')

# Brightness gradient analysis
print()
print('=== Brightness gradient (left to right) ===')
n_sections = 5
section_w = w // n_sections
for i in range(n_sections):
    x0 = i * section_w
    x1 = (i+1) * section_w if i < n_sections-1 else w
    section_gray = gray[:, x0:x1]
    section_mask = section_gray >= 10
    if section_mask.sum() > 0:
        mean_brightness = section_gray[section_mask].mean()
        print(f'  Section {i+1} ({x0}-{x1}): mean brightness = {mean_brightness:.1f}')

print()
print('=== LAB color space analysis ===')
lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
for i in range(n_strips):
    x0 = i * strip_w
    x1 = (i+1) * strip_w if i < n_strips-1 else w
    strip_lab = lab[:, x0:x1]
    strip_gray = gray[:, x0:x1]
    strip_mask = strip_gray >= 10

    if strip_mask.sum() < 10:
        continue

    L = strip_lab[:,:,0].astype(np.float32)[strip_mask].mean()
    A = strip_lab[:,:,1].astype(np.float32)[strip_mask].mean()
    B = strip_lab[:,:,2].astype(np.float32)[strip_mask].mean()
    print(f'  Strip {i} ({x0}-{x1}): L={L:.1f}, A={A:.1f}, B={B:.1f}')
