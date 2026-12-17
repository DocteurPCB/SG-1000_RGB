#!/usr/bin/env python3
"""Generateur KiCad 7 (.kicad_sch) du schema 'SUB P.C.B. CIRCUIT for RGB'.
Coordonnees en 'px' (1 px = 0.254 mm, grille 5 px = 1.27 mm), calquees sur l'image originale."""
import uuid, sys, os, json

OUT = sys.argv[1] if len(sys.argv) > 1 else "sg1000_rgb.kicad_sch"
PROJ = os.path.splitext(os.path.basename(OUT))[0]
MM = 0.254
OX, OY = 15, 32   # marge dans le cadre A3
ROOT = str(uuid.uuid4())

def U(): return str(uuid.uuid4())
DNP = {"C1", "C3", "C5", "C15"}   # non montes sur la carte d'origine (SC-3000)
def mm(v): return round(v * MM, 4)
def mx(v): return mm(v + OX)
def my(v): return mm(v + OY)
def f(v):
    s = ("%.4f" % v).rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s

# ---------------------------------------------------------------- symboles
# offsets des pins en px, ecran (y vers le bas), rotation 0
PINS = {
    "R":    {"1": (0, -15), "2": (0, 15)},
    "RV":   {"1": (0, -15), "2": (0, 15)},
    "C":    {"1": (0, -15), "2": (0, 15)},
    "CP":   {"1": (0, -15), "2": (0, 15)},
    "L":    {"1": (0, -15), "2": (0, 15)},
    "POT":  {"1": (0, -15), "2": (15, 0), "3": (0, 15)},
    "D":    {"1": (-15, 0), "2": (15, 0)},
    "DZ":   {"1": (-15, 0), "2": (15, 0)},
    "NPN":  {"1": (-20, 0), "2": (10, -20), "3": (10, 20)},
    "PNP":  {"1": (-20, 0), "3": (10, -20), "2": (10, 20)},
    "PAD":  {"1": (-10, 0)},
    "GND":  {"1": (0, 0)},
    "FLAG": {"1": (0, 0)},
    "TL497": {},
    "MDIN": {"SH": (0, 70)},
}
for n in range(1, 10):
    PINS["MDIN"][str(n)] = (-40, -50 + 10 * (n - 1))
for n in range(1, 8):
    PINS["TL497"][str(n)] = (-120 + 40 * (n - 1), 70)
for i, n in enumerate([14, 13, 12, 11, 10, 9, 8]):
    PINS["TL497"][str(n)] = (-120 + 40 * i, -70)

def rot(p, a):
    x, y = p
    a %= 360
    if a == 0: return (x, y)
    if a == 90: return (y, -x)
    if a == 180: return (-x, -y)
    if a == 270: return (-y, x)
    raise ValueError(a)

ST = '(stroke (width 0.254) (type default)) (fill (type none))'
STF = '(stroke (width 0.254) (type default)) (fill (type outline))'
FNT = '(effects (font (size 1.27 1.27)))'
FNTH = '(effects (font (size 1.27 1.27)) hide)'

def poly(pts, fill=False):
    return "(polyline (pts %s) %s)" % (" ".join("(xy %s %s)" % (f(x), f(y)) for x, y in pts), STF if fill else ST)

def pin(num, x, y, ang, length, name="~", typ="passive", hide=False):
    return ('(pin %s line (at %s %s %d) (length %s)%s (name "%s" %s) (number "%s" %s))'
            % (typ, f(x), f(y), ang, f(length), " hide" if hide else "", name, FNT, num, FNT))

def libsym(name, body, pins, ref="X", val="", power=False, show_pin_names=False, show_pin_numbers=False, name_offset=0):
    h = '(symbol "SG:%s"%s' % (name, " (power)" if power else "")
    if not show_pin_numbers: h += " (pin_numbers hide)"
    h += " (pin_names (offset %s)%s)" % (f(name_offset), "" if show_pin_names else " hide")
    h += " (in_bom %s) (on_board %s)" % (("no", "no") if power else ("yes", "yes"))
    h += '\n  (property "Reference" "%s" (at 0 0 0) %s)' % (ref, FNTH if power else FNT)
    h += '\n  (property "Value" "%s" (at 0 0 0) %s)' % (val or name, FNTH if power else FNT)
    h += '\n  (property "Footprint" "" (at 0 0 0) %s)' % FNTH
    h += '\n  (property "Datasheet" "" (at 0 0 0) %s)' % FNTH
    h += '\n  (symbol "%s_0_1" %s)' % (name, " ".join(body))
    h += '\n  (symbol "%s_1_1" %s))' % (name, " ".join(pins))
    return h

def zig(y0=2.54, y1=-2.54, w=1.016, n=6):
    pts = [(0, y0)]
    step = (y1 - y0) / n
    for i in range(n):
        pts.append(((w if i % 2 == 0 else -w), y0 + step * (i + 0.5)))
    pts.append((0, y1))
    return pts

