"""The sifaka's textures: fur strands grown along the coat's direction, markings, normals, roughness, the eye and the
fur-card atlas. NumPy only; colours were matched to a reference photo."""
import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter
import sifaka_geometry as S
from sifaka_geometry import sst

rgb = lambda *c: np.array(c, float) / 255.0
WHITE, CREAM, TAN, TAILC = rgb(233, 229, 219), rgb(217, 206, 184), rgb(178, 157, 130), rgb(212, 205, 193)
CH_DARK, CH_MID, CH_TIP = rgb(27, 12, 9), rgb(74, 27, 14), rgb(164, 72, 34)
BLACK, BRIDGE, LEATHER, EARC = rgb(64, 60, 70), rgb(172, 168, 178), rgb(60, 62, 76), rgb(31, 31, 35)
BULBC, LIDC, WARM, FINGER = rgb(46, 48, 55), rgb(47, 45, 54), rgb(186, 164, 134), rgb(150, 147, 154)
SKIN, NAIL, MOUTH = rgb(64, 57, 58), rgb(24, 21, 21), rgb(74, 40, 42)


def mix(a, b, t):
    t = np.asarray(t, float); t = t[:, None] if t.ndim == 1 else t
    return a * (1 - t) + b * t


def base_color(P, N, noise):
    """Coat colour at skin points P with normals N. noise (cm, streaked along the fur) feathers every edge."""
    n = len(P); Q = P.copy(); Q[:, 0] = np.abs(Q[:, 0]); L = S.limb_dist(P)
    col = np.tile(WHITE, (n, 1))
    # warm grey-tan saddle over the lower back and rump, fading up the back and onto the flanks and tail root
    back = sst(-.15, .7, N[:, 1]) * sst(24.0, 30.5, Q[:, 2] + noise) * sst(51.0, 31.0, Q[:, 2] + noise * 7) * sst(2.4, .2, L["trunk"][1])
    col = mix(col, TAN, back * .72)
    t = L["tail"]; on_tail = sst(1.2, .2, t[1]) * (Q[:, 1] > 6)
    col = mix(col, TAILC, on_tail * .55); col = mix(col, TAN, on_tail * sst(.12, .0, t[0]) * .45)
    crown = np.exp(-((Q[:, 2] - 64.6) / 1.5) ** 2 - (Q[:, 0] / 2.6) ** 2) * sst(0, -3, Q[:, 1])
    col = mix(col, CREAM, crown * .75)
    ch = S.chestnut(P, N) + noise * .75
    a = sst(-.10, .14, ch)
    cc = mix(np.tile(CH_TIP, (n, 1)), CH_MID, sst(.12, .95, ch + noise * .6)); cc = mix(cc, CH_DARK, sst(.65, 1.6, ch + noise * .5))
    col = mix(col, cc, a)
    dark, bridge, leather, rim, warm = S.face_masks(P)
    head = (Q[:, 2] > 55.2) & (Q[:, 0] < 7.5)
    dk = np.clip(dark + noise * .55 * (dark > .02) * (dark < .98), 0, 1) * head
    col = mix(col, WARM, np.clip(warm + noise * .5 * (warm > .02), 0, 1) * head * .62)
    col = mix(col, BLACK, sst(.18, .72, dk)); col = mix(col, BRIDGE, np.clip(bridge * (.86 + noise * 1.1), 0, 1) * head)
    em = S.ear_mask(P); col = mix(col, EARC, sst(.2, .7, em + noise * .4 * (em < .95)))
    fing = (Q - S.WRIST) @ S.HAND_D; onh = (L["hand"][1] < 2.0); col = mix(col, CREAM, onh * sst(-3, 0, fing) * sst(4.5, 2.0, fing) * .35)
    col = mix(col, FINGER, onh * sst(3.0, 6.0, fing + noise * 1.5) * .75); toe = (Q - S.BALL) @ S.FOOT_D; col = mix(col, FINGER, (Q[:, 2] < 3.2) * sst(-3.5, 2.0, toe + noise * 2) * (L["foot"][1] < 2.5) * .70)
    pm = S.palm_mask(P, N); tip = S.tip_mask(P)
    col = mix(col, SKIN, np.clip(pm, 0, 1)); col = mix(col, SKIN * .72, tip)
    nl = S.nail_mask(P); col = mix(col, NAIL, nl)
    eyeish = np.hypot(Q[:, 0] - 2.25, Q[:, 2] - 60.95) < 2.0; skin_c = np.where(eyeish[:, None], LIDC, LEATHER) * (1 + .5 * noise[:, None] * .4)
    mq = S.muz(Q); skin_c = mix(skin_c, BULBC, sst(-8.75, -9.1, mq[:, 1]) * ~eyeish); skin_c = mix(skin_c, BULBC, sst(57.75, 57.3, mq[:, 2]) * ~eyeish * .8)
    col = mix(col, skin_c, leather * head); col = mix(col, rgb(17, 15, 17), rim * head)
    X, Y, zz = S.lid_coords(Q); corner = np.exp(-((X + .86) / .16) ** 2 - ((Y + .34) / .10) ** 2) * (zz > 0) * head; col = mix(col, rgb(96, 58, 60), corner * .7)
    col = mix(col, rgb(9, 9, 10), sst(.10, .0, S.nostril(Q)) * head); col = mix(col, rgb(12, 11, 12), sst(.09, .03, np.abs(S._mouth_mid(Q))) * head * sst(-5.5, -5.9, Q[:, 1]))
    q = S.mouth_slot(Q); lining = (np.abs(q) < .12) * (Q[:, 1] < -5.0) * head                       # everything facing the gap between the lips
    col = mix(col, MOUTH * .45, lining); leather = np.maximum(leather, lining)
    bare = np.maximum.reduce([pm, tip, nl, leather * head, rim * head, em])
    return col, bare, np.maximum(np.maximum(leather, rim) * head, em * .55), nl


