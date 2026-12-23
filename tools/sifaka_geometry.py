"""Coquerel's sifaka: proportions, skeleton, body shape, fur direction and markings.

Pure NumPy. Units are centimetres, Z is up, the animal faces -Y and its left is +X. Proportions were measured from a
reference photo (eye spacing 4.5 cm, head 10.5 cm wide with fur, muzzle 3.3 cm wide) and from the species' limb lengths.
The bind pose is a half-crouched stand with the limbs apart, midway between clinging and leaping, so joints deform
evenly both ways. The body is a signed distance field (the skin surface; fur cards stand proud of it by `fur_length`).
"""
import numpy as np
from kai_geometry import (sd_ellipsoid, sd_round_cone, sd_capsule, sd_sphere, smin, smax, sd_chain, nrm, rot_axes, bn, SIDES)

A = np.array


def sst(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)


# ---------------------------------------------------------------------------
# Skeleton points (left side; the right is the mirror image)
# ---------------------------------------------------------------------------
SPINE = [A([0, 3.4, 30.0]), A([0, 4.4, 34.0]), A([0, 4.7, 38.2]), A([0, 4.1, 42.5]), A([0, 2.9, 46.7]), A([0, 1.5, 50.6])]
NECK1, NECK2, HEAD, CROWN = A([0, 0.3, 53.4]), A([0, -0.5, 55.6]), A([0, -1.1, 57.7]), A([0, -1.7, 66.5])
EYE_Z = 61.0
EYE_C, EYE_R = A([2.23, -4.75, EYE_Z]), 0.98
EYE_AX = nrm([0.27, -1.0, 0.03])
JAW, CHIN = A([0, -2.6, 59.4]), A([0, -7.9, 57.6])
NOSE = A([0, -9.0, 58.75])
EAR_BASE, EAR_TIP = A([4.3, -0.8, 63.1]), A([5.85, -1.15, 64.15])

CLAV = A([1.2, -0.7, 50.8])
SHOULDER = A([4.7, 0.6, 50.2])
ELBOW = SHOULDER + 10.5 * nrm([0.60, 0.02, -0.80])
WRIST = ELBOW + 12.2 * nrm([0.46, -0.52, -0.72])
HAND_D = nrm([0.40, -0.52, -0.75])
PALM_N = nrm(A([-0.80, 0.25, -0.50]) - HAND_D * (A([-0.80, 0.25, -0.50]) @ HAND_D))     # the palm faces this way
THUMB_D = np.cross(PALM_N, HAND_D)                                                       # across the hand, to the thumb
if THUMB_D[1] > 0: THUMB_D = -THUMB_D

HIP = A([3.9, 3.0, 29.0])
KNEE = HIP + 16.0 * nrm([0.27, -0.62, -0.72])
ANKLE = KNEE + 15.0 * nrm([0.05, 0.42, -0.905])
ANKLE[2] = 3.1
FOOT_D = nrm([0.22, -1.0, 0.0])
FOOT_X = nrm([1.0, 0.22, 0.0])              # across the foot, outward
HEEL = ANKLE - FOOT_D * 1.7 + A([0, 0, -1.9])
BALL = ANKLE + FOOT_D * 5.6 + A([0, 0, -2.2])

TAIL = [A([0, 6.4, 29.0]), A([0, 10.0, 26.2]), A([0, 14.0, 23.1]), A([0, 18.4, 20.2]), A([0, 23.1, 17.9]), A([0, 28.2, 16.4]),
        A([0, 33.4, 15.7]), A([0, 38.5, 16.7]), A([0, 43.3, 18.7]), A([0, 47.8, 21.4]), A([0, 51.8, 24.8])]
TAIL_R = [2.35, 1.85, 1.62, 1.55, 1.5, 1.45, 1.4, 1.36, 1.3, 1.2, 0.85]


def digit(base, d, curl_n, lens, curl):
    """Joint positions of a digit starting at base along d, each joint bending `curl` degrees toward curl_n."""
    P = [A(base)]; d = nrm(d); n = nrm(curl_n - d * (curl_n @ d)); a = 0.0
    for L, c in zip(lens, curl):
        a += np.radians(c); P.append(P[-1] + L * (np.cos(a) * d + np.sin(a) * n))
    return P


