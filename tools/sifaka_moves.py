"""More sifaka clips for make_sifaka_anims.py: all fours, sideways hops, climbing and the pieces of a jump.

Loops are authored in place: a planted hand or foot slides back at exactly the clip's ground speed, so the engine moves the
character at that speed and the contact stays still. Limbs follow one cycle each, shifted in time by the footfall pattern.
"""
import math
import numpy as np
import sifaka_geometry as S
import make_sifaka_anims as M
from make_sifaka_anims import A, FPS, G, BALL, ANKLE, HAND, STAND, KNUCKLE, curve, pulse, rx, ry, rz, ypr
sin = lambda x: math.sin(2 * math.pi * x)

# All fours, standing: hips above the feet, back gently arched, head level
QPEL, QP, QC, QH = A(0, 1.8, 21.6), 80, 103, 6
QHAND = A(5.6, -21.8, 1.3)                       # where the left knuckles rest
QTAIL = (-66, 5.0, 0)


def palm(k, pitch, turn=6, curl=None, e=(5, 20, -6)):
    """Hand planted on the ground at knuckle point k, the wrist raised by `pitch` degrees with the fingers flat."""
    R = rz(turn) @ rx(pitch); return dict(world=True, p=np.array(k, float) + R @ A(0, KNUCKLE, 0), y=R @ A(0, -1, 0), z=R @ A(0, 0, 1), e=np.array(e, float), c=pitch * .8 if curl is None else curl)


def sole(off, pitch, toe=None, grip=0.0, knee=(.40, -.90, .20)):
    return dict(plant=True, ball=BALL + np.array(off, float), pitch=pitch, toe=-pitch if toe is None else toe, grip=grip, knee=knee)


def within_reach(st, most=19.3):
    """Pull hands that are in the air back inside the arm's reach; planted hands are left alone."""
    D, X = M.torso(st); Dc = D["spine_05"]; c0 = M.REST["spine_05"][:3, 3]; sh = np.ravel(st["shrug"])
    for s, k in (("l", 1), ("r", -1)):
        h = st["hand_" + s]
        if not h.get("world") or "hand_" + s in st["contact"]: continue
        c, u = M.REST["clavicle_" + s][:3, 3], M.REST["upperarm_" + s][:3, 3]; a = sh[0 if k > 0 or len(sh) == 1 else 1]; o = (X["spine_05"] + Dc @ (c - c0) + Dc @ ry(-k * a) @ (u - c)) * A(k, 1, 1); d = h["p"] - o; n = np.linalg.norm(d); soft = most - 1.6
        if n > soft: st["hand_" + s] = dict(h, p=o + d / n * (soft + 1.6 * (1 - math.exp(-(n - soft) / 1.6))))
    return st


def quad(**kw):
    st = dict(root=A(0, 0, 0), pel=QPEL, pr=(QP, 0, 0), ch=(QC, 0, 0), hd=(QH, 0, 0), look=(0, 0), blink=0, jaw=.02, ear=(0, 0), nose=0, neck=(.66, .90), shrug=(0, 0), tail=QTAIL, contact=("foot_l", "foot_r", "hand_l", "hand_r"))
    for s in "lr": st["hand_" + s] = palm(QHAND, 12); st["foot_" + s] = sole((0, 0, 0), 0)
    st.update(kw); return st