def build_lib():
    L = []
    rp = [pin("1", 0, 3.81, 270, 1.27), pin("2", 0, -3.81, 90, 1.27)]
    L.append(libsym("R", [poly(zig())], rp, "R"))
    L.append(libsym("RV", [poly(zig()), poly([(-2.032, -2.286), (2.032, 2.286)]),
                           poly([(2.032, 2.286), (1.016, 2.032), (1.651, 1.27), (2.032, 2.286)], True)], rp, "VR"))
    cb = [poly([(-2.032, 0.508), (2.032, 0.508)]), poly([(-2.032, -0.508), (2.032, -0.508)])]
    cpn = [pin("1", 0, 3.81, 270, 3.302), pin("2", 0, -3.81, 90, 3.302)]
    L.append(libsym("C", cb, cpn, "C"))
    cpb = [poly([(-2.032, 0.508), (2.032, 0.508)]),
           "(rectangle (start -2.032 -0.508) (end 2.032 -1.016) %s)" % STF,
           poly([(-1.778, 1.524), (-0.762, 1.524)]), poly([(-1.27, 2.032), (-1.27, 1.016)])]
    L.append(libsym("CP", cpb, [pin("1", 0, 3.81, 270, 3.302), pin("2", 0, -3.81, 90, 2.794)], "C"))
    arcs = []
    for i in range(4):
        y0 = 2.54 - 1.27 * i
        arcs.append("(arc (start 0 %s) (mid 0.635 %s) (end 0 %s) %s)" % (f(y0), f(y0 - 0.635), f(y0 - 1.27), ST))
    L.append(libsym("L", arcs, rp, "L"))
    L.append(libsym("POT", [poly(zig()), poly([(2.54, 0), (1.27, 0)]),
                            poly([(1.27, 0), (1.905, 0.381), (1.905, -0.381), (1.27, 0)], True)],
                    rp[:1] + [pin("2", 3.81, 0, 180, 1.27), pin("3", 0, -3.81, 90, 1.27)], "VR"))
    tri = poly([(1.27, 1.27), (1.27, -1.27), (-1.27, 0), (1.27, 1.27)], True)
    dpn = [pin("1", -3.81, 0, 0, 2.54), pin("2", 3.81, 0, 180, 2.54)]
    L.append(libsym("D", [tri, poly([(-1.27, 1.27), (-1.27, -1.27)]), poly([(-2.54, 0), (2.54, 0)])], dpn, "D"))
    L.append(libsym("DZ", [tri, poly([(-0.762, -1.27), (-1.27, -1.27), (-1.27, 1.27), (-1.778, 1.27)]),
                           poly([(-2.54, 0), (2.54, 0)])], dpn, "D"))
    qb = [poly([(-1.27, 1.905), (-1.27, -1.905)]), poly([(-1.27, 0.635), (2.54, 2.54)]),
          poly([(-1.27, -0.635), (2.54, -2.54)])]
    npn_arrow = poly([(2.286, -2.413), (1.593, -1.564), (1.191, -2.368), (2.286, -2.413)], True)
    pnp_arrow = poly([(-0.318, 1.111), (0.377, 1.961), (0.779, 1.157), (-0.318, 1.111)], True)
    L.append(libsym("NPN", qb + [npn_arrow],
                    [pin("1", -5.08, 0, 0, 3.81, "B"), pin("3", 2.54, 5.08, 270, 2.54, "C"), pin("2", 2.54, -5.08, 90, 2.54, "E")], "TR"))
    L.append(libsym("PNP", qb + [pnp_arrow],
                    [pin("1", -5.08, 0, 0, 3.81, "B"), pin("2", 2.54, 5.08, 270, 2.54, "E"), pin("3", 2.54, -5.08, 90, 2.54, "C")], "TR"))
    L.append(libsym("PAD", ["(rectangle (start -1.27 1.27) (end 1.27 -1.27) %s)" % ST],
                    [pin("1", -2.54, 0, 0, 1.27)], "J"))
    L.append(libsym("GND", [poly([(0, 0), (0, -1.27)]), poly([(-1.905, -1.27), (1.905, -1.27)]),
                            poly([(-1.651, -2.286), (-0.889, -1.27)]), poly([(-0.381, -2.286), (0.381, -1.27)]),
                            poly([(0.889, -2.286), (1.651, -1.27)])],
                    [pin("1", 0, 0, 270, 0, "GND", "power_in", True)], "#PWR", "GND", power=True))
    L.append(libsym("FLAG", [poly([(0, 0), (0, 1.27), (-1.016, 1.905), (0, 2.54), (1.016, 1.905), (0, 1.27)])],
                    [pin("1", 0, 0, 90, 0, "pwr", "power_out")], "#FLG", "PWR_FLAG", power=True))
    tp = []
    for n, (px, py) in PINS["TL497"].items():
        x, y = mm(px), -mm(py)
        tp.append(pin(n, x, y, 90 if y < 0 else 270, 2.54, name=n))
    L.append(libsym("TL497", ["(rectangle (start -34.29 15.24) (end 34.29 -15.24) %s)" % ST], tp,
                    "IC", show_pin_names=True, name_offset=0.762))
    mp = [pin("SH", 0, -mm(70), 90, 2.54, name="SH")]
    for n in range(1, 10):
        mp.append(pin(str(n), -mm(40), mm(50 - 10 * (n - 1)), 0, 2.54, name=MDIN_NAMES[n]))
    L.append(libsym("MDIN", ["(rectangle (start -7.62 15.24) (end 5.08 -15.24) %s)" % ST], mp,
                    "J", show_pin_names=True, show_pin_numbers=True, name_offset=0.762))
    return "\n".join(L)