def rasterize(uv, attr, N):
    """uv (T,3,2) in 0..1, attr (T,3,K): (pixel index, triangle index, barycentrics) of every covered texel, vectorised."""
    px = uv * N
    lo = np.clip(np.floor(px.min(1)).astype(int), 0, N - 1); hi = np.clip(np.ceil(px.max(1)).astype(int), 0, N - 1)
    w = hi - lo + 1; cnt = w[:, 0] * w[:, 1]
    d = (px[:, 1, 1] - px[:, 2, 1]) * (px[:, 0, 0] - px[:, 2, 0]) + (px[:, 2, 0] - px[:, 1, 0]) * (px[:, 0, 1] - px[:, 2, 1])
    ok = np.abs(d) > 1e-9; I, Tt, W = [], [], []
    order = np.flatnonzero(ok); cs = np.cumsum(cnt[order]); splits = np.searchsorted(cs, np.arange(4e6, cs[-1], 4e6))
    for g in np.split(order, splits):
        if not len(g): continue
        t = np.repeat(g, cnt[g]); k = np.arange(len(t)) - np.repeat(np.cumsum(cnt[g]) - cnt[g], cnt[g])
        X = lo[t, 0] + k % w[t, 0]; Y = lo[t, 1] + k // w[t, 0]
        p0, p1, p2 = px[t, 0], px[t, 1], px[t, 2]; x, y = X + .5, Y + .5
        w0 = ((p1[:, 1] - p2[:, 1]) * (x - p2[:, 0]) + (p2[:, 0] - p1[:, 0]) * (y - p2[:, 1])) / d[t]
        w1 = ((p2[:, 1] - p0[:, 1]) * (x - p2[:, 0]) + (p0[:, 0] - p2[:, 0]) * (y - p2[:, 1])) / d[t]
        w2 = 1 - w0 - w1; m = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
        I.append((Y * N + X)[m]); Tt.append(t[m]); W.append(np.stack([w0, w1, w2], 1)[m].astype(np.float32))
    I, Tt, W = np.concatenate(I), np.concatenate(Tt), np.concatenate(W)
    I, f = np.unique(I, return_index=True)
    return I, Tt[f], W[f]


def strands(N, I, D, length_px, seeds):
    """Line-integral convolution: noise smeared along the unit direction field D (at texels I), giving hair-fine strands.
    seeds: list of (blur in texels, weight, strand length factor). Returns values at I, zero mean and unit spread."""
    rng = np.random.default_rng(3); slot = np.full(N * N, -1, np.int32); slot[I] = np.arange(len(I), dtype=np.int32)
    y0, x0 = np.divmod(I, N); out = np.zeros(len(I), np.float32)
    for blur, wt, lf in seeds:
        nz = rng.standard_normal((N, N)).astype(np.float32)
        if blur: nz = gaussian_filter(nz, blur, mode="wrap")
        nz = ((nz - nz.mean()) / nz.std()).ravel()[I]; acc = nz.copy(); steps = int(length_px * lf / 2)
        for sg in (1.0, -1.0):
            x, y = x0 + .5, y0 + .5; x, y = x.astype(np.float32), y.astype(np.float32); cur = np.arange(len(I), dtype=np.int32)
            for _ in range(steps):
                x += sg * D[cur, 0]; y += sg * D[cur, 1]
                j = slot[np.clip(y.astype(np.int32), 0, N - 1) * N + np.clip(x.astype(np.int32), 0, N - 1)]
                cur = np.where(j >= 0, j, cur); acc += nz[cur]
        out += wt * (acc - acc.mean()) / acc.std()
    return (out - out.mean()) / out.std()


def fill(img, mask, pad=14):
    dist, (iy, ix) = distance_transform_edt(~mask, return_indices=True)
    out = img.copy(); f = ~mask & (dist <= pad * 40); out[f] = img[iy[f], ix[f]]
    return out


# ---------------------------------------------------------------------------
# Fur-card atlas: 8 coat colours across, 2 clump shapes down. Hair grows from the bottom of a tile to its top.
# ---------------------------------------------------------------------------
TILES = [("white", WHITE * .96, WHITE * 1.02), ("cream", CREAM * .96, mix(CREAM[None], WHITE[None], np.array([.55]))[0]), ("tan", TAN * .45 + CREAM * .50, TAN * .35 + CREAM * .65),
         ("chest_dark", CH_DARK * .8, CH_DARK * 1.5), ("chest_mid", CH_DARK, CH_MID * 1.15), ("chest_tip", CH_MID * .8, CH_TIP * 1.12),
         ("black", BLACK * .8, BLACK * 1.3), ("grey", BLACK * 1.5, BRIDGE * 1.05)]