def idle_quad():
    N = 180; w = lambda t, n, ph=0: sin(n * t / N + ph)
    yaw = curve({0: 0, 20: 0, 29: 34, 66: 38, 76: 6, 104: 2, 113: -30, 146: -33, 158: 0}, N); pit = curve({0: 0, 20: 3, 30: -6, 66: -5, 78: 22, 100: 24, 108: 6, 116: -8, 146: -7, 160: 0}, N); eye = curve({0: 0, 17: 0, 21: 16, 30: 4, 66: 2, 70: -14, 78: 0, 104: 0, 107: -16, 115: -3, 146: 0, 150: 14, 160: 0}, N)

    def state(t):
        b = w(t, 4); x = 1.0 * w(t, 1, .1); y = float(yaw(t)[0]); p = float(pit(t)[0]); sn = sum(pulse(t, a, 2, 0, 3) for a in (82, 88, 94))
        st = quad(pel=QPEL + A(x, .3 * w(t, 2, .2), .15 * b), pr=(QP + .5 * b, .06 * y, 1.2 * x), ch=(QC - .9 * b + .12 * p, .16 * y, -.8 * x), hd=(QH + p - 1.2 * sn, y, -.10 * y), look=(float(eye(t)[0]), -.2 * p), blink=max(pulse(t, a, 2, 1, 3.5) for a in (22, 74, 108, 152)), nose=5 * sn,
                  ear=(22 * pulse(t, 50, 1.5, 0, 3), 22 * (pulse(t, 128, 1.5, 0, 2.5) + .7 * pulse(t, 133, 1.5, 0, 3))), tail=(QTAIL[0] + 4 * w(t, 1, .3), QTAIL[1] + .8 * w(t, 1, .5), 10 * w(t, 2, .1) + 5 * w(t, 1)), shrug=(1.2 * b, 1.2 * b))
        return st
    return state, N, True


class Limb:
    """One limb's cycle. u = 0 at touch-down; planted until `duty`; then swings forward to land again."""
    def __init__(self, off, duty, speed, N, lift, pitch, mid=0.0):
        self.off, self.duty, self.N = off, duty, N; self.L = speed * N / FPS * duty; self.mid = mid; self.pitch = curve(pitch, 1.0); self.h = lift
        self.vs = self.L / duty * (1 - duty)                                                          # stance speed measured in swing time

    def at(self, t):
        u = (t / self.N - self.off) % 1.0; L = self.L
        if u <= self.duty: return dict(y=self.mid - L / 2 + L * u / self.duty, z=0.0, pitch=float(self.pitch(u)[0]), on=True, u=u, q=0, reach=1 - 2 * u / self.duty)
        q = (u - self.duty) / (1 - self.duty); h00, h10, h01, h11 = 2 * q ** 3 - 3 * q ** 2 + 1, q ** 3 - 2 * q ** 2 + q, -2 * q ** 3 + 3 * q ** 2, q ** 3 - q ** 2
        y = h00 * L / 2 + h10 * self.vs * .55 - h01 * L / 2 + h11 * self.vs * .55; z = self.h * math.sin(math.pi * q ** .80) ** .95
        return dict(y=self.mid + y, z=z, pitch=float(self.pitch(u)[0]), on=False, u=u, q=q, reach=-math.cos(math.pi * q))


def gait(N, speed, duty_f, duty_h, offs, lift_f, lift_h, body, fpitch, hpitch, mid_f=0, mid_h=0, width=(0, 0), knee=(.40, -.90, .20), elbow=5):
    """offs: touch-down times of (hind left, hind right, fore left, fore right) as fractions of the cycle."""
    H = {s: Limb(o, duty_h, speed, N, lift_h, hpitch, mid_h) for s, o in zip("lr", offs[:2])}; F = {s: Limb(o, duty_f, speed, N, lift_f, fpitch, mid_f) for s, o in zip("lr", offs[2:])}

    def state(t):
        st = quad(**body(t / N)); on = []; sh = []
        for s in "lr":
            h, f = H[s].at(t), F[s].at(t); st["foot_" + s] = sole((width[1], h["y"], h["z"]), h["pitch"], toe=-h["pitch"] * (1 - .65 * float(S.sst(0, .4, np.array(h["q"])))), grip=0 if h["on"] else -14 * math.sin(math.pi * (h["u"] - duty_h) / (1 - duty_h)), knee=knee)
            q = f["q"]; c = .8 * f["pitch"] * (1 - float(S.sst(.05, .75, np.array(q)))) - 7 * float(S.sst(.25, .7, np.array(q))) * (1 - float(S.sst(.75, 1, np.array(q)))) if q else None
            st["hand_" + s] = palm(QHAND + A(width[0], f["y"], f["z"]), f["pitch"], curl=c, e=(elbow, 20, -6)); sh.append(13 * f["reach"]); on += ["foot_" + s] * h["on"] + ["hand_" + s] * f["on"]
        st["shrug"] = tuple(np.array(sh) + np.ravel(st["shrug"])[0]); st["contact"] = tuple(on); return within_reach(st)
    return state, N, True