MDIN_NAMES = {1: "B", 2: "+5V", 3: "G", 4: "CVBS", 5: "CSYNC", 6: "AUD", 7: "R", 8: "AUD_L", 9: "AUD_R"}

# ---------------------------------------------------------------- schema
comps = {}      # ref -> dict
wires = []      # [(p1,p2)]
labels = []     # global labels
texts = []
ncs = []
pwr_n = [0]

def C(ref, sym, x, y, r=0, val="", show_val=True, show_ref=True, side=None, lab=None):
    comps[ref] = dict(ref=ref, sym=sym, x=x, y=y, r=r, val=val or ref, sv=show_val, sr=show_ref, side=side, lab=lab)
    return ref

def G(x, y):   # symbole GND
    pwr_n[0] += 1
    C("#PWR%03d" % pwr_n[0], "GND", x, y, 0, "GND", False, False)

def P(tok):
    if isinstance(tok, tuple): return tok
    ref, num = tok.rsplit(".", 1)
    c = comps[ref]
    dx, dy = rot(PINS[c["sym"]][num], c["r"])
    return (c["x"] + dx, c["y"] + dy)

def W(*pts):
    pts = [P(p) for p in pts]
    for a, b in zip(pts, pts[1:]):
        if a == b: continue
        assert a[0] == b[0] or a[1] == b[1], ("fil non orthogonal", a, b)
        wires.append((a, b))

def T(s, x, y, size=1.27, bold=False):
    texts.append((s, x, y, size, bold))

# ======================= canaux R et B (meme topologie) ===================
def channel(dy, m, rail_x0):
    def y(v): return v + dy
    C(m["Rbias"], "R", 265, y(145), 90, "10K")
    C(m["Rin"], "R", 265, y(205), 90, "3.9K")
    C(m["Ry"], "R", 265, y(245), 90, "3.9K")
    C(m["Rpd"], "R", 125, y(230), 0, "470")
    C(m["Cdec"], "C", 265, y(50), 0, "0.1")
    C(m["Rc1"], "R", 350, y(50), 0, "2.7K")
    C(m["Q1"], "NPN", 340, y(145), 0, "2SC945", False)
    C(m["D"], "D", 350, y(180), 90, "1SSA136", False)
    C(m["Re1"], "R", 350, y(225), 0, "330")
    C(m["VRe"], "RV", 350, y(255), 0, "500")   # 470 dans l'original ; 500 en 3314J (470 introuvable)
    C(m["Ce"], "C", 385, y(225), 0, "100P")
    C(m["Rc2"], "R", 475, y(50), 0, "1K")
    C(m["Q2"], "NPN", 465, y(120), 0, "2SC945", False)
    C(m["Re2"], "R", 475, y(180), 0, "820Ω")
    C(m["Rc3"], "R", 600, y(50), 0, "10K")
    C(m["Q3"], "NPN", 590, y(95), 0, "2SC945", False)
    C(m["Q4"], "PNP", 720, y(70), 0, "2SA733", False)
    C(m["Cz"], "C", 665, y(150), 90, "0.1")
    C(m["Dz"], "DZ", 665, y(185), 0, "RD6.2")
    C(m["Rs"], "R", 820, y(100), 90, "68")
    C(m["Rl"], "R", 775, y(135), 0, "1K")
    labels.append((m["out"], 870, y(100), 0, "output"))
    C(m["Jin"], "PAD", 60, y(205), 180, m["in"], side="L")
    G(265, y(65)); G(350, y(270)); G(385, y(240)); G(475, y(195)); G(775, y(150)); G(125, y(245))
    # rail
    W((rail_x0, y(20)), (750, y(20)))
    for xx, p in ((265, m["Cdec"] + ".1"), (350, m["Rc1"] + ".1"), (475, m["Rc2"] + ".1"),
                  (600, m["Rc3"] + ".1"), (730, m["Q4"] + ".3")):
        W((xx, y(20)), p)
    W(m["Rc1"] + ".2", (350, y(120)), m["Q1"] + ".2"); W((350, y(120)), m["Q2"] + ".1")
    W(m["Rc2"] + ".2", (475, y(95)), m["Q2"] + ".2"); W((475, y(95)), m["Q3"] + ".1")
    W(m["Rc3"] + ".2", (600, y(70)), m["Q3"] + ".2"); W((600, y(70)), m["Q4"] + ".1")
    W(m["Q2"] + ".3", m["Re2"] + ".1")
    W(m["Q3"] + ".3", (600, y(150)), m["Cz"] + ".1"); W((600, y(150)), (600, y(185)), m["Dz"] + ".1")
    W(m["Q4"] + ".2", (730, y(100)), (730, y(150)), (730, y(185)), m["Dz"] + ".2"); W(m["Cz"] + ".2", (730, y(150)))
    W((730, y(100)), (775, y(100)), m["Rs"] + ".1"); W(m["Rs"] + ".2", (870, y(100))); W((775, y(100)), m["Rl"] + ".1")
    W(m["Rbias"] + ".2", (300, y(145)), m["Q1"] + ".1"); W((300, y(145)), (300, y(205)), (300, y(245)))
    W(m["Rin"] + ".2", (300, y(205))); W(m["Ry"] + ".2", (300, y(245)))
    W(m["D"] + ".1", (350, y(205)), m["Re1"] + ".1"); W((350, y(205)), (385, y(205)), m["Ce"] + ".1")
    W(m["Jin"] + ".1", (125, y(205)), (m["in_x"], y(205)), m["Rin"] + ".1"); W((125, y(205)), m["Rpd"] + ".1")
    W((175, y(245)), m["Ry"] + ".1")
    W((235, y(145)), m["Rbias"] + ".1")