COLS, ROWS = len(TILES), 2


def card_atlas(N=2048):
    rng = np.random.default_rng(11); tw, th = N // COLS, N // ROWS
    img = np.zeros((N, N, 3), np.float32); al = np.zeros((N, N), np.float32); hgt = np.zeros((N, N), np.float32)
    for r in range(ROWS):
        shape = []                                       # the same strands in every colour of a row
        for k in range(270 if r == 0 else 180):
            lock = rng.integers(5); cx = (lock + .5) / 5
            x0 = np.clip(rng.normal(.5, .25), .07, .93); tipx = np.clip(.72 * x0 + .28 * cx + rng.normal(0, .06), .05, .95)
            shape.append((x0, tipx, rng.normal(0, .05), rng.uniform(.58, .985) if r == 0 else rng.uniform(.45, .99), rng.uniform(.9, 1.7), rng.uniform(.93, 1.05), rng.random()))
        shape.sort(key=lambda s: s[5])
        yy = np.arange(th) / th; xs = np.arange(tw) + .5
        for c, (_, root, tip) in enumerate(TILES):
            T = np.zeros((th, tw, 3), np.float32); A = np.zeros((th, tw), np.float32); H = np.zeros((th, tw), np.float32)
            T[:] = (root + tip) / 2
            for x0, x1, bend, ln, wd, br, h in shape:
                t = yy / ln; on = t < 1
                cx = (x0 + (x1 - x0) * t ** 1.5 + bend * np.sin(np.pi * np.clip(t, 0, 1))) * tw
                half = wd * np.clip(1 - t, 0, 1) ** .45 * .5 + .15
                a = np.clip(half[:, None] + .5 - np.abs(xs[None] - cx[:, None]), 0, 1) * on[:, None]
                col = (root[None] * (1 - t[:, None]) + tip[None] * t[:, None]) * br
                T = T * (1 - a[..., None]) + col[:, None] * a[..., None]; A = np.maximum(A, a); H = np.where(a > .4, h, H)
            A *= np.clip(yy / .10, 0, 1)[:, None]
            y0 = r * th; img[y0:y0 + th, c * tw:(c + 1) * tw] = T; al[y0:y0 + th, c * tw:(c + 1) * tw] = A; hgt[y0:y0 + th, c * tw:(c + 1) * tw] = H
    # carry hair colour under the transparent texels so mip-maps don't darken the edges
    m = al > .35
    for c in range(COLS):
        for r in range(ROWS):
            sl = (slice(r * th, (r + 1) * th), slice(c * tw, (c + 1) * tw)); img[sl] = fill(img[sl], m[sl], 999)
    return np.dstack([np.clip(img, 0, 1), al])[::-1], hgt[::-1]                                  # top row first


def eye_texture(N=1024):
    """Iris seen square on: UV distance from the centre is the angle from the eye's axis (edge of the disc = 180 degrees)."""
    rng = np.random.default_rng(5); v, u = np.mgrid[0:N, 0:N] / N; x, y = (u - .5) * 2, (.5 - v) * 2
    ang = np.hypot(x, y) * 180; th = np.arctan2(y, x)
    f = np.zeros((N, N))
    for k in range(5, 120): f += np.cos(k * th + rng.uniform(0, 6.28) + rng.normal(0, 1.0) * ang / 40) * rng.normal(0, 1) / k ** .45
    f /= f.std()
    iris = 50.0; pup = 12.5; r = np.clip((ang - pup) / (iris - pup), 0, 1)[..., None]
    c = np.where(r < .30, rgb(214, 170, 62) * (1 - r / .30) + rgb(238, 158, 34) * (r / .30), rgb(238, 158, 34) * (1 - (r - .30) / .70) + rgb(226, 172, 66) * ((r - .30) / .70))   # gold round the pupil, deep amber, paler edge
    c = c * (1 + .040 * f[..., None] * np.clip(r * 1.6, 0, 1)) ; c = c * (1 - .20 * np.exp(-((r - .03) / .06) ** 2))
    c = c * (1 - .62 * sst(.80, 1.0, r))
    p = sst(pup + 1.6, pup - 1.2, ang)[..., None]; c = c * (1 - p) + rgb(6, 5, 6) * p
    halo = (np.exp(-((ang - pup - 1.6) / 1.7) ** 2) * .35)[..., None]; c = c * (1 - halo) + rgb(120, 74, 28) * halo
    sc = sst(iris - 1, iris + 3, ang)[..., None]; c = c * (1 - sc) + rgb(46, 34, 28) * sc
    # corner swatches for the mouth parts: tongue (bottom left), teeth (bottom right)
    s = N // 10; c[-s:, :s] = rgb(168, 92, 94); c[-s:, -s:] = rgb(224, 214, 190)
    return np.clip(c, 0, 1)
