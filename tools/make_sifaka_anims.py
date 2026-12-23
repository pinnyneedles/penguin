#!/usr/bin/env python3
"""Animate the sifaka: AN_Sifaka_Idle (8 s loop) and AN_Sifaka_Leap (standing long jump with root motion).

    python tools/make_sifaka_anims.py check  idle|leap          # solve and print the quality checks
    python tools/make_sifaka_anims.py sheet  idle|leap out.png [view] [first last step]
    python tools/make_sifaka_anims.py frames idle|leap dir view first last step size spp [--fur]
    python tools/make_sifaka_anims.py export                    # FBX clips, sifaka/Sifaka_Anims.blend, sifaka/anim_report.json

Each clip is a set of motion curves for the body, head, hands and feet. Hands and feet go through the control rig's IK,
the jump follows a real parabola, and the tail is a small spring simulation. Frames count from 0 at 30 fps.
"""
import json, math, os, sys
import bpy, numpy as np
from mathutils import Matrix, Vector
from scipy.interpolate import CubicHermiteSpline, PchipInterpolator
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sifaka_geometry as S
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); OUT = os.path.join(ROOT, "sifaka")
FPS, G, KNUCKLE = 30, 980.0, 3.9
A = lambda *v: np.array(v, float)
rig = None; REST, PAR, ORDER = {}, {}, []


# ---------------------------------------------------------------------------
# Small maths helpers
# ---------------------------------------------------------------------------
def rx(d): c, s = math.cos(math.radians(d)), math.sin(math.radians(d)); return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
def ry(d): c, s = math.cos(math.radians(d)), math.sin(math.radians(d)); return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
def rz(d): c, s = math.cos(math.radians(d)), math.sin(math.radians(d)); return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
def ypr(e): return rz(e[1]) @ rx(e[0]) @ ry(e[2])                       # (pitch, yaw, roll); +pitch leans forward, +yaw turns to its left
def frame(y, z): y = S.nrm(y); z = z - y * (z @ y); z = S.nrm(z); return np.column_stack([np.cross(y, z), y, z])
def swing(a, b):
    a, b = S.nrm(a), S.nrm(b); v = np.cross(a, b); c = a @ b; K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]]); return np.eye(3) + K + K @ K / (1 + c)


def curve(keys, loop=None):
    """Eased curve through {frame: value or tuple}. With `loop` it repeats every that many frames."""
    t = sorted(keys); v = np.array([np.atleast_1d(np.asarray(keys[k], float)) for k in t]); t = np.array(t, float)
    if loop: t, v = np.concatenate([t + loop * k for k in (-1, 0, 1)]), np.concatenate([v] * 3)
    f = PchipInterpolator(t, v, axis=0); lo, hi = t[0], t[-1]
    return lambda x: f(np.clip(x, lo, hi))


def pulse(t, at, up, hold, down):
    """0 -> 1 -> 0 with eased sides: a blink or a flick starting at frame `at`."""
    return float(S.sst(at, at + up, np.array(t)) * (1 - S.sst(at + up + hold, at + up + hold + down, np.array(t))))


# ---------------------------------------------------------------------------
# Clips: each returns the state of the body at (fractional) frame t
# ---------------------------------------------------------------------------
HAND = dict(p=(6.9, -12.0, 42.6), y=(-.14, -.42, -.90), z=(.38, -.84, .32), e=(17, 9, 33), c=-22, s=0)          # relaxed: elbows tucked, wrists hanging in front of the chest
STAND = A(0, 3.6, 28.8)
BALL, ANKLE = np.array(S.BALL), np.array(S.ANKLE)


def trail(state, N, loop, gain=.030, lag=1.0):
    """Wrist follow-through: hands that hang free tip back against the way they are moving, a moment late."""
    def out(t):
        st = dict(state(t)); g = lambda x: state(x % N if loop else min(max(x, 0), N))
        for s in "lr":
            h = st["hand_" + s]
            if h.get("world"): continue
            a, b = (g(t - lag + d)["hand_" + s] for d in (-1, 1)); v = (np.array(b["p"], float) - np.array(a["p"], float)) / 2; n = np.linalg.norm(v); ends = 1.0 if loop else float(np.clip(min(t, N - t) / 4, 0, 1))
            st["hand_" + s] = dict(h, y=S.nrm(np.array(h["y"], float)) - ends * v * gain * min(1, 9 / (n + 1e-6)), c=float(np.ravel(h["c"])[0]))
        return st
    return out


def hand_keys(keys, loop=None):
    out = {}
    for k in "pyzecs": out[k] = curve({t: np.atleast_1d(h[k]) for t, h in keys.items()}, loop)
    return out