WALK, RUN = 36.0, 190.0


def walk():
    N = 28

    def body(p):
        return dict(pel=QPEL + A(1.1 * sin(p + .02), 0, -.3 + .75 * sin(2 * p + .10)), pr=(QP + 1.2 * sin(2 * p + .3), 5.0 * sin(p - .16), 4.6 * sin(p + .10)), ch=(QC + 1.6 * sin(2 * p + .62), -5.5 * sin(p - .10), -3.2 * sin(p + .28)),
                    hd=(QH + 2 + 1.4 * sin(2 * p + .1), -1.5 * sin(p), 0), blink=pulse(p * N, 10, 2, 1, 3), tail=(QTAIL[0] + 5 + 2.5 * sin(2 * p + .2), 5.5, 13 * sin(p + .1)), look=(0, -2))
    return gait(N, WALK, .62, .64, (0, .5, .72, .22), 3.6, 3.0, body, {0: 6, .12: 8, .40: 16, .62: 52, .72: 58, .85: 18, .95: 4}, {0: -3, .06: 0, .34: 2, .52: 20, .64: 46, .72: 52, .86: 12, .95: -3}, mid_f=.8, mid_h=2.6)


def run():
    """Bounding gallop: the back bunches as the hind feet reach under, then opens as they drive all the way back."""
    N = 14
    z = curve({0: .2, .13: -2.4, .28: -.4, .44: 1.9, .56: -.2, .70: -1.0, .86: 2.0}, 1.0); a = curve({0: -1, .16: -5, .34: -8, .50: 1, .66: 7, .84: 6}, 1.0); fl = curve({0: 1, .12: .75, .38: -1, .52: -.85, .74: .55, .88: 1}, 1.0)

    def body(p):
        p = p % 1; f = float(fl(p)[0]); q = float(a(p)[0])
        return dict(pel=QPEL + A(0, -1.6 * f, float(z(p)[0])), pr=(QP + 2 - 17 * f + .5 * q, 0, 2 * sin(p)), ch=(QC - 4 + 16 * f + q, 0, -2 * sin(p)), hd=(QH + 2 + 3 * f, 0, 0), shrug=(-3 * f,) * 2,
                    tail=(QTAIL[0] + 26 + 13 * sin(p + .12), 1.6 + 2.0 * sin(p - .10), 3 * sin(p)), ear=(18 + 4 * sin(p), 18 + 4 * sin(p)), look=(0, -2))
    return gait(N, RUN, .19, .30, (0, .09, .50, .60), 4.6, 6.0, body, {0: 4, .10: 16, .19: 56, .32: 66, .68: 26, .90: 4}, {0: 6, .08: 6, .18: 28, .30: 64, .42: 72, .72: 20, .90: 2}, mid_f=2.6, mid_h=6.5, width=(-2.2, 2.0), knee=(.44, -.88, .25), elbow=2)


# ---------------------------------------------------------------------------
# Standing <-> all fours
# ---------------------------------------------------------------------------
def to_world(st):
    """Rewrite hands that hang from the chest as world placements, so they can travel to the ground."""
    D, X = M.torso(st); Dc = D["spine_05"]; c0 = M.REST["spine_05"][:3, 3]; out = dict(st); sh = np.ravel(st["shrug"])
    for s, k in (("l", 1), ("r", -1)):
        h = st["hand_" + s]
        if h.get("world"): continue
        m = A(k, 1, 1); f = lambda p: X["spine_05"] + Dc @ (np.array(p) * m - c0); cl = f(M.REST["clavicle_l"][:3, 3])
        out["hand_" + s] = dict(world=True, p=f(h["p"]) * m, y=(Dc @ (np.array(h["y"]) * m)) * m, z=(Dc @ (np.array(h["z"]) * m)) * m, e=(f(h["e"]) - cl) * m, c=float(np.ravel(h["c"])[0]))
    return out