def _hand():
    H = {}
    k = WRIST + HAND_D * 3.9
    for name, off, fwd, splay, lens in (("index", 1.15, -0.25, 13, (1.55, 1.15, 1.0)), ("middle", 0.4, 0.05, 4, (1.95, 1.4, 1.1)),
                                        ("ring", -0.4, 0.1, -5, (2.1, 1.6, 1.15)), ("pinky", -1.1, -0.35, -15, (1.6, 1.2, 1.0))):
        d = np.cos(np.radians(splay)) * HAND_D + np.sin(np.radians(splay)) * THUMB_D
        H[name] = digit(k + THUMB_D * off + HAND_D * fwd, d, PALM_N, lens, (8, 12, 12))
    H["thumb"] = digit(WRIST + HAND_D * 1.1 + THUMB_D * 0.95 + PALM_N * 0.15, 0.62 * HAND_D + 0.72 * THUMB_D + 0.30 * PALM_N, PALM_N,
                       (1.6, 1.25, 1.0), (0, 8, 10))
    return H


def _foot():
    F = {}
    up = A([0, 0, 1.0])
    for name, off, fwd, splay, lens in (("toe2", -0.75, -0.2, -5, (1.5, 1.1, 0.9)), ("toe3", 0.05, 0.1, 1, (1.75, 1.25, 0.95)),
                                        ("toe4", 0.85, 0.1, 7, (1.85, 1.35, 1.0)), ("toe5", 1.6, -0.45, 14, (1.6, 1.15, 0.9))):
        d = np.cos(np.radians(splay)) * FOOT_D + np.sin(np.radians(splay)) * FOOT_X
        b = BALL + FOOT_X * off + FOOT_D * fwd; b[2] = 0.75
        F[name] = digit(b, d, -up, lens, (0, 4, 4))
        for p in F[name][1:]: p[2] = max(p[2], 0.42)
    b = ANKLE + FOOT_D * 1.6 - FOOT_X * 0.9; b[2] = 1.0
    F["hallux"] = digit(b, 0.74 * FOOT_D - 0.68 * FOOT_X, -up, (2.0, 1.7, 1.35), (0, 3, 2))
    for p in F["hallux"][1:]: p[2] = max(p[2], 0.62)
    return F


HAND, FOOT = _hand(), _foot()
FING_R = dict(index=(.42, .36, .33, .33), middle=(.44, .38, .35, .34), ring=(.45, .39, .36, .35), pinky=(.40, .34, .31, .30), thumb=(.52, .42, .38, .38))
TOE_R = dict(toe2=(.46, .42, .39, .37), toe3=(.50, .45, .41, .39), toe4=(.50, .45, .41, .39), toe5=(.46, .41, .37, .35), hallux=(.78, .68, .62, .60))