R_MAP = dict(Rbias="R1", Rin="R2", Ry="R3", Rpd="R4", Cdec="C12", Rc1="R5", Q1="TR1", D="D1", Re1="R49",
             VRe="VR2", Ce="C1", Rc2="R6", Q2="TR2", Re2="R7", Rc3="R8", Q3="TR3", Q4="TR4", Cz="C2", Dz="D2",
             Rs="R9", Rl="R10", Jout="J4", Jin="J1", out="R", **{"in": "R-Y", "in_x": 215})
B_MAP = dict(Rbias="R11", Rin="R12", Ry="R13", Rpd="R14", Cdec="C13", Rc1="R15", Q1="TR5", D="D3", Re1="R16",
             VRe="VR3", Ce="C3", Rc2="R17", Q2="TR6", Re2="R18", Rc3="R19", Q3="TR7", Q4="TR8", Cz="C4", Dz="D4",
             Rs="R20", Rl="R21", Jout="J5", Jin="J2", out="B", **{"in": "B-Y", "in_x": 195})
channel(0, R_MAP, 125)
channel(300, B_MAP, 265)

# specifique canal R : R50 / VR1
C("R50", "R", 125, 90, 0, "2.7K")
C("VR1", "POT", 125, 145, 0, "10K")
G(125, 160)
W("R50.1", (125, 20))
W("R50.2", "VR1.1")
W("VR1.2", (235, 145))
W((235, 145), (235, 445))            # VR1 curseur -> R11

# ======================= canal G (matrice) ================================
C("C14", "C", 265, 650, 0, "0.1"); G(265, 665)
C("R24", "R", 350, 650, 0, "1.5K")
C("TR9", "NPN", 340, 715, 0, "2SC945", False)
C("D5", "D", 350, 750, 90, "1SSA136", False)
C("R25", "R", 350, 795, 0, "470"); G(350, 810)
C("C15", "C", 385, 795, 0, "(non monté)"); G(385, 810)
C("R22", "R", 265, 715, 90, "1.8K")
C("R23", "R", 265, 755, 90, "4.7K")
C("TR10", "NPN", 465, 690, 0, "2SC945", False)
C("R26", "R", 475, 750, 0, "1K"); G(475, 765)
C("R28", "R", 535, 720, 90, "5.6K", lab="above")
C("R27", "R", 535, 680, 90, "12K", lab="above")
C("R29", "R", 535, 760, 90, "1.8K", lab="below")
C("TR11", "NPN", 605, 720, 0, "2SC945", False)
C("R30", "R", 615, 650, 0, "2.7K")
C("D6", "D", 615, 755, 90, "1SSA136", False)
C("R31", "R", 615, 800, 0, "750Ω"); G(615, 815)
C("C5", "C", 650, 800, 0, "(non monté)"); G(650, 815)
C("TR12", "NPN", 705, 690, 0, "2SC945", False)
C("R32", "R", 715, 645, 0, "1K")
C("R33", "R", 715, 740, 0, "910Ω"); G(715, 755)
C("TR13", "NPN", 885, 705, 0, "2SC945", False)
C("R34", "R", 895, 650, 0, "10K")
C("TR14", "PNP", 980, 675, 0, "2SA733", False)
C("C6", "C", 940, 750, 90, "0.1")
C("D7", "DZ", 940, 785, 0, "RD6.2")
C("R35", "R", 1080, 715, 90, "68")
C("R36", "R", 1035, 750, 0, "1K"); G(1035, 765)
labels.append(("G", 1130, 715, 0, "output"))
G(530, 590)

W((265, 620), (990, 620), "TR14.3")                      # rail G
for xx, p in ((265, "C14.1"), (350, "R24.1"), (475, "TR10.2"), (615, "R30.1"), (715, "R32.1"), (895, "R34.1")):
    W((xx, 620), p)