def mix(a, b, w):
    return {k: (a[k] if w < .5 else b[k]) if isinstance(a[k], bool) else np.ravel(np.array(a[k], float)) * (1 - w) + np.ravel(np.array(b[k], float)) * w for k in a if k in b}


def blend(a, b, w):
    """State between a and b; w is a number, or a dict of numbers by key with a default under None."""
    g = lambda k: w.get(k, w[None]) if isinstance(w, dict) else w; out = {}
    a, b = to_world(a), to_world(b); a.setdefault("neck", (.36, .72)); b.setdefault("neck", (.36, .72))
    for s in "lr":
        for q in (a, b): q["foot_" + s] = dict(dict(knee=(.34, -.90, .28)), **q["foot_" + s]); q["foot_" + s]["ball"] = np.array(q["foot_" + s].get("ball", BALL), float)
    for k in b:
        if k == "contact": out[k] = b[k]
        elif isinstance(b[k], dict): out[k] = mix(a[k], b[k], g(k))
        elif k in ("blink", "jaw", "nose"): out[k] = float(a[k]) * (1 - g(k)) + float(b[k]) * g(k)
        else: x, y = np.ravel(np.array(a[k], float)), np.ravel(np.array(b[k], float)); n = max(len(x), len(y)); x, y = (np.resize(v, n) for v in (x, y)); out[k] = x * (1 - g(k)) + y * g(k)
    return out


def drop():
    """Standing to all fours: sink, reach forward, catch the weight on one hand and then the other."""
    N = 26; a, b = M.idle()[0](0), idle_quad()[0](0); wb = curve({0: 0, 3: -.03, 11: .60, 15: 1.05, 20: 1.02, N: 1}); wp = curve({0: 0, 2: 0, 10: .78, 15: 1.06, N: 1}); wh = curve({0: 0, 6: .25, 16: 1.15, 21: .97, N: 1}); wt = curve({0: 0, N: 1})
    hw = {"l": curve({0: 0, 2: 0, 15: 1}), "r": curve({0: 0, 3: 0, 16: 1})}; hit = {"l": 15, "r": 16}

    def state(t):
        st = blend(a, b, {None: float(wb(t)[0]), "pel": float(wp(t)[0]), "hd": float(wh(t)[0]), "tail": float(wt(t)[0]), "hand_l": float(hw["l"](t)[0]), "hand_r": float(hw["r"](t)[0]), "neck": float(wt(t)[0])})
        st["pel"] = st["pel"] + A(0, -.5 * pulse(t, 10, 4, 1, 8), -1.5 * pulse(t, 10, 5, 0, 8))
        for s in "lr": q = float(np.clip(t / hit[s], 0, 1)); st["hand_" + s]["p"] = st["hand_" + s]["p"] + A(2.4, -4.5, 1.6) * math.sin(math.pi * q) ** 1.3; st["hand_" + s]["c"] = st["hand_" + s]["c"] + 16 * math.sin(math.pi * q)
        st["blink"] = pulse(t, 11, 2, 2, 4); st["contact"] = ("foot_l", "foot_r") + tuple("hand_" + s for s in "lr" if t >= hit[s]); return within_reach(st)
    return state, N, False


def rise():
    """All fours to standing: push off the hands, swing the chest up, settle."""
    N = 26; a, b = idle_quad()[0](0), M.idle()[0](0); wb = curve({0: 0, 4: -.04, 6: 0, 10: .32, 17: 1.04, 21: 1.02, N: 1}); wp = curve({0: 0, 4: -.10, 10: .35, 18: 1.08, N: 1}); wh = curve({0: 0, 5: .10, 12: .8, 18: 1.05, N: 1}); wt = curve({0: 0, N: 1})
    off = {"l": 5, "r": 6}; hw = {s: curve({off[s]: 0, off[s] + 2: .06, off[s] + 8: .66, off[s] + 14: 1.0}) for s in "lr"}

    def state(t):
        st = blend(a, b, {None: float(wb(t)[0]), "pel": float(wp(t)[0]), "hd": float(wh(t)[0]), "tail": float(wt(t)[0]), "hand_l": float(hw["l"](t)[0]), "hand_r": float(hw["r"](t)[0]), "neck": float(wt(t)[0])})
        for s in "lr":
            q = float(np.clip((t - off[s]) / 13, 0, 1)); st["hand_" + s]["p"] = st["hand_" + s]["p"] + A(1.6, -4.0, 1.5) * math.sin(math.pi * q) ** 1.2; st["hand_" + s]["c"] = st["hand_" + s]["c"] - 10 * math.sin(math.pi * q)
        st["blink"] = pulse(t, 3, 2, 2, 4); st["contact"] = ("foot_l", "foot_r") + tuple("hand_" + s for s in "lr" if t <= off[s]); return within_reach(st)
    return state, N, False