def skeleton():
    """[(name, head, tail, local z, parent, deforms)], Unreal Mannequin names where the anatomy matches."""
    B = []
    up, back, left = A([0, 0, 1.0]), A([0, 1.0, 0]), A([1.0, 0, 0])

    def add(n, h, t, z, p, d=True): B.append((n, A(h, float), A(t, float), A(z, float), p, d))
    add("root", (0, 0, 0), (0, -10, 0), up, None, False)
    add("pelvis", SPINE[0], SPINE[1], back, "root")
    for i in range(1, 5): add(f"spine_0{i}", SPINE[i], SPINE[i + 1], back, "pelvis" if i == 1 else f"spine_0{i - 1}")
    add("spine_05", SPINE[5], NECK1, back, "spine_04")
    add("neck_01", NECK1, NECK2, back, "spine_05"); add("neck_02", NECK2, HEAD, back, "neck_01"); add("head", HEAD, CROWN, back, "neck_02")
    add("jaw", JAW, CHIN, up, "head")
    add("nose", NOSE + A([0, 1.6, 0.3]), NOSE, up, "head")
    for i in range(len(TAIL) - 1): add(f"tail_{i + 1:02d}", TAIL[i], TAIL[i + 1], up, "pelvis" if i == 0 else f"tail_{i:02d}")
    for side, s in SIDES:
        m = A([s, 1, 1.0]); b = lambda n: bn(n, side)
        add(b("eye"), EYE_C * m, (EYE_C + EYE_AX * 2) * m, up, "head")
        for n, dz in (("eyelid_upper", .25), ("eyelid_lower", -.25)):
            add(b(n), EYE_C * m, (EYE_C + nrm(EYE_AX + A([0, 0, dz])) * 1.6) * m, up, "head")
        add(b("ear"), EAR_BASE * m, EAR_TIP * m, back, "head")
        add(b("clavicle"), CLAV * m, SHOULDER * m, back, "spine_05")
        add(b("upperarm"), SHOULDER * m, ELBOW * m, back, b("clavicle"))
        add(b("lowerarm"), ELBOW * m, WRIST * m, back, b("upperarm"))
        add(b("lowerarm_twist_01"), (ELBOW + (WRIST - ELBOW) * .5) * m, WRIST * m, back, b("lowerarm"))
        add(b("hand"), WRIST * m, (WRIST + HAND_D * 3.6) * m, -PALM_N * m, b("lowerarm"))
        for f, J in HAND.items():
            for j in range(3): add(b(f"{f}_0{j + 1}"), J[j] * m, J[j + 1] * m, -PALM_N * m, b("hand") if j == 0 else b(f"{f}_0{j}"))
        add(b("thigh"), HIP * m, KNEE * m, back, "pelvis")
        add(b("calf"), KNEE * m, ANKLE * m, back, b("thigh"))
        add(b("foot"), ANKLE * m, BALL * m, up, b("calf"))
        add(b("ball"), BALL * m, (BALL + FOOT_D * 1.5) * m, up, b("foot"))
        for f, J in FOOT.items():
            for j in range(3): add(b(f"{f}_0{j + 1}"), J[j] * m, J[j + 1] * m, up, b("foot" if f == "hallux" else "ball") if j == 0 else b(f"{f}_0{j}"))
    add("ik_foot_root", (0, 0, 0), (0, -5, 0), up, "root", False); add("ik_hand_root", (0, 0, 0), (0, -5, 0), up, "root", False)
    add("ik_hand_gun", WRIST * A([-1, 1, 1]), (WRIST + HAND_D * 3) * A([-1, 1, 1]), up, "ik_hand_root", False)
    for side, s in SIDES:
        m = A([s, 1, 1.0])
        add(bn("ik_foot", side), ANKLE * m, BALL * m, up, "ik_foot_root", False)
        add(bn("ik_hand", side), WRIST * m, (WRIST + HAND_D * 3) * m, up, "ik_hand_gun", False)
    return B


# ---------------------------------------------------------------------------
# Body surface
# ---------------------------------------------------------------------------
def torso_sdf(P):
    e = lambda c, r, tilt=0.0: sd_ellipsoid(P, A(c, float), A(r, float), _rx(tilt))
    d = e((0, 3.5, 31.0), (7.2, 6.9, 6.6))                                   # hips
    d = smin(d, e((0, 2.7, 37.0), (6.9, 7.1, 8.0), -4), 5.0)                 # belly
    d = smin(d, e((0, 2.0, 45.3), (5.8, 5.7, 7.3), 12), 5.0)                 # ribcage
    d = smin(d, sd_round_cone(P, A([0, 1.3, 49.5]), A([0, -0.4, 57.0]), 5.0, 4.1), 4.5)      # thick, short neck
    d = smin(d, sd_ellipsoid(P, SHOULDER + A([-0.9, 0.2, -0.7]), A([3.1, 3.1, 3.7])), 3.0)    # shoulder mass
    return d


def _rx(deg):
    a = np.radians(deg); c, s = np.cos(a), np.sin(a)
    return A([[1, 0, 0], [0, c, -s], [0, s, c]])


def sd_tube(P, pts, radii, sub=4):
    """A smooth tube through pts: a Catmull-Rom centre line with smoothly varying radius (no bulges at the joints)."""
    K = np.column_stack([np.array(pts, float), radii]); K = np.vstack([2 * K[0] - K[1], K, 2 * K[-1] - K[-2]])
    C = []
    for i in range(1, len(K) - 2):
        for t in np.linspace(0, 1, sub, endpoint=False):
            a, b, c, d = K[i - 1:i + 3]
            C.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    C = np.array(C + [K[-2]]); best = np.full(len(P), 1e9)
    for a, b in zip(C[:-1], C[1:]):
        ab = b[:3] - a[:3]; t = np.clip((P - a[:3]) @ ab / (ab @ ab), 0, 1); q = P - a[:3] - t[:, None] * ab
        best = np.minimum(best, np.sqrt(np.einsum("ij,ij->i", q, q)) - (a[3] + (b[3] - a[3]) * t))
    return best


def _along(a, b, t):
    return a + (b - a) * t