W((215, 205), (215, 715), "R22.1")                       # R-Y -> R22
W((195, 505), (195, 755), "R23.1")                       # B-Y -> R23
W("R24.2", (350, 690), "TR9.2"); W((350, 690), "TR10.1")
W("R22.2", (300, 715), "TR9.1"); W((300, 715), (300, 755), "R23.2")
W("D5.1", (350, 775), "R25.1"); W((350, 775), (385, 775), "C15.1")
W("TR10.3", (475, 720), "R26.1"); W((475, 720), "R28.1")
W("R28.2", (565, 720), "TR11.1")
W("R27.2", (565, 680), (565, 720)); W("R29.2", (565, 760), (565, 720))
W("R27.1", (505, 680), (505, 580), (530, 580), (530, 590))
W("R30.2", (615, 690), "TR11.2"); W((615, 690), "TR12.1")
W("D6.1", (615, 780), "R31.1"); W((615, 780), (650, 780), "C5.1")
W("R32.2", (715, 665), "TR12.2"); W((715, 665), (810, 665), (810, 705), "TR13.1")
W("TR12.3", "R33.1")
W("R34.2", (895, 675), "TR13.2"); W((895, 675), "TR14.1")
W("TR13.3", (895, 750), "C6.1"); W((895, 750), (895, 785), "D7.1")
W("TR14.2", (990, 715), (990, 750), (990, 785), "D7.2"); W("C6.2", (990, 750))
W((990, 715), (1035, 715), "R35.1"); W("R35.2", (1130, 715)); W((1035, 715), "R36.1")

# ======================= entree Y + synchro ===============================
C("J3", "PAD", 60, 850, 180, "Y", side="L")
C("R37", "R", 125, 875, 0, "470"); G(125, 890)
C("C7", "CP", 265, 920, 270, "0.47µ/16V")
C("R38", "R", 300, 950, 0, "100K"); G(300, 965)
C("TR15", "PNP", 340, 920, 0, "2SA733", False)
C("R39", "R", 350, 980, 0, "3.3K"); G(350, 995)
C("TR16", "PNP", 475, 955, 0, "2SA733", False)
C("R40", "R", 485, 900, 0, "750")
C("R41", "R", 485, 1010, 0, "1K"); G(485, 1025)
labels.append(("SYNK", 540, 985, 0, "output"))
C("R42", "R", 750, 900, 0, "470")
C("R43", "R", 750, 955, 0, "100"); G(750, 970)
C("J7", "PAD", 830, 875, 0, "VSYNK", side="R")
C("J8", "PAD", 830, 930, 0, "HSYNK", side="R")

W("J3.1", (125, 850), (175, 850), (505, 850), (505, 760), "R29.1")
W((125, 850), "R37.1")
W((175, 245), (175, 920), "C7.2")                       # ligne verticale Y
W("C7.1", (300, 920), "TR15.1"); W((300, 920), "R38.1")
W("TR15.3", (350, 875), (485, 875), (750, 875), "J7.1")
W((485, 875), "R40.1"); W("R40.2", "TR16.3")
W("TR15.2", (350, 955), "R39.1"); W((350, 955), "TR16.1")
W("TR16.2", (485, 985), "R41.1"); W((485, 985), (540, 985))
W((750, 875), "R42.1"); W("R42.2", (750, 930), "R43.1"); W((750, 930), "J8.1")

# ligne verticale d'alimentation (+V) : rail haut -> rail B -> rail G -> VSYNK
W((750, 20), (750, 320)); W((750, 320), (750, 620)); W((750, 620), (750, 875))
W((750, 20), (1470, 20))                                # rail haut -> sortie regulateur

# ======================= connecteur mini-DIN 9 (brochage Mega Drive 2) =====
C("J13", "MDIN", 1350, 700, 0, "MiniDIN-9 (MD2)")
G(1350, 785)
W("J13.SH", (1350, 785))
for n, (kind, name) in {1: ("L", "B"), 2: ("P", "+5V"), 3: ("L", "G"), 4: ("P", "CVBS"), 5: ("L", "SYNK"),
                        6: ("L", "AUDIO"), 7: ("L", "R"), 8: ("L", "AUDIO"), 9: ("P", "AUDIO")}.items():
    yy = PINS["MDIN"][str(n)][1] + 700
    if n == 4: ncs.append(P("J13.4")); continue          # CVBS non utilise
    W("J13.%d" % n, (1270, yy))
    if kind == "L": labels.append((name, 1270, yy, 180, "input" if name != "AUDIO" else "passive"))
    else: C({2: "J14", 9: "J16"}[n], "PAD", 1260, yy, 180, name, side="L")
W((1290, 720), (1290, 730))                              # audio mono -> G et D

# 9V / GND (bas gauche)
C("J10", "PAD", 60, 1045, 180, "9V", side="L")
W("J10.1", (390, 1045)); labels.append(("9V", 390, 1045, 0, "output"))
W((110, 1075), (390, 1075)); labels.append(("GND", 390, 1075, 0, "output")); G(110, 1075)
C("#FLG01", "FLAG", 110, 1075, 0, "PWR_FLAG", False, False)