# ---------------------------------------------------------------------------
# Sideways hops on two legs: the sifaka's own way of crossing open ground
# ---------------------------------------------------------------------------
HOP = 120.0


def mirror(st):
    """The same pose seen in a mirror (left and right swapped)."""
    out = dict(st); f = lambda v: np.array(v, float) * A(1, -1, -1)
    for k in ("pr", "ch", "hd"): out[k] = f(st[k])
    out["pel"], out["root"] = (np.array(st[k], float) * A(-1, 1, 1) for k in ("pel", "root")); out["look"] = (-st["look"][0], st["look"][1]); out["tail"] = (st["tail"][0], st["tail"][1], -st["tail"][2])
    for a, b in (("l", "r"), ("r", "l")): out["hand_" + a], out["foot_" + a] = st["hand_" + b], st["foot_" + b]
    for k in ("ear", "shrug"): v = np.ravel(st[k]); out[k] = tuple(v[::-1]) if len(v) > 1 else st[k]
    out["contact"] = tuple(c[:-1] + ("r" if c[-1] == "l" else "l") for c in st["contact"]); return out


def hop_left():
    """Travels to its own left: the right foot lands first and passes the weight to the left foot, which throws it into the next hop."""
    N = 22; T = N / FPS; up, dt = .44, .56 * T; vz = G * dt / 2; zt = 27.6                                # planted 0..up, then a true parabola
    k = [0, .13, .27, up]; from scipy.interpolate import CubicHermiteSpline as CH; g = CH(np.array(k) * T, [zt, 20.6, 21.0, zt], [-vz, -14, 34, vz]); v = HOP / FPS * N                       # distance of one cycle
    dR, dL = .33, .33; oR, oL = 0.0, .11                                                                # contact lengths and touch-downs

    def foot(u, d, home, side):
        """x offset outward for a foot planted for the first d of its cycle; between contacts it swings with the body."""
        if u <= d: x = v * (d / 2 - u); return x + home, 0.0, u / d, True                                   # the ground slides away to the right
        q = (u - d) / (1 - d); vs = v * (1 - d) * .30; a, b = -v * d / 2, v * d / 2
        x = (2 * q ** 3 - 3 * q ** 2 + 1) * a - (q ** 3 - 2 * q ** 2 + q) * vs + (3 * q ** 2 - 2 * q ** 3) * b - (q ** 3 - q ** 2) * vs; return x + home, None, q, False

    def state(t):
        p = (t / N) % 1.0; air = p > up; q = (p - up) / (1 - up) if air else 0.0; z = zt + vz * (p - up) * T - G * ((p - up) * T) ** 2 / 2 if air else float(g(p * T)); h = z - zt if air else 0.0
        st = dict(root=A(0, 0, 0), pel=A(0, 3.0, z), look=(16, -2), blink=0, jaw=.03, nose=0, neck=(.36, .72))
        roll = 9 * sin(p - .30); st["pr"] = (8 + 7 * math.cos(2 * math.pi * (p - .16)), 24, -1.2 * roll); st["ch"] = (11 + 11 * math.cos(2 * math.pi * (p - .22)), 34, -.3 * roll + 5 + 4 * math.cos(2 * math.pi * (p - .30))); st["hd"] = (3 + 2 * math.cos(2 * math.pi * (p - .2)), 62, 0)
        on = []
        for s, d, o, home in (("r", dR, oR, 6.0), ("l", dL, oL, 5.5)):
            sg = 1 if s == "l" else -1; x, z0, f, c = foot((p - o) % 1.0, d, 0, s); xo = home + sg * x + (0 if c else 5.4 * math.sin(math.pi * f))                                       # local x runs outward on both sides
            if c: pitch = 40 * float(S.sst(.62, 1.0, np.array(f))); zz = 0.0; on.append("foot_" + s)
            else: pitch = float(curve({0: 40, .18: 52, .55: 26, .85: 2, 1: 0})(f)[0]); zz = max(0.0, h * .88) + 3.0 * math.sin(math.pi * f) ** 1.2
            tw = float(S.sst(0, .4, np.array(f))) if not c else 0; st["foot_" + s] = dict(plant=True, ball=np.array([xo, BALL[1] + 1.5, BALL[2] + zz]), pitch=pitch, toe=-pitch * (1 - .7 * tw), grip=0 if c else -14 * math.sin(math.pi * f), knee=(.55, -.85, .2))
        wv = lambda a: math.cos(2 * math.pi * (p - a))                                                    # arms float up as the body drops
        for s, ph, lead in (("l", .02, 1), ("r", .10, 0)):
            e = wv(ph); st["hand_" + s] = dict(p=A(14.8 + 1.4 * lead + .8 * e, -7.6 - 1.2 * e, 57.6 + 6.2 * e), y=A(.42, -.58, .42 + .42 * e), z=A(.06, .62, .80), e=A(30, 11, 40 + 5 * e), c=-17 - 8 * wv(ph + .12), s=0)
        st.update(shrug=(15 + 7 * wv(.05), 15 + 7 * wv(.13)), tail=(12 + 5 * wv(.55), 2.4 + .5 * wv(.6), 5), ear=(8 + 5 * wv(.1),) * 2, contact=tuple(on)); return st
    return M.trail(state, N, True, .035), N, True