def arm_sdf(P):
    pts = [SHOULDER, _along(SHOULDER, ELBOW, .55), _along(SHOULDER, ELBOW, .96), _along(ELBOW, WRIST, .28), _along(ELBOW, WRIST, .68), WRIST]
    return sd_tube(P, pts, [3.0, 2.85, 2.6, 2.35, 1.65, 1.0])


def hand_sdf(P):
    F = rot_axes(THUMB_D, HAND_D)
    palm = sd_ellipsoid(P, WRIST + HAND_D * 2.25, A([1.45, 2.5, 0.72]), F)
    d = smin(palm, sd_round_cone(P, WRIST - HAND_D * .6, WRIST + HAND_D * 1.2, 0.95, 0.85), 0.9)
    fs = None
    for f, J in HAND.items():
        R = FING_R[f]
        e = sd_chain(P, J, R, 0.10)
        e = smin(e, sd_sphere(P, J[3] - nrm(J[3] - J[2]) * .22 + PALM_N * .09, R[3] * 1.02), .12)          # finger pad
        if f != "thumb":
            meta = sd_round_cone(P, WRIST + HAND_D * .9 + (J[0] - WRIST - HAND_D * 3.9) * .6, J[0], .5, .5)
            d = smin(d, meta, .55)
        fs = e if fs is None else np.minimum(fs, e)
    d = smin(d, fs, .55)
    d = smin(d, sd_ellipsoid(P, WRIST + HAND_D * 1.5 + THUMB_D * .75 + PALM_N * .45, A([.75, 1.25, .5]), F), .5)   # thenar pad
    d = smin(d, sd_ellipsoid(P, WRIST + HAND_D * 3.55 + PALM_N * .42, A([1.35, .5, .36]), F), .4)                 # finger-base pads
    return smin(d, nails(P, HAND, PALM_N, FING_R, .36), .04)


def nails(P, D, palm, R, w):
    d = None
    for f, J in D.items():
        x = nrm(J[3] - J[2]); r = R[f][3]
        nl = nrm(-palm + x * (palm @ x))
        F = rot_axes(np.cross(x, nl), x)
        long = 1.25 if f == "toe2" else 1.0                                                                       # grooming claw
        e = sd_ellipsoid(P, J[3] + nl * r * .72 + x * r * .45, A([r * .72, r * .95 * long, r * .38]), F)
        d = e if d is None else np.minimum(d, e)
    return d


def leg_sdf(P):
    pts = [_along(HIP, KNEE, .04), _along(HIP, KNEE, .45), _along(HIP, KNEE, .95), _along(KNEE, ANKLE, .25), _along(KNEE, ANKLE, .65), ANKLE]
    return sd_tube(P, pts, [4.9, 4.15, 2.65, 2.35, 1.65, 1.15])


def foot_sdf(P):
    up = A([0, 0, 1.0])
    d = sd_chain(P, [ANKLE, ANKLE + FOOT_D * 1.6 + A([0, 0, -.8]), BALL + A([0, 0, .15])], [1.15, 1.2, 0.85], .7)
    d = smin(d, sd_ellipsoid(P, HEEL + A([0, 0, .02]), A([.98, 1.3, 1.05]), rot_axes(FOOT_X, FOOT_D)), 1.6)
    d = smin(d, sd_ellipsoid(P, (HEEL + BALL) / 2 + FOOT_D * 1.6 + FOOT_X * .35 + A([0, 0, .25]), A([1.55, 3.9, .8]), rot_axes(FOOT_X, FOOT_D)), .9)
    fs = None
    for f, J in FOOT.items():
        R = TOE_R[f]
        e = sd_chain(P, J, R, .12)
        e = smin(e, sd_sphere(P, J[3] - nrm(J[3] - J[2]) * .25, R[3] * 1.05), .12)
        if f == "hallux":
            d = smin(d, sd_round_cone(P, ANKLE + FOOT_D * .6 + A([0, 0, -1.6]), J[0], .95, .8), .8)
        fs = e if fs is None else np.minimum(fs, e)
    d = smin(d, fs, .6)
    d = smin(d, nails(P, FOOT, -up, TOE_R, .4), .04)
    return smax(d, -(P[:, 2] - 0.0), .25)                                                                          # flat sole


def tail_sdf(P):
    return sd_tube(P, [A([0, 4.4, 30.4])] + TAIL, [2.9] + TAIL_R, 3)


