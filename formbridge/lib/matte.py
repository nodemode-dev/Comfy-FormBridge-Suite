import math

import torch
import torch.nn.functional as F

LUMA = (0.2126, 0.7152, 0.0722)


def as_images(x):
    x = torch.as_tensor(x, dtype=torch.float32)
    if x.ndim == 3:
        x = x.unsqueeze(0)
    if x.shape[-1] > 3:
        x = x[..., :3]
    if x.shape[-1] == 1:
        x = x.expand(*x.shape[:-1], 3)
    return x.contiguous()


def as_masks(m):
    m = torch.as_tensor(m, dtype=torch.float32)
    if m.ndim == 2:
        m = m.unsqueeze(0)
    if m.ndim == 4:
        m = m[..., 0] if m.shape[-1] <= 4 else m[:, 0]
    return m.contiguous()


def resize_images(x, h, w):
    if x.shape[1] == h and x.shape[2] == w:
        return x
    y = F.interpolate(x.movedim(-1, 1), size=(h, w), mode="bilinear", align_corners=False)
    return y.movedim(1, -1).contiguous()


def resize_masks(m, h, w):
    if m.shape[1] == h and m.shape[2] == w:
        return m
    y = F.interpolate(m.unsqueeze(1), size=(h, w), mode="bilinear", align_corners=False)
    return y[:, 0].clamp(0.0, 1.0).contiguous()


def repeat_to(x, n):
    if x.shape[0] == n:
        return x
    idx = torch.arange(n) % x.shape[0]
    return x[idx]


def hold_to(x, n):
    if x.shape[0] >= n:
        return x[:n]
    idx = torch.clamp(torch.arange(n), max=x.shape[0] - 1)
    return x[idx]


def composite(plate, shot, matte, keep_untouched=True):
    plate = as_images(plate)
    n, h, w, _ = plate.shape
    shot = repeat_to(resize_images(as_images(shot), h, w), n)
    m = repeat_to(resize_masks(as_masks(matte), h, w), n).clamp(0.0, 1.0)
    mc = m.unsqueeze(-1)
    blend = plate * (1.0 - mc) + shot * mc
    inside = mc > 0
    if keep_untouched:
        comp = torch.where(inside, blend, plate)
    else:
        comp = blend
    layer = torch.where(inside, shot, torch.zeros_like(shot))
    return comp, layer


def dilate(m, r):
    r = int(r)
    if r <= 0:
        return m
    k = 2 * r + 1
    x = m.unsqueeze(1)
    x = F.max_pool2d(x, (1, k), stride=1, padding=(0, r))
    x = F.max_pool2d(x, (k, 1), stride=1, padding=(r, 0))
    return x[:, 0]


def erode(m, r):
    return 1.0 - dilate(1.0 - m, r)


def gaussian_kernel(sigma):
    rad = max(1, int(math.ceil(sigma * 3)))
    t = torch.arange(-rad, rad + 1, dtype=torch.float32)
    k = torch.exp(-0.5 * (t / sigma) ** 2)
    return k / k.sum(), rad


def blur(m, sigma):
    if sigma <= 0:
        return m
    k, rad = gaussian_kernel(float(sigma))
    x = m.unsqueeze(1)
    x = F.pad(x, (rad, rad, 0, 0), mode="replicate")
    x = F.conv2d(x, k.view(1, 1, 1, -1))
    x = F.pad(x, (0, 0, rad, rad), mode="replicate")
    x = F.conv2d(x, k.view(1, 1, -1, 1))
    return x[:, 0]


def blur_images(x, sigma):
    n, h, w, c = x.shape
    y = blur(x.movedim(-1, 1).reshape(n * c, h, w), sigma)
    return y.reshape(n, c, h, w).movedim(1, -1)


def temporal_max(m, r):
    if r <= 0 or m.shape[0] < 2:
        return m
    x = m.permute(1, 2, 0).reshape(1, -1, m.shape[0])
    x = F.max_pool1d(F.pad(x, (r, r), mode="replicate"), 2 * r + 1, stride=1)
    return x.reshape(m.shape[1], m.shape[2], -1).permute(2, 0, 1).contiguous()


def temporal_mean(x, r):
    if r <= 0 or x.shape[0] < 2:
        return x
    n = x.shape[0]
    out = torch.empty_like(x)
    for i in range(n):
        out[i] = x[max(0, i - r):min(n, i + r + 1)].mean(0)
    return out


def steady_matte(m, grow, feather, steady):
    m = temporal_max(m, int(steady))
    m = dilate(m, grow)
    m = temporal_mean(m, int(steady))
    m = blur(m, feather / 2.0)
    return m.clamp(0.0, 1.0)