def idle():
    N = 240; w = lambda t, n, ph=0: math.sin(2 * math.pi * (n * t / N + ph))
    shift = curve({0: 0, 22: 0, 58: 2.3, 112: 2.5, 150: -2.0, 205: -2.2, 234: 0}, N)
    yaw = curve({0: 0, 26: 0, 35: 33, 40: 36, 80: 39, 90: 9, 122: 5, 131: -34, 137: -38, 176: -35, 188: -2, 236: 0}, N)
    pit = curve({0: 1, 26: 2, 31: 5, 38: -3, 80: -2, 86: 4, 94: 7, 122: 6, 128: 9, 138: -9, 176: -11, 184: 1, 200: 2, 236: 1}, N)
    rol = curve({0: 0, 30: 0, 42: 5, 80: 7, 92: 0, 122: 0, 138: -6, 176: -4, 190: 1, 236: 0}, N)
    lean = curve({0: 0, 60: -1.0, 95: 2.2, 122: 2.0, 145: -1.8, 180: -1.5, 210: .4, 236: 0}, N)
    eye = curve({0: 0, 22: 0, 26: 20, 34: 5, 60: 5, 62: -8, 76: -6, 80: -20, 88: -3, 118: 0, 122: -22, 131: -5, 158: -4, 160: 7, 172: 6, 176: 20, 186: 2, 236: 0}, N)
    fl, fr = curve({0: -14, 100: -14, 112: -22, 126: -12, 236: -14}, N), curve({0: -14, 40: -13, 150: -14, 164: -30, 176: -12, 236: -14}, N)

    raise_l = curve({0: .15, 30: 0, 90: .2, 126: .1, 142: .85, 172: 1, 196: 0, 236: .15}, N); raise_r = curve({0: 0, 24: .1, 44: .7, 76: .8, 98: .1, 150: 0, 200: .25, 236: 0}, N)

    def state(t):
        b = w(t, 5) + .22 * w(t, 10, .08); lag = w(t, 5, -.10); x = float(shift(t)[0]); y = float(yaw(t)[0]); y2 = float(yaw(t - 3)[0]); L = float(lean(t)[0])
        sniff = sum(pulse(t, a, 2, 0, 3) for a in (100, 106, 112, 117))
        st = dict(root=A(0, 0, 0), pel=STAND + A(x, .25 * w(t, 2, .1), .16 * b - .10 * abs(x)), pr=(-3.0 + L * .4, x * 1.6 + y2 * .06, -x * 1.5),
                  ch=(10.0 + L - 1.7 * b, y2 * .20 + x * .8, x * .9), hd=(float(pit(t)[0]) - 1.0 * sniff + .4 * lag, y, float(rol(t)[0])),
                  look=(float(eye(t)[0]), -.35 * float(pit(t)[0])), blink=max(pulse(t, a, 2, 1, 3.5) for a in (27, 85, 125, 180, 215)), jaw=.02 + .02 * max(b, 0),
                  ear=(26 * (pulse(t, 60, 1.5, 0, 2.5) + .7 * pulse(t, 65, 1.5, 0, 3)) - 6 * pulse(t, 118, 5, 40, 8), 26 * (pulse(t, 154, 1.5, 0, 2.5) + .7 * pulse(t, 159, 1.5, 0, 3)) - 6 * pulse(t, 22, 5, 45, 8)),
                  nose=5 * sniff, contact=("foot_l", "foot_r"), tail=(8 + 3 * w(t, 1, .2), 2.2 + .8 * w(t, 1, .45), 9 * w(t, 2, .05) + 5 * w(t, 1, .3)), shrug=2.4 * b)
        for s, k, f in (("l", 1, fl), ("r", -1, fr)):
            d = 1 if s == "l" else -1; h = {q: np.array(np.atleast_1d(v), float) for q, v in HAND.items()}
            h["p"] = h["p"] + A(.25 * d * w(t, 2, .1 * d), -.70 * lag + .3 * w(t, 3, .3 * d), .55 * lag + d * .22 * w(t, 2, .2)); h["c"] = f(t)
            u = float((raise_l if s == "l" else raise_r)(t)[0]); h["p"] = h["p"] + u * A(-.6, -.5, 3.4); h["y"] = h["y"] + u * A(-.10, -.25, .35); st["hand_" + s] = h       # a hand drifts up toward the chest, then drops back
            st["foot_" + s] = dict(plant=True, ball=BALL, pitch=0.0, toe=0.0, grip=-1.5 + 1.2 * w(t, 2, .25 * d))
        return st
    return state, N, True


# Leap: crouch, push (feet leave at UP), parabola, feet touch at DOWN, absorb, settle
UP, DOWN, LEAP_N, DIST = 25, 43, 78, 132.0