# ======================= alimentation TL497 ===============================
_m = (set(comps), len(wires), len(labels), len(texts), len(ncs))
W((1520, 20), (1520, 100))
C("IC1", "TL497", 1250, 300, 0, "TL497CN")
C("R44", "R", 1130, 100, 90, "2.2", lab="above")
C("R45", "R", 1130, 130, 90, "2.2", lab="below")
C("L1", "L", 1230, 100, 90, "220µH", lab="above")
C("L2", "L", 1230, 130, 90, "220µH", lab="below")
C("R48", "R", 1290, 160, 0, "33")
C("TR17", "PNP", 1360, 190, 0, "2SA934", False)
C("D8", "D", 1410, 100, 180, "1SSA136", False)
C("D9", "D", 1410, 130, 180, "1SSA136", False)
C("C10", "CP", 1485, 300, 0, "220µ/16V", lab="left")
C("C11", "CP", 1520, 300, 0, "220µ/16V")
C("R46", "R", 1130, 440, 0, "1.2K")
C("R47", "R", 1340, 410, 90, "11K", lab="below")
C("C9", "C", 1210, 440, 0, "270P")
C("C8", "C", 1050, 300, 0, "47P", lab="left")
G(1520, 470)
labels.append(("9V", 1005, 100, 180, "input"))

W((1005, 100), (1080, 100), "R44.1")
W("R44.2", (1170, 100), "L1.1")
W("L1.2", (1290, 100), (1370, 100), "D8.2")
W((1080, 100), (1080, 130), "R45.1")
W((1080, 130), (1080, 180), (1130, 180), "IC1.14")
W("R45.2", (1170, 130), "L2.1")
W((1170, 100), (1170, 130), "IC1.13")
W("L2.2", (1290, 130)); W((1290, 100), (1290, 130), "R48.1")
W("R48.2", (1290, 190), "IC1.10"); W((1290, 190), "TR17.1")
W((1370, 100), (1370, 130), "TR17.3"); W((1370, 130), "D9.2")
W("TR17.2", (1370, 220), "IC1.8"); W((1370, 220), (1430, 220), (1430, 470))
W("D8.1", (1450, 100), (1485, 100), (1520, 100)); W("D9.1", (1450, 130))
W((1450, 100), (1450, 130), (1450, 410), "R47.2")
W((1485, 100), "C10.1"); W("C10.2", (1485, 470))
W((1520, 100), "C11.1"); W("C11.2", (1520, 470))
W((1130, 470), (1520, 470))
for p, xx in (("IC1.2", 1170), ("IC1.4", 1250), ("IC1.5", 1290)):
    W(p, (xx, 470))
W("C9.2", (1210, 470)); W("IC1.3", "C9.1")
W("IC1.1", (1130, 410), "R46.1"); W("R46.2", (1130, 470))
W((1130, 410), "R47.1")
W((1130, 410), (1050, 410), "C8.2"); W("C8.1", (1050, 205), (1210, 205), "IC1.12")
for n in ("11", "9", "6", "7"):
    ncs.append(P("IC1." + n))
T("NC", 1243, 222); T("NC", 1323, 222)
RS = -50
for k in set(comps) - _m[0]: comps[k]["x"] += RS
wires[_m[1]:] = [((a[0] + RS, a[1]), (b[0] + RS, b[1])) for a, b in wires[_m[1]:]]
labels[_m[2]:] = [(n, x + RS, y, an, sh) for n, x, y, an, sh in labels[_m[2]:]]
texts[_m[3]:] = [(t, x + RS, y, sz, bo) for t, x, y, sz, bo in texts[_m[3]:]]
ncs[_m[4]:] = [(x + RS, y) for x, y in ncs[_m[4]:]]

# ======================= textes ===========================================
for k, (a, b) in enumerate((("TR1,2,3,5,6,7,9,10,11,12,13", "MMBT3904  (2SC945)"), ("TR4,8,14,15,16", "MMBT3906  (2SA733)"),
                             ("TR17", "SS8550  (2SA934)"), ("D1,3,5,6", "1N4148WS  (1SSA136)"),
                             ("D8,9", "1N4148WS  (1SSA136)"))):
    T(a, 1000, 830 + 22 * k, 1.8); T(b, 1320, 830 + 22 * k, 1.8)
T("SUB P.C.B. CIRCUIT for RGB", 1000, 955, 3.5, True)
NOTES = ("Notes de transcription :\n"
  "- Rail +V du canal G : pas de point de jonction sur l'original au croisement avec\n"
  "  la verticale +V ; connecte ici (sinon le canal G ne serait pas alimente).\n"
  "- C1, C3, C5 et C15 (C15 = condensateur d'emetteur de TR9) : non montes sur la\n"
  "  carte RGB d'origine du SC-3000 ; empreintes gardees (DNP).\n"
  "- R30 lu \"27K\" sur l'original, interprete 2.7K (comme R5/R15).\n"
  "- C7 note \"047/16V\" = 0.47uF/16V (ceramique 0603 en CMS).   R50 = 2.7K.\n"
  "- Version CMS : SOT-23 (B=1, E=2, C=3), SOD-323, 0603, TL497 en SOIC-14.\n"
  "- J13 : mini-DIN 9 brochage Mega Drive 2 (1 B, 2 +5V, 3 G, 4 CVBS, 5 CSYNC,\n"
  "  6 audio mono, 7 R, 8/9 audio G/D, blindage = masse, 4 CVBS non cable).\n"
  "  +5V et audio arrivent par fils (pastilles J14/J16) ; masse par les languettes.")