def hop_right():
    f, N, loop = hop_left(); return (lambda t: mirror(f(t))), N, loop


# ---------------------------------------------------------------------------
# On a trunk
# ---------------------------------------------------------------------------
TRUNK_Y, TRUNK_R, CLIMB = -14.6, 3.5, 30.0


def grab(z, ang, off, up, elbow, c):
    """Hand on the bark at height z; ang 0 faces the animal, positive goes round to the outside."""
    a = math.radians(ang); n = A(math.sin(a), math.cos(a), 0); t = A(math.cos(a), -math.sin(a), 0); return dict(world=True, p=A(0, TRUNK_Y, z) + n * (TRUNK_R + off), y=t + A(0, 0, up), z=n, e=np.array(elbow, float), c=c, thumb=(20, 32, 6))


def clasp(z, ang, off, up, grip, knee=(.92, -.10, .55)):
    a = math.radians(ang); n = A(math.sin(a), math.cos(a), 0); t = A(math.cos(a), -math.sin(a), 0); return dict(plant=True, ankle=A(0, TRUNK_Y, z) + n * (TRUNK_R + off), y=t + A(0, 0, up), z=n, pitch=0, toe=0, grip=grip, knee=knee)


def on_trunk(**kw):
    st = dict(root=A(0, 0, 0), pel=A(0, 3.6, 30.0), pr=(12, 0, 0), ch=(4, 0, 0), hd=(-4, 0, 0), look=(0, 0), blink=0, jaw=.02, ear=(0, 0), nose=0, neck=(.36, .72), shrug=(6, 6), tail=(14, 1.8, 0), contact=("foot_l", "foot_r", "hand_l", "hand_r")); st.update(kw); return st