def leap():
    f = 1 / FPS; T = (DOWN - UP) * f; z0, z1 = 37.0, 30.4; vz = (z1 - z0 + G * T * T / 2) / T; y0 = STAND[1] - 16.5; y1 = STAND[1] - DIST + 6.6; vy = (y1 - y0) / T
    ts = [0, 7, 17, 20, UP]; vel = f                                                                      # knots with matched speeds, per frame
    pushz = CubicHermiteSpline(ts, [28.8, 29.9, 15.2, 14.6, z0], [0, 0, -.55, .30, vz * vel]); pushy = CubicHermiteSpline(ts, [STAND[1], 3.0, 5.0, 4.4, y0], [0, 0, .05, -.75, vy * vel])
    te = [DOWN, DOWN + 5, DOWN + 14, DOWN + 22, LEAP_N]; vz1 = vz - G * T
    landz = CubicHermiteSpline(te, [z1, 15.6, 29.3, 28.5, 28.8], [vz1 * vel, 0, .12, 0, 0]); landy = CubicHermiteSpline(te, [y1, STAND[1] - DIST - 1.0, STAND[1] - DIST - 1.2, STAND[1] - DIST + .25, STAND[1] - DIST], [vy * vel, -.35, .10, 0, 0])
    V = lambda t: np.clip(np.minimum((t - 20) / 5, (DOWN + 5 - t) / 5), 0, 1); grid = np.linspace(0, LEAP_N, LEAP_N * 20 + 1); cum = np.cumsum(V(grid)); cum /= cum[-1]
    body = curve({0: (-3, 10), 7: (-4, 7), 17: (30, 57), 20: (31, 58), UP: (16, 6), 30: (3, -3), 36: (-3, 6), DOWN: (2, 16), DOWN + 5: (25, 50), DOWN + 14: (1, 14), DOWN + 22: (-4, 9), LEAP_N: (-3, 10)})
    head = curve({0: 1, 7: -5, 17: 4, 20: -2, UP: -12, 32: 2, 38: 15, DOWN: 16, DOWN + 5: 11, DOWN + 13: -3, DOWN + 22: 2, LEAP_N: 1})
    eye = curve({0: 0, 5: -5, 17: -5, UP: 0, 34: 12, DOWN: 8, DOWN + 9: 0, LEAP_N: 0})
    tail = curve({0: (8, 2.2), 8: (12, 3), 17: (30, 4.5), 20: (28, 4), UP: (8, .5), 34: (12, .5), DOWN: (20, 2), DOWN + 5: (30, 4), DOWN + 15: (6, 1.8), LEAP_N: (8, 2.2)})
    ears = curve({0: 0, 7: -10, 17: -8, 23: 24, 36: 20, DOWN: 6, DOWN + 6: 14, DOWN + 14: -6, LEAP_N: 0}); shrug = curve({0: 0, 17: -6, 24: 4, 29: 26, 36: 26, DOWN: 18, DOWN + 6: 4, DOWN + 16: 0, LEAP_N: 0})
    H = HAND; back = dict(p=(12.0, 7.5, 34.2), y=(.10, .50, -.86), z=(.92, .10, .15), e=(20, 22, 48), c=-22)
    hk = {0: H, 6: dict(H, p=(7.5, -12.4, 43.8)), 11: dict(H, p=(13.4, -4.0, 37.8), y=(.45, -.25, -.86), z=(.88, -.10, .45), e=(24, 17, 42)), 16.5: back, 18.5: dict(back, p=(12.5, 8.2, 34.9)), 21: dict(H, p=(18.2, -2.5, 36.5), y=(.50, -.45, -.74), z=(.86, -.05, .50), e=(27, 16, 43)), 23.5: dict(p=(14.6, -12.8, 44.5), y=(.16, -.95, .05), z=(.68, -.05, .73), e=(26, 14, 41), c=-10),
          27: dict(p=(13.5, -12.4, 58.8), y=(.18, -.50, .85), z=(.45, .55, .55), e=(28, 9, 47), c=-4), 31: dict(p=(15.8, -1.2, 65.2), y=(.34, -.22, .92), z=(.35, .80, .15), e=(30, 9, 50), c=-3),
          37: dict(p=(17.0, -4.6, 62.6), y=(.38, -.50, .78), z=(.40, .72, .50), e=(30, 10, 46), c=-5), DOWN: dict(p=(15.4, -13.0, 55.5), y=(.22, -.84, .42), z=(.50, .40, .75), e=(28, 13, 42), c=-8),
          DOWN + 5: dict(p=(13.6, -15.0, 45.5), y=(.08, -.96, -.15), z=(.60, -.10, .78), e=(25, 14, 40), c=-10), DOWN + 11: dict(H, p=(10.6, -14.6, 42.6), y=(-.05, -.78, -.60)),
          DOWN + 18: dict(H, p=(7.3, -11.5, 41.2)), DOWN + 26: dict(H, p=(6.8, -12.1, 42.9)), LEAP_N: H}
    hands = hand_keys({t: dict(h, s=0) for t, h in hk.items()})
    heel = curve({0: 0, 19: 0, 22: 16, UP: 58, UP + 1: 60})
    pelvis = lambda t: A(0, float(pushy(t)), float(pushz(t))) if t <= UP else A(0, y0 + vy * (t - UP) * f, z0 + vz * (t - UP) * f - G * ((t - UP) * f) ** 2 / 2) if t <= DOWN else A(0, float(landy(t)), float(landz(t)))
    ankle_up = lift(BALL, 58)[0] - pelvis(UP); ankle_dn = ANKLE + A(0, -DIST, 0) - pelvis(DOWN)            # relative to the pelvis
    legs = curve({UP: ankle_up, UP + 1: ankle_up * A(1, 1.10, 1.065), 28: ankle_up * A(.88, 1.25, .93), 33: (6.6, 2.5, -19.5), 38: (7.4, -8.2, -22.5), 40.5: ankle_dn + A(-.4, -2.4, -.7), DOWN: ankle_dn})
    fp = curve({UP: 58, 28: 66, 33: 34, 38: 2, 41: -7, DOWN: 0}); toe = curve({0: 0, 19: 0, UP: -58, UP + 2: -12, 33: 8, 38: -12, 41: -16, DOWN: -10, DOWN + 2: 0}); grip = curve({0: -1.5, 17: -5, 21: 0, UP: 3, UP + 4: -30, 33: -24, 38: -4, 41: 4, DOWN + 2: -3, DOWN + 14: -2, LEAP_N: -1.5})

    def state(t):
        P, C = body(t); hd = float(head(t)[0]); tp, tc = tail(t); br = math.sin(2 * math.pi * t / 48) * float(np.clip((t - 55) / 10, 0, 1) * np.clip((LEAP_N - t) / 8, 0, 1))
        st = dict(root=A(0, -DIST * np.interp(t, grid, cum), 0), pel=pelvis(t), pr=(P, 0, 0), ch=(C - 1.2 * br, 0, 0), hd=(hd, 0, 0), look=(0, float(eye(t)[0])), blink=max(pulse(t, 13, 2, 1, 3), .85 * pulse(t, DOWN - 1, 2, 2, 4)), jaw=.02 + .10 * pulse(t, UP, 4, 8, 8),
                  ear=(float(ears(t)[0]),) * 2, nose=0, contact=("foot_l", "foot_r") if t <= UP or t >= DOWN else (), tail=(tp, tc, 0), shrug=float(shrug(t)[0]) + 1.5 * br)
        for s, k in (("l", 1), ("r", -1)):
            d = .8 if k < 0 else 0                                                                      # one side trails by under a frame so the arms don't mirror exactly
            st["hand_" + s] = {q: c(t - d * float(np.clip(t / 6, 0, 1) * np.clip((LEAP_N - t) / 6, 0, 1))) for q, c in hands.items()}
            g = float(grip(t)[0])
            if t <= UP: st["foot_" + s] = dict(plant=True, ball=BALL, pitch=float(heel(t)[0]), toe=float(toe(t)[0]), grip=g)
            elif t >= DOWN: st["foot_" + s] = dict(plant=True, ball=BALL + A(0, -DIST, 0), pitch=0.0, toe=float(toe(t)[0]), grip=g)
            else: st["foot_" + s] = dict(plant=False, ankle=pelvis(t) + legs(t) , pitch=float(fp(t)[0]), toe=float(toe(t)[0]), grip=g)
        return st
    return trail(state, LEAP_N, False), LEAP_N, False


CLIPS = dict(idle=("AN_Sifaka_Idle", idle, {}), leap=("AN_Sifaka_Leap", leap, dict(root_motion_cm=DIST, takeoff_frame=UP, landing_frame=DOWN)))      # sifaka_moves.py adds the rest


def lift(ball, pitch):
    """Ankle position and foot turn when the heel rises by `pitch` degrees about the ball of the foot."""
    X = np.array(S.FOOT_X); K = np.array([[0, -X[2], X[1]], [X[2], 0, -X[0]], [-X[1], X[0], 0]]); a = math.radians(pitch); R = np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K
    return np.array(ball) + R @ (ANKLE - BALL), R


# ---------------------------------------------------------------------------
# Solver: state -> control rig -> every exported bone
# ---------------------------------------------------------------------------
def load():
    global rig
    bpy.ops.wm.open_mainfile(filepath=os.path.join(OUT, "Sifaka.blend")); rig = bpy.data.objects["Armature"]
    for s in "lr":
        for c in rig.pose.bones["lowerarm_twist_01_" + s].constraints: c.euler_order = "XZY"                 # the default order flips when the wrist turns past 90 degrees
    for b in rig.data.bones: REST[b.name] = np.array(b.matrix_local); PAR[b.name] = b.parent.name if b.parent else None; ORDER.append(b.name)