# ---------------------------------------------------------------- post-traitement fils
def on_interior(p, w):
    (x1, y1), (x2, y2) = w
    if x1 == x2 == p[0]: return min(y1, y2) < p[1] < max(y1, y2)
    if y1 == y2 == p[1]: return min(x1, x2) < p[0] < max(x1, x2)
    return False

changed = True
while changed:
    changed = False
    ends = {p for w in wires for p in w}
    for i, w in enumerate(wires):
        for p in ends:
            if on_interior(p, w):
                wires[i:i + 1] = [(w[0], p), (p, w[1])]
                changed = True
                break
        if changed: break

deg = {}
for w in wires:
    for p in w: deg[p] = deg.get(p, 0) + 1
pinpts = {}
for ref, c in comps.items():
    for num in PINS[c["sym"]]:
        pp = P(ref + "." + num)
        pinpts[pp] = pinpts.get(pp, 0) + 1
junctions = sorted(p for p, d in deg.items() if d + pinpts.get(p, 0) >= 3)

# ---------------------------------------------------------------- ecriture
def eff(size=1.27, just=None, hide=False, bold=False):
    s = "(effects (font (size %s %s)%s)" % (f(size), f(size), " bold" if bold else "")
    if just: s += " (justify %s)" % just
    if hide: s += " hide"
    return s + ")"

# numero de broche ecrit dans le fichier (transistors SOT-23 : B=1, E=2, C=3 ;
# interne NPN 2=C 3=E, PNP 3=E 2=C)
def pnum(c, num):
    if c["sym"] in ("NPN", "PNP"): return {"2": "3", "3": "2"}.get(num, num)
    return num

# version CMS (0603, double face) : equivalents des composants d'origine
SMD_VAL = {"2SC945": "MMBT3904", "2SA733": "MMBT3906", "2SA934": "SS8550", "1SSA136": "1N4148WS",
           "RD6.2": "BZT52C6V2S", "TL497CN": "TL497ACD", "0.47µ/16V": "0.47µ"}
SMD_VAL_REF = {}   # D8/D9 : 1N4148WS comme le 1SSA136 d'origine (pieces basic JLCPCB)

def value(c):
    return SMD_VAL_REF.get(c["ref"], SMD_VAL.get(c["val"], c["val"]))

def footprint(c):
    s, r = c["sym"], c["ref"]
    if s == "R": return "Resistor_SMD:R_0603_1608Metric"
    if s in ("RV", "POT"): return "Potentiometer_SMD:Potentiometer_Bourns_3314J_Vertical"
    if s == "C": return "Capacitor_SMD:C_0603_1608Metric"
    if s == "CP": return ("Capacitor_SMD:CP_Elec_6.3x5.4" if r in ("C10", "C11")
                          else "Capacitor_SMD:C_0603_1608Metric")
    if s in ("D", "DZ"): return "Diode_SMD:D_SOD-323"
    if s in ("NPN", "PNP"): return "Package_TO_SOT_SMD:SOT-23"
    if s == "L": return "Inductor_SMD:L_Bourns-SRN4018"
    if s == "TL497": return "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm"
    if s == "PAD": return ("SG1000_RGB:Pastille_Fil_1.5x2.5" if r in ("J1", "J2", "J3", "J10", "J14", "J16")
                           else "TestPoint:TestPoint_Pad_1.5x1.5mm")
    if s == "MDIN": return "SG1000_RGB:MiniDIN-9_CUI_MD-90S"
    return ""

def field_pos(c):
    x, y, r, s = c["x"], c["y"], c["r"], c["sym"]
    if c.get("lab") == "above": return (x - 2, y - 9, "right"), (x + 2, y - 9, "left")
    if c.get("lab") == "below": return (x - 2, y + 13, "right"), (x + 2, y + 13, "left")
    if c.get("lab") == "left":  return (x - 9, y - 2, "right"), (x - 9, y + 6, "right")
    if s in ("R", "RV", "C", "CP", "L", "POT") and r in (0, 180):
        return (x + 9, y - 2, "left"), (x + 9, y + 6, "left")
    if s in ("R", "RV", "C", "CP", "L"):
        return (x, y - 9, None), (x, y + 13, None)
    if s in ("D", "DZ") and r in (0, 180):
        return (x - 10, y + 12, None), (x + 15, y + 12, None)
    if s in ("D", "DZ"):
        return (x - 7, y, "right"), (x - 7, y + 6, "right")
    if s in ("NPN", "PNP"):
        return (x - 12, y - 14, "right"), (x - 12, y - 8, "right")
    if s == "PAD":
        return (x, y + 12, None), ((x + 6, y + 2, "left") if c["side"] == "R" else (x - 6, y + 2, "right"))
    if s == "TL497":
        return (x - 25, y, None), (x + 25, y, None)
    if s == "MDIN":
        return (x - 5, y - 72, None), (x - 5, y - 65, None)
    return (x, y + 20, None), (x, y + 25, None)