def luma(x):
    w = torch.tensor(LUMA, dtype=x.dtype)
    return (x[..., :3] * w).sum(-1)


def structure(x):
    l = torch.log(luma(x).clamp(min=1e-4))
    return l - blur(l.unsqueeze(0), 4.0)[0]


def hann(h, w):
    return torch.outer(torch.hann_window(h, periodic=False), torch.hann_window(w, periodic=False))


def _sub(c, i, n):
    a = c[(i - 1) % n]
    b = c[i]
    d = c[(i + 1) % n]
    den = a - 2 * b + d
    if abs(float(den)) < 1e-12:
        return 0.0
    return float(0.5 * (a - d) / den)


def phase_shift(ref, mov, weight):
    win = hann(ref.shape[0], ref.shape[1]) * weight
    a = (ref - (ref * win).sum() / win.sum().clamp(min=1e-6)) * win
    b = (mov - (mov * win).sum() / win.sum().clamp(min=1e-6)) * win
    fa = torch.fft.rfft2(a)
    fb = torch.fft.rfft2(b)
    r = fa * fb.conj()
    r = r / r.abs().clamp(min=1e-9)
    c = torch.fft.irfft2(r, s=a.shape)
    h, w = c.shape
    i = int(torch.argmax(c))
    py, px = divmod(i, w)
    dy = py + _sub(c[:, px], py, h)
    dx = px + _sub(c[py, :], px, w)
    if dy > h / 2:
        dy -= h
    if dx > w / 2:
        dx -= w
    return -dy, -dx


def shift_images(x, dy, dx):
    n, h, w, _ = x.shape
    ys = torch.linspace(-1, 1, h) if h > 1 else torch.zeros(1)
    xs = torch.linspace(-1, 1, w) if w > 1 else torch.zeros(1)
    gy, gx = torch.meshgrid(ys, xs, indexing="ij")
    out = torch.empty_like(x)
    for i in range(n):
        sy = 2.0 * float(dy[i]) / max(h - 1, 1)
        sx = 2.0 * float(dx[i]) / max(w - 1, 1)
        if sy == 0 and sx == 0:
            out[i] = x[i]
            continue
        grid = torch.stack((gx + sx, gy + sy), -1).unsqueeze(0)
        y = F.grid_sample(x[i:i + 1].movedim(-1, 1), grid, mode="bilinear",
                          padding_mode="border", align_corners=True)
        out[i] = y[0].movedim(0, -1)
    return out


def measure_shifts(plate, shot, matte, max_shift=8, steady=2, work=512):
    n, h, w, _ = plate.shape
    s = min(1.0, work / max(h, w))
    hh, ww = max(8, int(round(h * s))), max(8, int(round(w * s)))
    p = resize_images(plate, hh, ww)
    g = resize_images(shot, hh, ww)
    keep = 1.0 - dilate(resize_masks(matte, hh, ww), 2).clamp(0, 1)
    dys, dxs = [], []
    for i in range(n):
        if float(keep[i].sum()) < 64:
            dys.append(0.0)
            dxs.append(0.0)
            continue
        dy, dx = phase_shift(structure(p[i]), structure(g[i]), keep[i])
        dy, dx = dy / s, dx / s
        if abs(dy) > max_shift or abs(dx) > max_shift:
            dy, dx = 0.0, 0.0
        dys.append(dy)
        dxs.append(dx)
    dy = torch.tensor(dys)
    dx = torch.tensor(dxs)
    r = int(steady) + 1
    if n > 1 and r > 0:
        def smooth(v):
            med = torch.stack([v[max(0, i - r):i + r + 1].median() for i in range(n)])
            return torch.stack([med[max(0, i - r):i + r + 1].mean() for i in range(n)])
        dy, dx = smooth(dy), smooth(dx)
    return dy, dx


def colour_gain(plate, shot, matte, ring=6, steady=2):
    n = plate.shape[0]
    band = (dilate(matte, ring) - dilate(matte, 1)).clamp(0, 1) > 0.5
    gains = torch.zeros(n, 3)
    for i in range(n):
        sel = band[i]
        if int(sel.sum()) < 16:
            continue
        p = plate[i][sel]
        g = shot[i][sel]
        ok = (luma(p) > 0.01) & (luma(g) > 0.01)
        if int(ok.sum()) < 16:
            continue
        lr = torch.log(p[ok].clamp(min=1e-4)) - torch.log(g[ok].clamp(min=1e-4))
        lo = torch.quantile(lr, 0.1, dim=0)
        hi = torch.quantile(lr, 0.9, dim=0)
        lr = torch.minimum(torch.maximum(lr, lo), hi)
        gains[i] = lr.mean(0).clamp(-0.4, 0.4)
    gains = temporal_mean(gains, int(steady))
    return torch.exp(gains)