def cling():
    N = 180; w = lambda t, n, ph=0: sin(n * t / N + ph); yaw = curve({0: 24, 24: 24, 33: 60, 72: 64, 84: 26, 104: 24, 115: -44, 150: -48, 163: 24}, N); pit = curve({0: -2, 33: -5, 72: -3, 84: 8, 104: 6, 114: -14, 150: -12, 164: -2}, N); eye = curve({0: 0, 21: 0, 25: 18, 34: 4, 72: 2, 76: -16, 86: 0, 105: 0, 108: -18, 116: -4, 150: 0, 154: 16, 164: 0}, N)

    def state(t):
        b = w(t, 4); y = float(yaw(t)[0]); lean = 8 * math.exp(-(y / 15) ** 2); p = float(pit(t)[0]) - .4 * lean                 # leans back while the nose swings past the bark
        return on_trunk(pel=A(.4 * w(t, 1, .1), 3.6, 30 + .25 * b), pr=(12 + .6 * b, .05 * y, 0), ch=(4 - 1.0 * b - lean, .14 * y, -.04 * y), hd=(-4 + p, y, -.06 * y), look=(float(eye(t)[0]), -.2 * p), blink=max(pulse(t, a, 2, 1, 3.5) for a in (26, 78, 108, 156)), ear=(22 * pulse(t, 52, 1.5, 0, 3), 22 * pulse(t, 132, 1.5, 0, 3)),
                        hand_l=grab(45, 82, 1.4, .30, (16, 9, -9), -42), hand_r=grab(57.5, 80, 1.4, .50, (20, 6, -7), -42), foot_l=clasp(23.5, 74, 2.9, .30, -56), foot_r=clasp(27.5, 74, 2.9, .30, -56), shrug=(2 + b, 14 + b), tail=(12 + 4 * w(t, 1, .2), 1.8 + .6 * w(t, 1, .4), 7 * w(t, 2, .1) + 4 * w(t, 1)))
    return state, N, True


def climb():
    """Hand over hand: opposite hand and foot move together, the body rises steadily and rocks toward the holding side."""
    N = 26; duty = .62; L = CLIMB * N / FPS * duty

    def hold(u, top):
        """Height of a hold, and how far it is off the bark (0..1)."""
        if u <= duty: return top - L * u / duty, 0.0, True
        q = (u - duty) / (1 - duty); vs = L / duty * (1 - duty) * .5; return top - L * (2 * q ** 3 - 3 * q ** 2 + 1) - vs * (q ** 3 - 2 * q ** 2 + q) - vs * (q ** 3 - q ** 2), math.sin(math.pi * q) ** 1.1, False

    def state(t):
        p = (t / N) % 1; st = on_trunk(pel=A(-.9 * sin(p + .14), 4.4 + .35 * sin(2 * p), 30 + 1.0 * sin(2 * p + .55)), pr=(13 + 1.5 * sin(2 * p + .1), 0, 7 * sin(p + .14)), ch=(1 + 1.5 * sin(2 * p + .3), 4 * sin(p + .2), -7.5 * sin(p + .16)), hd=(-16 + 1.5 * sin(2 * p), 26 + 3 * sin(p + .1), 0), look=(0, -12), blink=pulse(t, 12, 2, 1, 3),
                                  tail=(16 + 4 * sin(2 * p + .3), 2.0, 10 * sin(p)), ear=(4, 4)); on = []; sh = []
        for s, oh, of in (("l", 0.0, .56), ("r", .5, .06)):
            z, a, c = hold((p - oh) % 1, 60.0); st["hand_" + s] = grab(z, 80, 1.4 + 2.6 * a, .45 + .35 * a, (17, 7, -8), -42 + 44 * a); sh.append(6 + 1.1 * (z - 51.5)); on += ["hand_" + s] * c
            z, a, c = hold((p - of) % 1, 32.5); st["foot_" + s] = clasp(z, 74, 2.9 + 2.8 * a, .30 - .15 * a, -56 + 56 * a); on += ["foot_" + s] * c
        st["shrug"], st["contact"] = tuple(sh), tuple(on); return st
    return state, N, True


# ---------------------------------------------------------------------------
# The jump in three pieces, cut from the leap. The game moves the character; the body stays over the root.
# ---------------------------------------------------------------------------
def airborne(t, arms=36.0):
    """Leap pose with the hips held at a fixed place over the root."""
    st = dict(M.leap()[0](t)); p = np.array(st["pel"], float); q = A(0, STAND[1], 33.0); st["pel"] = q; hi = M.leap()[0](min(t, arms)); st["hand_l"], st["hand_r"] = hi["hand_l"], hi["hand_r"]; st["root"] = A(0, 0, 0); st["contact"] = ()
    for s in "lr": f = dict(st["foot_" + s]); f["ankle"] = (np.array(f["ankle"], float) if "ankle" in f else M.lift(f["ball"], f["pitch"])[0]) - p + q; f["plant"] = False; st["foot_" + s] = f
    return st