def _mouth_mid(P):
    """Signed height above the mouth surface: the lip line sits under the nose, dips a little at the front and runs back."""
    x, y = P[:, 0], P[:, 1]
    back = np.clip((y + 9.0) / 4.5, 0, 1.5)
    return P[:, 2] - (57.72 + 0.10 * np.exp(-(x / .55) ** 2) + 0.22 * back ** 1.6 - 0.12 * np.abs(x))


MOUTH_BACK = -5.7


def mouth_slot(P):
    """The gap between the lips, and a small cavity behind it so the jaw can open."""
    h = _mouth_mid(P)
    inner = sd_ellipsoid(P, A([0, -6.75, 57.78]), A([1.0, 1.25, .34]))
    slit = np.maximum(np.maximum(np.abs(h) - 0.05, P[:, 1] - MOUTH_BACK), np.abs(P[:, 0]) - 2.0)
    return smin(slit, inner, .1)


def nostril(P):
    """A comma: round at the front, its tail sweeping out and back round the side of the nose."""
    return sd_chain(P, [A([.40, -9.00, 58.98]), A([.60, -8.90, 58.90]), A([.86, -8.55, 58.98]), A([.98, -8.22, 59.16])], [.17, .20, .10, .05], .05)


def head_sdf(P, mouth=True, detail=True):
    e = lambda c, r, k=None: sd_ellipsoid(P, A(c, float), A(r, float))
    d = e((0, -1.5, 62.3), (4.45, 4.75, 4.15))                                # skull with its short dense fur
    d = smin(d, e((2.6, -2.2, 60.2), (2.35, 2.9, 2.9)), 1.6)                  # cheeks
    d = smin(d, e((0, -3.8, 63.1), (2.7, 2.1, 2.0)), 1.6)                     # forehead
    d = smin(d, sd_round_cone(P, A([0, -3.6, 60.1]), A([0, -7.0, 59.1]), 2.05, 1.38), 1.1)     # muzzle
    d = smin(d, e((0, -7.55, 58.75), (1.60, 1.28, 1.16)), .7)                 # broad rounded muzzle end
    d = smin(d, e((0, -6.5, 57.55), (1.28, 1.7, .78)), .6)                    # chin
    d = smin(d, sd_round_cone(P, A([0, -4.3, 61.3]), A([0, -7.6, 59.55]), .62, .55), .9)       # nose bridge
    if not detail: return d
    # nose leather: a rounded pad with comma nostrils and a groove down to the lip
    pad = e((0, -8.38, 59.12), (.86, .62, .60)); pad = smin(pad, e((.52, -8.32, 58.93), (.46, .5, .42)), .3)
    d = smin(d, pad, .22)
    # eyelids: a ball round the eye, with a brow above and soft bag below
    lid = sd_sphere(P, EYE_C, EYE_R + .17)
    d = smin(d, lid, .75)
    d = smin(d, sd_ellipsoid(P, EYE_C + A([.05, .1, 1.05]), A([1.05, .85, .42])), .6)
    d = smax(d, -nostril(P), .07)
    d = smax(d, -sd_capsule(P, A([0, -9.03, 58.95]), A([0, -8.86, 58.0]), .035), .10)
    # the eye opening: a rounded slot along the eye's axis, floored behind the lid rim
    q = P - EYE_C; z = q @ EYE_AX
    r = nrm(np.cross(A([0, 0, 1.0]), EYE_AX)); u = np.cross(EYE_AX, r)
    X, Y = q @ r, q @ u
    rad = np.sqrt((X / 1.05) ** 2 + (Y / np.where(Y > 0, .97, .93)) ** 2) - .74
    d = smax(d, -np.maximum(rad, .22 - z), .09)
    if mouth: d = np.maximum(d, -mouth_slot(P))
    return d


EAR_F = None


def ear_frame():
    y = nrm(EAR_TIP - EAR_BASE); n = nrm(A([.45, -1.0, .10])); x = np.cross(y, n); return rot_axes(x, y)


def ear_sdf(P):
    F = ear_frame(); c = EAR_BASE + (EAR_TIP - EAR_BASE) * .52
    shell = sd_ellipsoid(P, c, A([.90, 1.18, .44]), F)
    bowl = sd_ellipsoid(P, c + F[:, 2] * .42 + F[:, 1] * .10, A([.68, .92, .36]), F)
    return smax(shell, -bowl, .14)