def noise_level(x, frames=3):
    n = x.shape[0]
    idx = sorted(set([0, n // 2, n - 1]))[:frames]
    vals = []
    for i in idx:
        f = x[i]
        d = f - blur_images(f.unsqueeze(0), 1.0)[0]
        flat = blur(d.abs().mean(-1).unsqueeze(0), 3.0)[0]
        thr = torch.quantile(flat.flatten(), 0.3)
        sel = flat <= thr
        dd = d[sel]
        if dd.shape[0] < 16:
            continue
        med = dd.median(0).values
        vals.append(1.4826 * (dd - med).abs().median(0).values)
    if not vals:
        return torch.zeros(3)
    return torch.stack(vals).median(0).values


def add_grain(plate, shot, matte, amount=1.0, seed=0):
    lp = noise_level(plate)
    ls = noise_level(shot)
    add = torch.sqrt((lp ** 2 - ls ** 2).clamp(min=0.0)) * float(amount)
    if float(add.max()) <= 0:
        return shot
    unit = 1.0 / 0.53
    out = shot.clone()
    for i in range(shot.shape[0]):
        g = torch.Generator().manual_seed(int(seed) + i)
        nz = torch.randn(shot.shape[1:], generator=g)
        nz = blur_images(nz.unsqueeze(0), 0.5)[0] * unit
        out[i] = shot[i] + nz * add * (matte[i] > 0).unsqueeze(-1)
    return out


def fit(plate, shot, matte, grow=8, feather=12, steady=2, align=True, grain=True, max_shift=8):
    plate = as_images(plate)
    n, h, w, _ = plate.shape
    shot = as_images(shot)
    n = min(n, shot.shape[0])
    plate = plate[:n]
    shot = resize_images(shot[:n], h, w)
    m = hold_to(resize_masks(as_masks(matte), h, w), n)
    if float(m.max()) <= 0:
        return plate.clone(), torch.zeros(n, h, w)
    if align:
        dy, dx = measure_shifts(plate, shot, m, max_shift, steady)
        shot = shift_images(shot, dy, dx)
    out = steady_matte(m, grow, feather, steady)
    gain = colour_gain(plate, shot, (out > 0.5).float(), ring=max(4, feather // 2), steady=steady)
    shot = shot * gain.view(n, 1, 1, 3)
    if grain:
        shot = add_grain(plate, shot, out)
    return shot, out


def _touches_edge(m):
    return bool(m[0].any() or m[-1].any() or m[:, 0].any() or m[:, -1].any())


def follow(masks, edit_mask=None, patience=2, grow=0, zone=0.0625):
    masks = as_masks(masks)
    n, h, w = masks.shape
    reach = max(1, int(round(zone * w)))
    out = torch.zeros(n, h, w)
    last = None
    gap = 0
    gone = False
    for t in range(n):
        cur = masks[t] > 0.5
        if t == 0 and edit_mask is not None:
            e = resize_masks(as_masks(edit_mask)[:1], h, w)[0] > 0.5
            near = dilate(e.float().unsqueeze(0), reach)[0] > 0.5
            cur = (cur & near) if bool((cur & near).any()) else e
        if gone:
            continue
        if bool(cur.any()) and last is not None:
            near = dilate(last.float().unsqueeze(0), reach * (gap + 1))[0] > 0.5
            cur = cur & near
        if bool(cur.any()):
            out[t] = cur.float()
            last = cur
            gap = 0
            continue
        if last is None:
            continue
        if _touches_edge(last):
            gone = True
            continue
        gap += 1
        if gap <= int(patience):
            out[t] = last.float()
        else:
            last = None
            gap = 0
    if grow > 0:
        out = dilate(out, int(grow))
    return out.clamp(0.0, 1.0)


def keyframe_guide(frames, width, height, keys):
    frames, width, height = int(frames), int(width), int(height)
    guide = torch.zeros(frames, height, width, 3)
    km = torch.zeros(frames, height, width)
    for frame, img in keys:
        f = min(max(int(frame), 0), frames - 1)
        img = as_images(img)[:1]
        if img.shape[1] != height or img.shape[2] != width:
            img = F.interpolate(img.movedim(-1, 1), size=(height, width), mode="nearest").movedim(1, -1)
        guide[f] = img[0].clamp(0.0, 1.0)
        km[f] = 1.0
    return guide, km