FALL = 39.6
def fall_pose(t, N): return airborne(FALL + .5 * sin(t / N))


def jump_start():
    N = 20; UPF = 11; src = curve({0: 1.5, 1: 6.2, 2: 8.2, 3: 10.4, 4: 12.8, 5: 15.2, 6: 17.5, 7.6: 20.5, UPF: M.UP}); lp = M.leap()[0]; fly = curve({UPF: M.UP + .01, UPF + 1: M.UP + 1.1, UPF + 3: M.UP + 3.9, N: FALL}); drift = curve({UPF: 1, N: 0}); a0 = np.array(lp(M.UP)["pel"], float) - A(0, STAND[1], 33.0)

    def state(t):
        if t <= UPF: st = dict(lp(float(src(t)[0]))); st["root"] = A(0, 0, 0); return st
        st = airborne(float(fly(t)[0])); d = a0 * float(drift(t)[0]); st["pel"] = st["pel"] + d
        for s in "lr": st["foot_" + s] = dict(st["foot_" + s], ankle=st["foot_" + s]["ankle"] + d)
        return st
    return state, N, False


def jump_fall():
    N = 24
    def state(t):
        st = fall_pose(t, N); st["tail"] = (float(st["tail"][0]) + 6 * sin(t / N + .2), float(st["tail"][1]), 5 * sin(t / N)); st["blink"] = 0
        for s, ph in (("l", 0), ("r", .3)): h = dict(st["hand_" + s]); h["p"] = h["p"] + A(.5, -.5, 1.1) * sin(2 * t / N + ph); st["hand_" + s] = h
        return st
    return state, N, True


def jump_land():
    N = M.LEAP_N - M.DOWN; lp = M.leap()[0]
    def state(t):
        st = dict(lp(M.DOWN + t)); st["root"] = A(0, 0, 0); st["pel"] = np.array(st["pel"], float) + A(0, M.DIST, 0); st["blink"] = .85 * pulse(t, 1, 2, 2, 4)
        for s in "lr": f = dict(st["foot_" + s]); f["ball"] = np.array(f["ball"], float) + A(0, M.DIST, 0); st["foot_" + s] = f
        return st
    return state, N, False


hop = lambda k: max(0.0, 300 * k / FPS - G * (k / FPS) ** 2 / 2)                       # height the game would add, for previews only
fr = lambda w, y=-2, z=30, x=0: dict(frame=(w, x, y, z))
CLIPS = dict(quad=("AN_Sifaka_Quad_Idle", idle_quad, {}), walk=("AN_Sifaka_Quad_Walk", walk, dict(speed=(0, -WALK, 0))), run=("AN_Sifaka_Quad_Run", run, dict(speed=(0, -RUN, 0), **fr(105))),
             drop=("AN_Sifaka_Stand_To_Quad", drop, fr(96, 2, 34)), rise=("AN_Sifaka_Quad_To_Stand", rise, fr(96, 2, 34)),
             hopl=("AN_Sifaka_Hop_Left", hop_left, dict(speed=(HOP, 0, 0), **fr(118, 0, 44))), hopr=("AN_Sifaka_Hop_Right", hop_right, dict(speed=(-HOP, 0, 0), **fr(118, 0, 44))),
             cling=("AN_Sifaka_Climb_Idle", cling, dict(trunk=True, **fr(96, 0, 40))), climb=("AN_Sifaka_Climb_Up", climb, dict(speed=(0, 0, CLIMB), trunk=True, **fr(96, 0, 40))),
             jstart=("AN_Sifaka_Jump_Start", jump_start, dict(preview_z=lambda t: hop(t - 11), **fr(150, 0, 62))), jfall=("AN_Sifaka_Jump_Fall", jump_fall, dict(preview_z=lambda t: hop(9 + t), **fr(150, 0, 62))), jland=("AN_Sifaka_Jump_Land", jump_land, fr(150, 0, 62)))