def body_sdf(P, mouth=True):
    P = np.array(P, float); P[:, 0] = np.abs(P[:, 0])
    d = torso_sdf(P)
    d = smin(d, arm_sdf(P), 1.8)
    d = smin(d, leg_sdf(P), 1.9)
    d = smin(d, tail_sdf(P), 1.6)
    d = smin(d, hand_sdf(P), .5); d = smin(d, foot_sdf(P), .6)
    h = smin(d, head_sdf(P, False), 1.9)
    h = smin(h, ear_sdf(P), .45)
    if mouth: h = np.maximum(h, -mouth_slot(P))
    return h


def grad(f, P, e=.02):
    g = np.stack([f(P + d) - f(P - d) for d in np.eye(3) * e], 1)
    return g / np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)


# ---------------------------------------------------------------------------
# Fields painted and groomed over the skin. Every function takes positions in the bind pose.
# ---------------------------------------------------------------------------
def seg(P, a, b):
    ab = b - a; t = np.clip((P - a) @ ab / (ab @ ab), -.3, 1.3); return t, np.linalg.norm(P - a - np.clip(t, 0, 1)[:, None] * ab, axis=1)


def limb_dist(P):
    """Distances from |x|-mirrored points to the limb and trunk axes (used to tell parts apart)."""
    Q = np.array(P, float); Q[:, 0] = np.abs(Q[:, 0])
    pts = dict(uarm=(SHOULDER, ELBOW, 2.8), farm=(ELBOW, WRIST, 1.95), hand=(WRIST, WRIST + HAND_D * 8.5, 1.2),
               thigh=(HIP, KNEE, 3.7), calf=(KNEE, ANKLE, 1.9), foot=(HEEL + A([0, 0, 1.0]), BALL + FOOT_D * 4 + A([0, 0, .6]), 1.6))
    out = {}
    for k, (a, b, r) in pts.items(): t, d = seg(Q, a, b); out[k] = (t, d - r)
    d = np.full(len(Q), 1e9)
    for a, b in zip(TAIL[:-1], TAIL[1:]): d = np.minimum(d, seg(Q, a, b)[1])
    out["tail"] = (np.clip((Q[:, 1] - 6.4) / 46, 0, 1), d - 1.7)
    d = np.full(len(Q), 1e9)
    for a, b, r in ((SPINE[0], SPINE[3], 6.6), (SPINE[3], SPINE[5], 5.4), (SPINE[5], NECK2, 4.1)): d = np.minimum(d, seg(Q, a, b)[1] - r)
    out["trunk"] = (np.zeros(len(Q)), d)
    out["head"] = (np.zeros(len(Q)), np.linalg.norm((Q - A([0, -2.4, 61.4])) / A([4.6, 5.2, 4.6]), axis=1) * 4.7 - 4.7)
    F = ear_frame(); q = (Q - (EAR_BASE + (EAR_TIP - EAR_BASE) * .55)) @ F
    out["ear"] = (np.clip(((Q - EAR_BASE) @ nrm(EAR_TIP - EAR_BASE)) / 2.2, -1, 1.6), np.linalg.norm(q / A([1.05, 1.25, .55]), axis=1) - 1)
    return out


def flow(P, N):
    """Unit fur direction on the surface: away from the nose over the head, down the trunk, out along the limbs and tail."""
    Q = np.array(P, float); s = np.sign(Q[:, 0]); s[s == 0] = 1; Q[:, 0] = np.abs(Q[:, 0])
    n = np.array(N, float); n[:, 0] *= s
    L = limb_dist(P); tau = .9
    parts = {}
    parts["uarm"] = np.tile(nrm(ELBOW - SHOULDER), (len(Q), 1)); parts["farm"] = np.tile(nrm(WRIST - ELBOW), (len(Q), 1))
    parts["hand"] = np.tile(HAND_D, (len(Q), 1)); parts["thigh"] = np.tile(nrm(KNEE - HIP) + A([0, 0, -.5]), (len(Q), 1))
    parts["calf"] = np.tile(nrm(ANKLE - KNEE), (len(Q), 1)); parts["foot"] = np.tile(FOOT_D + A([0, 0, -.3]), (len(Q), 1))
    T = np.gradient(np.array(TAIL), axis=0); ti = np.argmin(np.linalg.norm(Q[:, None] - np.array(TAIL)[None], axis=2), axis=1)
    parts["tail"] = T[ti] / np.linalg.norm(T[ti], axis=1, keepdims=True)
    down = np.tile(A([.05, .12, -1.0]), (len(Q), 1)); parts["trunk"] = down
    v = Q - A([0, -9.6, 59.6]); v /= np.linalg.norm(v, axis=1, keepdims=True); parts["head"] = v
    parts["ear"] = np.tile(nrm(EAR_TIP - EAR_BASE), (len(Q), 1))
    W = {k: np.exp(-np.clip(L[k][1], -1, 30) / tau) for k in parts}
    W["ear"] = W["ear"] * (L["ear"][1] < 1.2) * 2
    F = sum(W[k][:, None] * parts[k] for k in parts)
    F -= n * np.einsum("ij,ij->i", F, n)[:, None]
    F /= np.maximum(np.linalg.norm(F, axis=1, keepdims=True), 1e-6)
    F[:, 0] *= s
    return F