SPINE = [f"spine_0{i}" for i in range(1, 6)]


def torso(st):
    """Turn (relative to rest) and head position of the trunk and head bones."""
    D = {"root": np.eye(3), "pelvis": ypr(st["pr"])}; X = {"root": np.array(st["root"], float), "pelvis": np.array(st["pel"], float)}; a, c, h = (np.array(st[k], float) for k in ("pr", "ch", "hd"))
    def add(n, R): p = PAR[n]; D[n] = R; X[n] = X[p] + D[p] @ (REST[n][:3, 3] - REST[p][:3, 3])
    for i, n in enumerate(SPINE): add(n, ypr(a + (c - a) * (i + .6) / 4.6))
    n1, n2 = st.get("neck", (.36, .72)); add("neck_01", ypr(c + (h - c) * n1)); add("neck_02", ypr(c + (h - c) * n2)); add("head", ypr(h)); return D, X


TAILB = [f"tail_{i:02d}" for i in range(1, len(S.TAIL))]
TP = np.array([np.array(p, float) for p in S.TAIL]); TL = np.linalg.norm(np.diff(TP, axis=0), axis=1); TD = np.diff(TP, axis=0) / TL[:, None]


def tail_want(st, D):
    """Posed direction of each tail segment: st['tail'] = (lift at the root, extra curl per segment, sideways sway)."""
    lift_, curl, sway = st["tail"]; out = []
    for i in range(len(TD)): out.append(D["pelvis"] @ rz(sway * (i + 1) / 4) @ rx(-(-lift_ * min(1, (i + 1) / 3) - curl * i)) @ TD[i])
    return np.array(out)


TAIL_SPRING = dict(w0=20, w1=13, z=1.1, drag=.9, b0=20, b1=28, stiff=.6)