out = []
out.append('(kicad_sch (version 20230121) (generator eeschema)\n  (uuid %s)\n  (paper "A3")' % ROOT)
out.append('  (title_block (title "SUB P.C.B. CIRCUIT for RGB") (rev "1") '
           '(comment 1 "Transcription KiCad du schema original - decodeur R-Y/B-Y/Y vers RGB + alim TL497"))')
out.append("  (lib_symbols\n" + build_lib() + "\n  )")
for p in junctions:
    out.append("  (junction (at %s %s) (diameter 0) (color 0 0 0 0) (uuid %s))" % (f(mx(p[0])), f(my(p[1])), U()))
for p in ncs:
    out.append("  (no_connect (at %s %s) (uuid %s))" % (f(mx(p[0])), f(my(p[1])), U()))
for a, b in wires:
    out.append("  (wire (pts (xy %s %s) (xy %s %s)) (stroke (width 0) (type default)) (uuid %s))"
               % (f(mx(a[0])), f(my(a[1])), f(mx(b[0])), f(my(b[1])), U()))
# etiquette locale nommant le rail d'alimentation (sortie TL497 ~12 V)
for name, x, y in (("+12V", 900, 20),):
    out.append('  (label "%s" (at %s %s 0) (fields_autoplaced) %s (uuid %s))'
               % (name, f(mx(x)), f(my(y)), eff(1.27, "left bottom"), U()))
for name, x, y, a, shape in labels:
    j = "left" if a == 0 else "right"
    out.append('  (global_label "%s" (shape %s) (at %s %s %d) (fields_autoplaced) %s (uuid %s)\n'
               '    (property "Intersheetrefs" "${INTERSHEET_REFS}" (at %s %s 0) %s))'
               % (name, shape, f(mx(x)), f(my(y)), a, eff(1.27, j), U(), f(mx(x)), f(my(y)), eff(1.27, j, True)))
texts.append((NOTES, 1150, 530, 1.27, 'top'))
for s, x, y, size, bold in texts:
    out.append('  (text "%s" (at %s %s 0) %s (uuid %s))'
               % (s.replace('"', '\\"').replace("\n", "\\n"), f(mx(x)), f(my(y)), eff(size, "left top" if bold == "top" else "left bottom", bold=(bold is True)), U()))
for ref, c in comps.items():
    (rx, ry, rj), (vx, vy, vj) = field_pos(c)
    power = c["sym"] in ("GND", "FLAG")
    s = ('  (symbol (lib_id "SG:%s") (at %s %s %d) (unit 1)\n    (in_bom %s) (on_board %s) (dnp %s) (uuid %s)\n'
         % (c["sym"], f(mx(c["x"])), f(my(c["y"])), c["r"], "no" if power or ref in DNP else "yes", "no" if power else "yes",
            "yes" if ref in DNP else "no", U()))
    fa = 90 if c["r"] in (90, 270) else 0
    if c["r"] in (90, 180):   # KiCad inverse la justification des champs pour ces orientations
        sw = {"left": "right", "right": "left", None: None}
        rj, vj = sw[rj], sw[vj]
    if c["sym"] == "PAD": c["sr"] = False   # l'original n'affiche pas de repere sur les pastilles
    s += '    (property "Reference" "%s" (at %s %s %d) %s)\n' % (ref, f(mx(rx)), f(my(ry)), fa, eff(1.27, rj, not c["sr"]))
    s += '    (property "Value" "%s" (at %s %s %d) %s)\n' % (value(c), f(mx(vx)), f(my(vy)), fa, eff(1.27, vj, not c["sv"]))
    s += '    (property "Footprint" "%s" (at %s %s 0) %s)\n' % (footprint(c), f(mx(c["x"])), f(my(c["y"])), eff(hide=True))
    s += '    (property "Datasheet" "" (at %s %s 0) %s)\n' % (f(mx(c["x"])), f(my(c["y"])), eff(hide=True))
    for num in PINS[c["sym"]]:
        s += '    (pin "%s" (uuid %s))\n' % (pnum(c, num), U())
    s += '    (instances (project "%s" (path "/%s" (reference "%s") (unit 1))))\n  )' % (PROJ, ROOT, ref)
    out.append(s)
out.append('  (sheet_instances (path "/" (page "1")))\n)')
open(OUT, "w").write("\n".join(out) + "\n")

# fichier projet minimal
pro = os.path.splitext(OUT)[0] + ".kicad_pro"
if not os.path.exists(pro):
    json.dump({"meta": {"filename": os.path.basename(pro), "version": 1}}, open(pro, "w"), indent=2)
print("ok: %d composants, %d fils, %d jonctions" % (len(comps), len(wires), len(junctions)))