def palm_mask(P, N):
    """1 on bare skin: palms, soles and the pads of the digits."""
    Q = np.array(P, float); s = np.sign(Q[:, 0]); Q[:, 0] = np.abs(Q[:, 0]); n = np.array(N, float); n[:, 0] *= np.where(s == 0, 1, s)
    L = limb_dist(P)
    th = (Q - WRIST) @ HAND_D
    hand = sst(.1, .45, n @ PALM_N) * sst(.4, 1.0, th) * (L["hand"][1] < 2.6)
    foot = sst(-.25, -.6, n[:, 2]) * sst(1.9, 1.1, Q[:, 2])
    return np.clip(np.maximum(hand, foot), 0, 1)


def tip_mask(P):
    """1 on the dark ends of the fingers and toes."""
    Q = np.array(P, float); Q[:, 0] = np.abs(Q[:, 0]); m = np.zeros(len(Q))
    for D, R in ((HAND, FING_R), (FOOT, TOE_R)):
        for f, J in D.items():
            t, d = seg(Q, J[1], J[3]); m = np.maximum(m, sst(.50, .82, t) * (d < R[f][3] * 2.2))
    return m


def nail_mask(P):
    Q = np.array(P, float); Q[:, 0] = np.abs(Q[:, 0])
    return np.maximum(nails(Q, HAND, PALM_N, FING_R, .3) < .035, nails(Q, FOOT, A([0, 0, -1.0]), TOE_R, .3) < .035).astype(float)


def face_masks(P):
    """dark: the black mask round the eyes and muzzle; bridge: the pale grey blaze on the nose; leather: bare nose and lips;
    rim: the wet black eyelid edge."""
    Q = np.array(P, float); Q[:, 0] = np.abs(Q[:, 0]); x, y, z = Q.T
    front = sst(-1.2, -3.0, y) * (z > 54) * (z < 67)
    er = np.sqrt(((x - 2.25) / .92) ** 2 + ((z - 60.95) / 1.05) ** 2)
    eye = sst(1.62, .98, er)
    cheek = sst(1.62, .8, np.sqrt(((x - 1.95) / .82) ** 2 + ((z - 59.35) / 1.3) ** 2))
    muz = sst(2.25, 1.75, np.sqrt((x / 1.0) ** 2 + ((z - 58.75) / 1.02) ** 2)) * sst(-4.6, -6.0, y)
    brow = sst(1.25, .5, np.sqrt((x / 1.9) ** 2 + ((z - 62.3) / .95) ** 2)) * .62
    inner = sst(1.75, 1.45, x) * sst(59.2, 59.7, z) * sst(62.3, 61.5, z)                       # black runs in to the pale blaze
    dark = np.maximum.reduce([eye, cheek, muz, brow, inner]) * front
    half = np.interp(z, [58.9, 59.6, 60.6, 61.6, 62.6], [1.0, 1.10, .74, .66, .55])
    bridge = sst(half + .22, half - .22, x) * sst(59.25, 59.75, z) * sst(63.2, 61.9, z) * front * sst(-3.0, -4.0, y)
    leather = np.maximum(sst(-8.05, -8.35, y) * sst(59.85, 59.6, z), (np.abs(_mouth_mid(Q)) < .20) * sst(-5.2, -6.0, y)) * front
    q = Q - EYE_C; zz = q @ EYE_AX; rr = np.linalg.norm(q - zz[:, None] * EYE_AX, axis=1)
    rim = sst(1.12, .92, rr) * (zz > 0)
    return dark, bridge, leather, rim