def tail_sim(state, N, loop, sub=10):
    """Spring chain: each joint is pulled toward its posed place behind the one before it, with drag, and never below ground."""
    dt = 1 / FPS / sub; n = len(TD); q_ = TAIL_SPRING; om = np.linspace(q_['w0'], q_['w1'], n); K, C, drag = om ** 2, 2 * q_['z'] * om, q_['drag']; bend = np.cos(np.radians(np.linspace(q_['b0'], q_['b1'], n))); res = {}
    def base(t): st = state(t % N if loop else np.clip(t, 0, N)); D, X = torso(st); p0 = X["pelvis"] + D["pelvis"] @ (TP[0] - REST["pelvis"][:3, 3]); return p0, tail_want(st, D)
    p, d = base(0); x = np.vstack([p, p + np.cumsum(d * TL[:, None], 0)]); v = np.zeros_like(x)
    start = -2 * N if loop else -90
    for k in range(start * sub, N * sub + 1):
        t = k / sub; p, d = base(t if loop else max(t, 0)); old = x.copy(); x[0] = p; v[0] = (p - old[0]) / dt if k > start * sub else 0
        for i in range(n):
            w_ = d[i] if i == 0 else S.nrm(q_['stiff'] * d[i] + (1 - q_['stiff']) * swing(d[i - 1], S.nrm(x[i] - x[i - 1])) @ d[i])   # an elastic rod: each segment mostly follows the one before
            a = K[i] * (x[i] + w_ * TL[i] - x[i + 1]) + C[i] * (v[i] - v[i + 1]) - drag * v[i + 1]; v[i + 1] += a * dt; q = x[i + 1] + v[i + 1] * dt
            q[2] = max(q[2], 1.9); u = S.nrm(q - x[i]); c = u @ w_
            if c < bend[i]: e = S.nrm(u - w_ * c); u = w_ * bend[i] + e * math.sqrt(1 - bend[i] ** 2)                    # never bends sharper than a real tail
            q = x[i] + u * TL[i]; v[i + 1] = (q - old[i + 1]) / dt; x[i + 1] = q
        if k >= 0 and k % sub == 0: res[k // sub] = x.copy()
    # soften single-frame jerks: a short blur of the segment directions over time
    X = np.array([res[t] for t in range(N + 1)]); D = np.diff(X, axis=1); g = np.exp(-.5 * (np.arange(-4, 5) / 1.35) ** 2); g /= g.sum()
    ix = np.arange(N + 1)[:, None] + np.arange(-4, 5)[None]; ix = ix % N if loop else np.clip(ix, 0, N); D = np.einsum("k,tkij->tij", g, D[ix]); D *= TL[None, :, None] / np.linalg.norm(D, axis=2, keepdims=True)
    Y = np.concatenate([X[:, :1], X[:, :1] + np.cumsum(D, 1)], 1)
    for t in range(N + 1):
        for i in range(n):
            if Y[t, i + 1, 2] < 1.9: q = Y[t, i + 1].copy(); q[2] = 1.9; Y[t, i + 1:] += Y[t, i] + S.nrm(q - Y[t, i]) * TL[i] - Y[t, i + 1]
    return {t: Y[t] for t in range(N + 1)}


def solve(state, N, loop):
    """Pose the control rig on every frame; returns control poses, slider values and the finished matrix of every bone."""
    tails = tail_sim(state, N, loop); P = rig.pose.bones; ctrl, props, full = [], [], []
    for o in bpy.data.objects:
        if o.type == "MESH": o.hide_viewport = True
    for t in range(N + 1):
        st = state(t % N if loop else t); D, X = torso(st); M = {}
        def put(n, x, R): M[n] = np.eye(4); M[n][:3, :3] = R; M[n][:3, 3] = x
        for n in D: put(n, X[n], D[n] @ REST[n][:3, :3])
        c0, Dc = REST["spine_05"][:3, 3], D["spine_05"]; chest = lambda p: X["spine_05"] + Dc @ (np.array(p) - c0)
        for s, k in (("l", 1), ("r", -1)):
            m = A(k, 1, 1); n = "clavicle_" + s; put(n, chest(REST[n][:3, 3]), Dc @ ry(-k * np.ravel(st["shrug"])[0 if k > 0 or np.size(st["shrug"]) == 1 else 1]) @ REST[n][:3, :3])
            h = st["hand_" + s]; E = REST["CTRL_elbow_" + s][:3, :3]
            if h.get("world"): put("CTRL_hand_" + s, h["p"] * m, frame(h["y"] * m, h["z"] * m)); put("CTRL_elbow_" + s, M[n][:3, 3] + h["e"] * m, E)      # placed in the world: on the ground or a trunk
            else: put("CTRL_hand_" + s, chest(h["p"] * m), frame(Dc @ (h["y"] * m), Dc @ (h["z"] * m))); put("CTRL_elbow_" + s, chest(h["e"] * m), E)
            f = st["foot_" + s]; mir = np.diag(m)
            if "y" in f: an, R = f["ankle"], frame(f["y"], f["z"]) @ np.linalg.inv(REST["CTRL_foot_l"][:3, :3])                               # gripping something
            elif f["plant"]: an, R = lift(f["ball"], f["pitch"])
            else: an, R = f["ankle"], lift(BALL, f["pitch"])[1]
            an, R = an * m, mir @ R @ mir; put("CTRL_foot_" + s, an, R @ REST["CTRL_foot_" + s][:3, :3])
            hip = X["pelvis"] + D["pelvis"] @ (REST["thigh_" + s][:3, 3] - REST["pelvis"][:3, 3]); out = S.nrm(rz(st["pr"][1]) @ (np.array(f.get("knee", (.34, -.90, .28))) * m)); put("CTRL_knee_" + s, (hip + an) / 2 + out * 30, REST["CTRL_knee_" + s][:3, :3])
            tR = R @ mir @ lift(BALL, f["toe"])[1] @ mir if "y" in f else mir @ lift(BALL, f["pitch"] + f["toe"])[1] @ mir; bx = an + R @ (REST["ball_" + s][:3, 3] - REST["foot_" + s][:3, 3]); put("foot_" + s, an, R @ REST["foot_" + s][:3, :3]); put("ball_" + s, bx, tR @ REST["ball_" + s][:3, :3])
            for n, c in (("CTRL_fingers_", h["c"]), ("CTRL_toes_", f["grip"])): B = np.eye(4); B[:3, :3] = rx(float(np.atleast_1d(c)[0])); M[n + s] = B                 # local curl
            n = "ear_" + s; put(n, X["head"] + D["head"] @ (REST[n][:3, 3] - REST["head"][:3, 3]), D["head"] @ rz(k * st["ear"][0 if k > 0 else 1]) @ rx(.25 * st["ear"][0 if k > 0 else 1]) @ REST[n][:3, :3])
        put("nose", X["head"] + D["head"] @ (REST["nose"][:3, 3] - REST["head"][:3, 3]), D["head"] @ rx(-st["nose"]) @ REST["nose"][:3, :3])
        eyes = X["head"] + D["head"] @ (A(0, S.EYE_C[1], S.EYE_C[2]) - REST["head"][:3, 3]); put("CTRL_look", eyes + D["head"] @ rz(st["look"][0]) @ rx(st["look"][1]) @ A(0, -45, 0), D["head"] @ REST["CTRL_look"][:3, :3])
        x = tails[t % N if loop else t]
        for i, n in enumerate(TAILB): put(n, x[i], swing(D["pelvis"] @ TD[i], x[i + 1] - x[i]) @ D["pelvis"] @ REST[n][:3, :3])
        pose = {}
        for s in "lr":                                                                                  # thumbs can open away from the curling fingers
            th = st["hand_" + s].get("thumb", (0, 0, 0)); n = "thumb_01_" + s; P[n].matrix_basis = Matrix((ypr((th[0], th[1] * (1 if s == "l" else -1), th[2] * (1 if s == "l" else -1)))).tolist()).to_4x4(); pose[n] = P[n].matrix_basis.copy()
        for n in ORDER:
            if n not in M or n.startswith("foot_"): continue                                          # the feet follow their controls
            if n.startswith(("CTRL_fingers", "CTRL_toes")): B = M[n]
            else: q = PAR[n]; B = np.linalg.inv((M[q] @ np.linalg.inv(REST[q]) if q else np.eye(4)) @ REST[n]) @ M[n]
            P[n].matrix_basis = Matrix(B.tolist()); pose[n] = P[n].matrix_basis.copy()
        for k_, v in (("blink_l", st["blink"]), ("blink_r", st["blink"]), ("jaw_open", st["jaw"])): rig[k_] = float(v)
        rig.update_tag(); bpy.context.view_layer.update(); F = {n: np.array(P[n].matrix) for n in ORDER}
        for a, b in (("ik_foot_l", "foot_l"), ("ik_foot_r", "foot_r"), ("ik_hand_gun", "hand_r"), ("ik_hand_r", "hand_r"), ("ik_hand_l", "hand_l")): F[a] = F[b]
        for a in ("ik_foot_root", "ik_hand_root"): F[a] = F["root"] @ np.linalg.inv(REST["root"]) @ REST[a]
        ctrl.append(pose); props.append((st["blink"], st["jaw"])); full.append(F)
    for o in bpy.data.objects:
        if o.type == "MESH": o.hide_viewport = False
    return ctrl, props, full


def skin(full):
    """Body skin vertices (no fur) on every frame, by linear blend skinning as the engine does it."""
    ob = bpy.data.objects["SK_Sifaka_Body"]; me = ob.data; V = np.array([v.co[:] for v in me.vertices]); names = [g.name for g in ob.vertex_groups]; W = np.zeros((len(V), len(names)))
    for v in me.vertices:
        for g in v.groups: W[v.index, g.group] = g.weight
    used = [i for i, n in enumerate(names) if W[:, i].any()]; H = np.c_[V, np.ones(len(V))]; out = []
    for F in full: out.append(sum(W[:, i, None] * (H @ (F[names[i]] @ np.linalg.inv(REST[names[i]])).T)[:, :3] for i in used))
    return np.array(out), W, names, [tuple(p.vertices) for p in me.polygons]


def contact_slip(state, N, loop, full, speed):
    """How far a hand or foot that should be planted drifts, after taking out the clip's ground speed."""
    v = np.array(speed, float) / FPS; worst = {}
    for limb in ("foot_l", "foot_r", "hand_l", "hand_r"):
        at = lambda t: full[t]["ball" + limb[4:]][:3, 3] if limb[0] == "f" else full[t]["hand" + limb[4:]][:3, 3] + full[t]["hand" + limb[4:]][:3, 1] * KNUCKLE
        run = None
        for t in range(N + 1):
            if limb not in state(t % N if loop else t).get("contact", ()): run = None; continue
            if run is None: run = (t, at(t))
            worst[limb] = max(worst.get(limb, 0), float(np.linalg.norm(at(t) + v * (t - run[0]) - run[1])))
    return {k: round(d, 4) for k, d in worst.items()}


def check(name, state, N, loop, ctrl, full, speed=(0, 0, 0)):
    from mathutils.bvhtree import BVHTree
    r = {}; pos = lambda n: np.array([F[n][:3, 3] for F in full]); err = {c: max(np.linalg.norm(F[b][:3, 3] - F[c][:3, 3]) for F in full) for c, b in [(f"CTRL_{l}_{s}", f"{l}_{s}") for l in ("hand", "foot") for s in "lr"]}
    r["ik_error_cm"] = {k: round(float(v), 3) for k, v in err.items()}
    r["contact_slide_cm"] = contact_slip(state, N, loop, full, speed)
    if loop: r["loop_seam_cm"] = round(max(np.linalg.norm(full[0][n] - full[-1][n]) for n in full[0]), 5); v0 = np.array([full[1][n][:3, 3] - full[0][n][:3, 3] for n in full[0]]); v1 = np.array([full[-1][n][:3, 3] - full[-2][n][:3, 3] for n in full[0]]); r["loop_speed_step_cm"] = round(float(np.abs(v0 - v1).max()), 4)
    # sudden joint moves: biggest local turn per frame, and biggest change of it
    worst = []
    for n in ORDER:
        if n.startswith("CTRL_") or n.startswith("ik_") or not PAR[n] or "eyelid" in n: continue
        L = [np.linalg.inv(F[PAR[n]]) @ F[n] for F in full]; w = np.array([rotvec(L[i][:3, :3].T @ L[i + 1][:3, :3]) for i in range(N)]); a = np.linalg.norm(np.diff(w, axis=0), axis=1); worst.append((round(float(np.degrees(a.max())), 1), n, int(a.argmax()) + 1, round(float(np.degrees(np.linalg.norm(w, axis=1).max())), 1)))
    r["sharpest_joint_changes_deg"] = sorted(worst, reverse=True)[:8]
    V, W, names, Fc = skin(full); z = V[..., 2].min(1); f0 = int(z.argmin()); r["lowest_skin_cm"] = (round(float(z.min()), 2), f0, names[W[V[f0, :, 2].argmin()].argmax()])
    if CLIPS.get(name, (0, 0, {}))[2].get("trunk"):
        import sifaka_moves as MV; ds = MV.TRUNK_R - np.hypot(V[..., 0], V[..., 1] - MV.TRUNK_Y); own = np.array([names[i] for i in W.argmax(1)]); r["deepest_in_trunk_cm"] = {}
        fing = np.array([n.split("_")[0] in ("index", "middle", "ring", "pinky", "thumb", "hallux") or n.startswith("toe") for n in own]); r["fingers_in_trunk_cm"] = round(float(ds[:, fing].max()), 2)
        for lab, keep in (("head", ("head", "jaw", "nose", "neck")), ("trunk of body", ("spine", "pelvis", "thigh", "calf", "clavicle", "upperarm", "lowerarm"))): i = np.array([n.startswith(keep) for n in own]); q = ds[:, i]; r["deepest_in_trunk_cm"][lab] = (round(float(q.max()), 2), int(np.unravel_index(q.argmax(), q.shape)[0]))
    # arms, tail and legs pushing into the body
    dom = W.argmax(1); grp = lambda *k: np.isin(dom, [i for i, n in enumerate(names) if n.startswith(k)])
    arm = {s: grp(*[p + s for p in ("hand_", "lowerarm_")]) | np.isin(dom, [i for i, n in enumerate(names) if n.endswith("_" + s) and n[:-5] in S.HAND]) for s in "lr"}; core = grp("pelvis", "spine", "neck", "head", "jaw", "thigh", "calf"); fm = np.array([all(core[i] for i in f) for f in Fc]); deep = {}
    tl = grp("tail_05", "tail_06", "tail_07", "tail_08", "tail_09", "tail_10")
    for f in range(0, N + 1, 2):
        tr = BVHTree.FromPolygons(V[f].tolist(), [Fc[i] for i in np.flatnonzero(fm)])
        for lab, mk in (("arm_l", arm["l"]), ("arm_r", arm["r"]), ("tail", tl)):
            if cKDTree(V[f][core]).query(V[f][mk])[0].min() > 1.2: continue                             # surfaces that cross have close vertices; this skips false hits through the open edge at the ears
            for i in np.flatnonzero(mk)[::5]:
                c, nn, _, d = tr.find_nearest(Vector(V[f][i]))
                if c and (Vector(V[f][i]) - c).dot(nn) < 0 and d < 4 and d > deep.get(lab, (0,))[0]: deep[lab] = (round(d, 2), f, names[dom[i]], names[dom[Fc[np.flatnonzero(fm)[_]][0]]])
    r["deepest_clip_cm"] = deep; return r


def rotvec(R):
    c = np.clip((np.trace(R) - 1) / 2, -1, 1); a = math.acos(c); v = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]]); return v * (.5 if a < 1e-5 else a / (2 * math.sin(a)))


# ---------------------------------------------------------------------------
# Actions, export, pictures
# ---------------------------------------------------------------------------
def fcurves(act, slot_owner):
    s = act.slots.new("OBJECT", slot_owner.name); return s, act.layers.new("Layer").strips.new(type="KEYFRAME").channelbag(s, ensure=True).fcurves


def key(fc, path, idx, vals, group):
    vals = vals[:1] if np.ptp(vals) < 1e-6 else vals                                                  # a channel that never moves needs one key
    c = fc.new(path, index=idx, group_name=group); c.keyframe_points.add(len(vals)); c.keyframe_points.foreach_set("co", np.column_stack([np.arange(len(vals)), vals]).ravel()); c.keyframe_points.foreach_set("interpolation", [1] * len(vals)); c.update()


def make_action(name, owner, basis, props=None):
    """basis: {bone: [4x4 basis matrix per frame]}"""
    act = bpy.data.actions.new(name); act.use_fake_user = True; slot, fc = fcurves(act, owner)
    for n, Ms in basis.items():
        L, Q = [], []
        for m in Ms: l, q, _ = Matrix(m).decompose(); q = -q if Q and q.dot(Q[-1]) < 0 else q; L.append(l); Q.append(q)
        L, Q = np.array([l[:] for l in L]), np.array([q[:] for q in Q])
        for i in range(3): key(fc, f'pose.bones["{n}"].location', i, L[:, i], n)                        # always keyed, so switching clips never leaves a bone behind
        for i in range(4): key(fc, f'pose.bones["{n}"].rotation_quaternion', i, Q[:, i], n)
    if props is not None:
        for k, col in (("blink_l", 0), ("blink_r", 0), ("jaw_open", 1)): key(fc, f'["{k}"]', 0, np.array(props)[:, col], "Face")
    act.use_frame_range = True; act.frame_start, act.frame_end = 0, len(next(iter(basis.values()))) - 1; return act, slot