def ear_mask(P):
    L = limb_dist(P); return sst(.55, .15, L["ear"][1]) * sst(.02, .30, L["ear"][0])


def chestnut(P, N, noise=0.0):
    """Signed distance-like field of the chestnut patches in cm (positive inside): chest and throat, shoulder, upper arm and
    outer forearm, and the strip down the front of each thigh. noise (cm) roughens the edge into fur tips."""
    Q = np.array(P, float); s = np.sign(Q[:, 0]); Q[:, 0] = np.abs(Q[:, 0]); n = np.array(N, float); n[:, 0] *= np.where(s == 0, 1, s)
    L = limb_dist(P)
    tu, du = L["uarm"]; tf, df = L["farm"]; tt, dt = L["thigh"]
    x, y, z = Q.T
    # upper arm and shoulder: all round except a pale strip on the inside of the elbow; stops short of the back
    arm = np.minimum(2.4 - du * 1.3, (tu + .28) * 10.5) + np.where(tu > 1, (1.0 - tu) * 4, 0)
    arm = np.minimum(arm, 3.7 - y + .32 * (x - 3.0))
    # forearm: the outer and upper faces, ending just before the wrist; the underside stays white
    axis = nrm(WRIST - ELBOW); outer = nrm(A([.8, -.35, .55]) - axis * (A([.8, -.35, .55]) @ axis))
    fa = np.minimum(np.minimum(2.0 - df * 1.6, (.93 - tf) * 12.2), 2.2 * (n @ outer) + 1.15)
    # chest and throat: a bib from under the chin to mid chest, joined to the arms
    w = np.interp(z, [42.0, 44.0, 47.0, 51.0, 54.5, 57.0], [0.0, 3.6, 6.0, 5.6, 4.1, 2.3])
    bib = np.minimum(np.minimum((w - x) * .9, (.9 - y) * 1.2 + .1 * (z - 48)), np.minimum((z - 42.6) * .9, (57.2 - z) * .9 + np.maximum(0, -y - 5) * .2))
    # thigh: a long strip down the front, pointed at both ends
    ax = nrm(KNEE - HIP); fr = nrm(A([.30, -.35, .85]) - ax * (A([.30, -.35, .85]) @ ax))
    ang = np.arccos(np.clip((Q - HIP - ((Q - HIP) @ ax)[:, None] * ax) @ fr / np.maximum(np.linalg.norm(Q - HIP - ((Q - HIP) @ ax)[:, None] * ax, axis=1), 1e-6), -1, 1))
    hw = np.interp(tt, [.17, .28, .5, .78, .95], [0, .50, .60, .52, 0])
    th = np.minimum((hw - ang) * 3.4, 2.2 - dt)
    muzzle = 1.6 * np.minimum(-4.6 - y, z - 56.3)                                             # never on the face or chin
    bib = np.minimum(bib, -muzzle)
    th = np.where((tt < .17) | (tt > .97), -3, th)
    return np.maximum.reduce([arm, fa, bib, th]) + noise


def fur_length(P, N):
    """How far the fur stands off the skin along its length, in cm (0 = bare)."""
    L = limb_dist(P); dark, bridge, leather, rim = face_masks(P)
    Q = np.array(P, float); Q[:, 0] = np.abs(Q[:, 0])
    keys = ["trunk", "uarm", "farm", "hand", "thigh", "calf", "foot", "tail", "head", "ear"]
    vals = A([1.35, 1.6, 1.4, .60, 1.35, 1.15, .68, 1.25, 1.02, .60])
    D = np.stack([L[k][1] for k in keys], 1); W = np.exp(-np.clip(D, -1.5, 30) / .7)
    l = (W @ vals) / np.maximum(W.sum(1), 1e-12)
    th = (Q - WRIST) @ HAND_D; hand = L["hand"][1] < 2.0
    l = np.where(hand, l * sst(6.0, 2.6, th) + .0, l)
    toe = np.maximum(0, (Q - BALL) @ FOOT_D); l = np.where(Q[:, 2] < 2.2, l * sst(2.2, .2, toe), l)
    l *= 1 - .70 * np.maximum(dark, bridge)
    l *= 1 - np.maximum(leather, rim)
    l *= 1 - palm_mask(P, N)
    l *= 1 - np.minimum(tip_mask(P) * 1.5, 1)
    return np.clip(l, 0, None)