def local_basis(full):
    B = {n: [] for n in ORDER if not n.startswith("CTRL_")}
    for F in full:
        for n in B: q = PAR[n]; B[n].append(np.linalg.inv((F[q] @ np.linalg.inv(REST[q]) if q else np.eye(4)) @ REST[n]) @ F[n])
    return B


def contact_frames(state, N, loop):
    """{limb: [[first, last], ...]}: when each hand and foot is planted."""
    out = {}
    for limb in ("foot_l", "foot_r", "hand_l", "hand_r"):
        on = [limb in state(t % N if loop else t).get("contact", ()) for t in range(N + 1)]; run = []
        for t, c in enumerate(on):
            if c and (t == 0 or not on[t - 1]): run.append([t, t])
            if c: run[-1][1] = t
        if run: out[limb] = run
    return out


def export():
    import subprocess
    from concurrent.futures import ThreadPoolExecutor
    one = lambda c: (c, json.loads((lambda o: o[o.index("{"):])(subprocess.run([sys.executable, os.path.abspath(__file__), "check", c], capture_output=True, text=True, check=True).stdout)))
    with ThreadPoolExecutor(4) as ex: checks = dict(ex.map(one, CLIPS))                                # the slow checks run side by side
    load(); sc = bpy.context.scene; sc.render.fps = FPS; rep = {}; acts = []
    clean = rig.copy(); clean.data = rig.data.copy(); clean.animation_data_clear(); sc.collection.objects.link(clean)          # plain skeleton: no controls, no constraints
    bpy.ops.object.select_all(action="DESELECT"); clean.select_set(True); bpy.context.view_layer.objects.active = clean; bpy.ops.object.mode_set(mode="EDIT")
    for b in [b for b in clean.data.edit_bones if b.name.startswith("CTRL_")]: clean.data.edit_bones.remove(b)
    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in clean.pose.bones:
        pb.rotation_mode = "QUATERNION"
        for c in list(pb.constraints): pb.constraints.remove(c)
    for k in ("blink_l", "blink_r", "jaw_open"): del clean[k]
    rig.name = "ControlRig"; clean.name = "Armature"
    for cid, (name, fn, meta) in CLIPS.items():
        state, N, loop = fn(); ctrl, props, full = solve(state, N, loop); rep[name] = dict(frames=N, seconds=round(N / FPS, 3), loop=loop, **{k: v for k, v in meta.items() if k not in ("frame", "trunk", "preview_z")}, contacts=contact_frames(state, N, loop), **checks[cid])
        act, slot = make_action(name, clean, local_basis(full)); clean.animation_data_create(); clean.animation_data.action = act; clean.animation_data.action_slot = slot
        sc.frame_start, sc.frame_end = 0, N; sc.frame_set(0); bpy.ops.object.select_all(action="DESELECT"); clean.select_set(True); bpy.context.view_layer.objects.active = clean; old = sc.name; sc.name = name
        bpy.ops.export_scene.fbx(filepath=os.path.join(OUT, name + ".fbx"), use_selection=True, object_types={"ARMATURE"}, global_scale=1, apply_unit_scale=True, apply_scale_options="FBX_SCALE_UNITS", axis_forward="X", axis_up="Z",
            use_space_transform=True, bake_space_transform=False, add_leaf_bones=False, primary_bone_axis="Y", secondary_bone_axis="X", use_armature_deform_only=False, bake_anim=True, bake_anim_use_all_bones=True,
            bake_anim_use_nla_strips=False, bake_anim_use_all_actions=False, bake_anim_force_startend_keying=True, bake_anim_step=1, bake_anim_simplify_factor=0)
        sc.name = old; clean.animation_data.action = None; bpy.data.actions.remove(act)
        acts.append((name, {n: [c[n] for c in ctrl] for n in ctrl[0]}, props, N)); np.savez_compressed(os.path.join(OUT, "_cache", name + ".npz"), names=[n for n in ORDER if not n.startswith("CTRL_")], M=np.array([[F[n] for n in ORDER if not n.startswith("CTRL_")] for F in full]))
    bpy.data.objects.remove(clean); rig.name = "Armature"; made = []
    for name, b, props, N in acts: made.append((*make_action(name, rig, b, props), N))
    for pb in rig.pose.bones: pb.matrix_basis = Matrix.Identity(4)
    for k in ("blink_l", "blink_r", "jaw_open"): rig[k] = 0.0
    act, slot, N = made[0]; ad = rig.animation_data or rig.animation_data_create(); ad.action = act; ad.action_slot = slot; sc.frame_start, sc.frame_end = 0, N; sc.frame_set(0)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "Sifaka_Anims.blend"), relative_remap=False, compress=True); os.path.exists(os.path.join(OUT, "Sifaka_Anims.blend1")) and os.remove(os.path.join(OUT, "Sifaka_Anims.blend1"))
    json.dump(rep, open(os.path.join(OUT, "anim_report.json"), "w"), indent=1, default=float); print("EXPORTED", len(rep))


CAMS = dict(side=(1, -.16, .15), hero=(.80, -1, .16), front=(.12, -1, .06), back=(-.5, 1, .2), face=(.35, -1, .02), follow=(.95, -.42, .12))


def pictures(name, path, view, frames, size, spp, fur, sheet):
    from PIL import Image, ImageDraw
    import sifaka_pose as SP
    global rig
    state, N, loop = CLIPS[name][1](); ctrl, props, full = solve(state, N, loop); sc = bpy.context.scene; W, H = size
    if not fur: bpy.data.objects["SK_Sifaka_Fur"].hide_render = True; bpy.data.objects["SK_Sifaka_Fur"].hide_viewport = True
    cam = SP.studio((W, H), spp); sc.render.use_persistent_data = True; sc.cycles.use_adaptive_sampling = True
    me = bpy.data.meshes.new("Floor"); me.from_pydata([(-900, -900, 0), (900, -900, 0), (900, 900, 0), (-900, 900, 0)], [], [(0, 1, 2, 3)]); fl = bpy.data.objects.new("Floor", me); sc.collection.objects.link(fl); m = bpy.data.materials.new("Floor"); nt = m.node_tree; b = nt.nodes["Principled BSDF"]; b.inputs["Roughness"].default_value = .95
    ck = nt.nodes.new("ShaderNodeTexChecker"); ck.inputs["Scale"].default_value = 1 / 20; tc = nt.nodes.new("ShaderNodeTexCoord"); va = nt.nodes.new("ShaderNodeVectorMath"); va.inputs[1].default_value = (0, 0, 10); nt.links.new(tc.outputs["Object"], va.inputs[0]); nt.links.new(va.outputs[0], ck.inputs["Vector"]); ck.inputs["Color1"].default_value, ck.inputs["Color2"].default_value = (.26, .32, .24, 1), (.30, .365, .275, 1); nt.links.new(ck.outputs[0], b.inputs[0]); me.materials.append(m)
    sub = nt.nodes.new("ShaderNodeVectorMath"); sub.operation = "DISTANCE"; sub.inputs[1].default_value = (0, -60, 0); nt.links.new(tc.outputs["Object"], sub.inputs[0]); mr = nt.nodes.new("ShaderNodeMapRange"); mr.interpolation_type = "SMOOTHSTEP"; mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 130, 480
    nt.links.new(sub.outputs["Value"], mr.inputs["Value"]); mx = nt.nodes.new("ShaderNodeMixShader"); tr = nt.nodes.new("ShaderNodeBsdfTransparent"); nt.links.new(mr.outputs[0], mx.inputs[0]); nt.links.new(b.outputs[0], mx.inputs[1]); nt.links.new(tr.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], nt.nodes["Material Output"].inputs["Surface"])      # the ground fades into the sky
    if CLIPS[name][2].get("trunk"): import sifaka_moves as V; SP.TRUNK.update(p=np.array([0, V.TRUNK_Y, 30.0]), d=np.array([0, 0, 1.0]), r=V.TRUNK_R); bark = SP.add_trunk(); vz = CLIPS[name][2].get("speed", (0, 0, 0))[2] / FPS
    else: bark = None
    if bark: b2 = bark.copy(); sc.collection.objects.link(b2); b2.parent = bark; b2.location.z = 129.9
    sp = np.array(CLIPS[name][2].get("speed", (0, 0, 0)), float); go = np.hypot(*sp[:2]) * N / FPS
    if go: ck.inputs["Scale"].default_value = 2 * max(1, round(go / 40)) / go                             # a whole number of squares pass per loop, so the ground loops too
    ims = []; P = rig.pose.bones; width = dict(idle=dict(face=19).get(view, 74), leap=dict(side=250, follow=132, face=30).get(view, 132)).get(name, 24 if view == "face" else CLIPS[name][2].get("frame", (92, 0, 0, 0))[0])
    for tt in frames:
        t = tt % N if loop else tt; va.inputs[1].default_value = (*(sp[:2] * tt / FPS), 10)
        for n, Mb in ctrl[t].items(): P[n].matrix_basis = Mb
        for k, v in (("blink_l", props[t][0]), ("blink_r", props[t][0]), ("jaw_open", props[t][1])): rig[k] = float(v)
        if "preview_z" in CLIPS[name][2]: rig.location.z = CLIPS[name][2]["preview_z"](tt)
        if bark: bark.location.z = -vz * tt
        rig.update_tag(); SP.upd(); st = state(t % N if loop else t); ry_ = float(st["root"][1])
        tgt = (0, 8, 33) if name == "idle" else (0, -DIST / 2 + 14, 58) if (name, view) == ("leap", "side") else (0, ry_ + 10, 59) if name == "leap" else CLIPS[name][2].get("frame", (92, 0, -2, 30))[1:]
        if view == "face": tgt = np.array(P["head"].matrix @ rig.data.bones["head"].matrix_local.inverted() @ Vector((0, -2, 60.5))) if name != "idle" else (0, -2, 60)
        q = path + "_.png" if sheet else os.path.join(path, f"{tt:04d}.png"); SP.shoot(cam, CAMS[view], tgt, width, q)
        if sheet: im = Image.open(q).convert("RGB"); ImageDraw.Draw(im).text((6, 4), str(t), fill=(20, 20, 20)); ims.append(im)
    if sheet:
        c = {250: 4}.get(width, 6) if W > H else 8; sh = Image.new("RGB", (W * min(c, len(ims)), H * -(-len(ims) // c)))
        for i, im in enumerate(ims): sh.paste(im, (W * (i % c), H * (i // c)))
        sh.save(path); os.remove(path + "_.png")


def main(a):
    import sifaka_moves; CLIPS.update(sifaka_moves.CLIPS)
    if a[0] == "export": export(); return
    load(); name, fn, meta = CLIPS[a[1]]; state, N, loop = fn()
    if a[0] == "check": c, p, f = solve(state, N, loop); print(json.dumps(check(a[1], state, N, loop, c, f, meta.get("speed", (0, 0, 0))), indent=1, default=float))
    elif a[0] == "sheet": v = a[3] if len(a) > 3 else "side"; fr = range(*(int(x) for x in a[4:7])) if len(a) > 6 else range(0, N + 1, 3); pictures(a[1], a[2], v, fr, (440, 250) if (a[1], v) == ("leap", "side") else (250, 270) if a[1] in ("idle", "leap") else (320, 270), 4, False, True)
    elif a[0] == "frames": pictures(a[1], a[2], a[3], range(int(a[4]), int(a[5]), int(a[6])), tuple(int(x) for x in a[7].split("x")), int(a[8]), "--fur" in a, False)


if __name__ == "__main__":
    import make_sifaka_anims as M; M.main(sys.argv[1:])                                                   # run the imported copy, so sifaka_moves shares its skeleton
