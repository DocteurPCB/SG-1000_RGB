#!/usr/bin/env python3
"""Genere le PCB (KiCad 7, API pcbnew) a partir du schema.

  generer_pcb.py placer  <netlist.net> <schema.kicad_sch> <sortie.kicad_pcb> <sortie.dsn>
  generer_pcb.py router  <carte.kicad_pcb> <freerouting.ses>

'placer' : empreintes, nets, placement calque sur la disposition du schema, export Specctra DSN.
'router' : importe les pistes/vias du fichier SES de Freerouting, ajoute les plans de masse.
"""
import math, os, re, sys
import pcbnew

FP_DIR = "/usr/share/kicad/footprints"
mm = pcbnew.FromMM
POWER_NETS = ("GND", "9V", "/+12V", "Net-(IC1-Pad13)", "Net-(TR17-E)")

def sexpr(text):
    toks = re.findall(r'"(?:[^"\\]|\\.)*"|[()]|[^\s()"]+', text)
    stack = [[]]
    for t in toks:
        if t == "(": stack.append([])
        elif t == ")":
            e = stack.pop(); stack[-1].append(e)
        else: stack[-1].append(t[1:-1] if t.startswith('"') else t)
    return stack[0]

def parse_netlist(path):
    root = sexpr(open(path).read())[0]
    comps, nets = {}, {}
    for sec in root[1:]:
        if sec[0] == "components":
            for c in sec[1:]:
                d = {k[0]: k[1] for k in c[1:] if isinstance(k, list) and len(k) > 1 and isinstance(k[1], str)}
                comps[d["ref"]] = d
        if sec[0] == "nets":
            for n in sec[1:]:
                name = [k[1] for k in n[1:] if k[0] == "name"][0]
                for k in n[1:]:
                    if k[0] == "node":
                        dd = {x[0]: x[1] for x in k[1:]}
                        nets[(dd["ref"], dd["pin"])] = name
    return comps, nets

def parse_positions(path):
    txt = open(path).read()
    pos = {}
    for m in re.finditer(r'\(symbol \(lib_id "SG:(\w+)"\) \(at ([\d.-]+) ([\d.-]+) (\d+)\).*?\(property "Reference" "([^"]+)"', txt, re.S):
        sym, x, y, r, ref = m.groups()
        pos[ref] = (sym, float(x), float(y), int(r))
    return pos

def load_fp(fpid):
    lib, name = fpid.split(":")
    fp = pcbnew.FootprintLoad("%s/%s.pretty" % (FP_DIR, lib), name)
    assert fp, fpid
    fp.SetFPID(pcbnew.LIB_ID(lib, name))     # nom de bibliotheque (sinon '' -> avertissement DRC)
    return fp

def bbox_mm(fp):
    b = fp.GetBoundingBox(False, False)
    return (pcbnew.ToMM(b.GetX()), pcbnew.ToMM(b.GetY()), pcbnew.ToMM(b.GetWidth()), pcbnew.ToMM(b.GetHeight()))

# ------------------------------------------------------------------ carte CMS a l'emplacement RF1
# Origine = coin haut-gauche du rectangle RF1 (releve Gerber, voir gabarit_rf1.py), placee en (50, 50).
# Haut de la carte = arriere de la console (bord ou sort le mini-DIN).
O = (50.0, 50.0)
BW, BH = 33.11, 44.66 + 1.0          # +1 mm en bas : la pastille de l'encoche basse deborde sinon du contour
SLOTS = {"GND1": (13.641, 1.673, 0), "GND2": (13.541, 44.038, 0),      # encoches de masse (x, y, angle)
         "GND3": (1.544, 22.855, 90), "GND4": (31.866, 23.014, 90)}
HOLE = (7.33, 17.315)                                                  # trou 4.8 mm de la carte mere
HOLE_KEEPOUT = 9.0     # place libre pour la tete de vis + rondelle : aucun composant dans ce diametre
MDIN = (6.65, 3.95)    # dans l'axe de la cinch d'origine (traits de serigraphie de RF1 a 2,63 et 10,67 mm),
                       # face avant 2,2 mm au-dela du bord arriere comme la cinch
# pastilles a fil au bord bas (abscisse du centre) : AUDIO et +5V a l'aplomb des broches 4 et 2 du
# connecteur RF1 d'origine (1,64 mm sous le bord), 9V entre les deux (vers IC1, juste au-dessus),
# R-Y/B-Y/Y a droite, pres de leurs composants
DNP = {"C1", "C3", "C5", "C15"}   # non montes sur la carte RGB d'origine (SC-3000)
EDGE_X = {"J16": 16.68, "J10": 19.18, "J14": 21.68, "J1": 24.18, "J2": 26.68, "J3": 29.18}
EDGE_PADS = list(EDGE_X)
REG = {"IC1", "L1", "L2", "C10", "C11", "TR17", "D8", "D9", "R44", "R45", "R46", "R47", "R48", "C8", "C9"}
SYNC = {"TR15", "TR16", "R37", "R38", "R39", "R40", "R41", "R42", "R43", "C7"}
TOP_FREE = {"VR1", "VR2", "VR3", "J7", "J8"} | REG | SYNC
# face superieure : positions de depart (centre, angle) ; la relaxation ne fait qu'ajuster
TOP_INIT = {"VR1": (29.8, 5.5, 0), "VR2": (24.3, 6.6, 0), "VR3": (18.5, 7.6, 0),
            # separateur de synchro (colonne gauche, sous le trou de vis)
            "R37": (4.0, 24.0, 90), "C7": (6.0, 24.0, 90), "R38": (8.0, 24.0, 90), "TR15": (12.0, 24.0, 0),
            "R39": (15.4, 24.0, 90), "TR16": (3.0, 28.6, 0), "R40": (6.6, 28.6, 90), "R41": (8.6, 28.6, 90),
            "R42": (10.6, 28.6, 90), "R43": (12.6, 28.6, 90), "J7": (2.5, 33.0, 0), "J8": (5.5, 33.0, 0),
            # alimentation TL497 (moitie droite, boucle de decoupage compacte)
            "L1": (19.8, 15.8, 0), "L2": (25.4, 15.8, 0), "R44": (30.8, 14.2, 0), "R45": (30.8, 16.2, 0),
            "R48": (30.8, 18.2, 0), "D8": (20.0, 20.0, 0), "D9": (24.0, 20.0, 0), "TR17": (28.3, 21.3, 0),
            "IC1": (21.6, 28.6, 90), "R46": (28.2, 25.8, 0), "R47": (28.2, 27.8, 0), "C9": (28.2, 29.8, 0),
            "C8": (28.2, 31.8, 0), "C11": (3.7, 39.4, 90), "C10": (11.0, 37.9, 90)}

def V(x, y): return pcbnew.VECTOR2I(mm(O[0] + x), mm(O[1] + y))

def load_any(fpid):
    lib, name = fpid.split(":")
    d = "SG1000_RGB.pretty" if lib == "SG1000_RGB" else "%s/%s.pretty" % (FP_DIR, lib)
    fp = pcbnew.FootprintLoad(d, name)
    assert fp, fpid
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp

def place(netf, schf, pcbf, dsnf):
    comps, nets = parse_netlist(netf)
    pos = parse_positions(schf)
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(2)
    ds = board.GetDesignSettings()
    ds.m_CopperEdgeClearance = mm(0.25); ds.m_TrackMinWidth = mm(0.15); ds.m_ViasMinSize = mm(0.5); ds.m_MinThroughDrill = mm(0.25); ds.m_MinClearance = mm(0.13)
    netinfo = {}
    for name in sorted(set(nets.values())):
        ni = pcbnew.NETINFO_ITEM(board, name); board.Add(ni); netinfo[name] = ni

    def add(fp, ref, val):
        fp.SetReference(ref); fp.SetValue(val)
        if ref in DNP:   # non monte : empreinte gardee, exclu de la BOM et du fichier de placement
            fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
        for pad in fp.Pads():
            n = nets.get((ref, pad.GetNumber()))
            if n: pad.SetNet(netinfo[n])
        board.Add(fp)
        return fp

    # items : [ref, fp, w, h, cx, cy, fixe, sym, faces]
    items = []
    def bb(fp):
        b = fp.GetBoundingBox(False, False)
        return pcbnew.ToMM(b.GetWidth()), pcbnew.ToMM(b.GetHeight())

    xs = [pos[r][1] for r in comps if r not in TOP_FREE and pos[r][0] != "PAD" and pos[r][0] != "MDIN"]
    ys = [pos[r][2] for r in comps if r not in TOP_FREE and pos[r][0] != "PAD" and pos[r][0] != "MDIN"]
    sx0, sx1, sy0, sy1 = min(xs), max(xs), min(ys), max(ys)
    rxs = [pos[r][1] for r in REG]; rys = [pos[r][2] for r in REG]
    for ref, c in sorted(comps.items()):
        sym, sx, sy, r = pos[ref]
        fp = add(load_any(c["footprint"]), ref, c["value"])
        if ref == "J13":
            fp.SetOrientationDegrees(180); fp.SetPosition(V(*MDIN))
            items.append([ref, fp, 14.5, 12.8, MDIN[0], MDIN[1], True, sym, "F"])
            items.append([ref + "_pins", None, 9.8, 8.3, MDIN[0], MDIN[1] + 1.7, True, sym, "B"])
            continue
        vertical_native = sym in ("R", "RV", "C", "CP", "L", "POT")
        vertical = (r in (0, 180)) == vertical_native
        if sym in ("R", "C", "CP", "D", "DZ") and vertical: fp.SetOrientationDegrees(90)
        if ref in EDGE_PADS:
            x = EDGE_X[ref]
            fp.SetPosition(V(x, BH - 1.55))                 # pastille 1.5 x 2.5 : 0.3 mm du bord
            items.append([ref, fp, 1.6, 2.6, x, BH - 1.55, True, sym, "F"]); continue
        if ref in TOP_INIT:
            cx, cy, a = TOP_INIT[ref]
            fp.SetOrientationDegrees(a)
            w, h = bb(fp)
            items.append([ref, fp, w, h, cx, cy, True, sym, "F"]); continue    # position imposee
        w, h = bb(fp)
        # petits composants : face inferieure, disposition calquee sur le schema
        fp.Flip(fp.GetPosition(), True)                  # retournement gauche/droite (convention Specctra)
        cx = 1.5 + (sx - sx0) / (sx1 - sx0) * (BW - 3)
        cy = 1.5 + (sy - sy0) / (sy1 - sy0) * (BH - 4.5)
        items.append([ref, fp, w, h, cx, cy, False, sym, "B"])

    for name, (x, y, a) in SLOTS.items():
        fp = load_any("SG1000_RGB:Languette_GND_Oblong_1.0x3.04"); fp.SetOrientationDegrees(a)
        add(fp, name, "GND"); fp.Pads()[0].SetNet(netinfo["GND"]); fp.SetPosition(V(x, y))
        fp.Reference().SetVisible(False)
        w, h = (4.0, 2.0) if a == 0 else (2.0, 4.0)
        items.append([name, fp, w, h, x, y, True, "SLOT", "FB"])
    fp = load_any("SG1000_RGB:Trou_Vis_4.8mm_GND"); add(fp, "H1", "Vis"); fp.SetPosition(V(*HOLE))
    fp.Pads()[0].SetNet(netinfo["GND"]); fp.Reference().SetVisible(False)
    items.append(["H1", fp, HOLE_KEEPOUT, HOLE_KEEPOUT, HOLE[0], HOLE[1], True, "HOLE", "FB"])
    for lay in (pcbnew.F_SilkS, pcbnew.B_SilkS):                # reperage de la zone sur les deux faces
        c = pcbnew.PCB_SHAPE(board); c.SetShape(pcbnew.SHAPE_T_CIRCLE); c.SetLayer(lay); c.SetWidth(mm(0.15))
        c.SetCenter(V(*HOLE)); c.SetEnd(V(HOLE[0] + HOLE_KEEPOUT / 2 - 0.1, HOLE[1])); board.Add(c)

    # --- placement : attraction le long des nets (hors alimentations) + suppression des chevauchements
    M = 0.45
    idx = {it[0]: k for k, it in enumerate(items)}
    by_net = {}
    for (ref, pin), n in nets.items():
        if n in ("GND", "/+12V", "9V") or ref not in idx: continue
        by_net.setdefault(n, set()).add(ref)
    adj = {k: [] for k in range(len(items))}
    for refs in by_net.values():
        refs = [idx[r] for r in refs]
        for a in refs:
            for b in refs:
                if a != b: adj[a].append((b, 1.0 / (len(refs) - 1)))

    def separate(it_n):
        moved = 0
        for a in range(len(items)):
            A = items[a]
            for b in range(a + 1, len(items)):
                B = items[b]
                if not (set(A[8]) & set(B[8])) or (A[6] and B[6]): continue
                ox = (A[2] + B[2]) / 2 + M - abs(A[4] - B[4])
                oy = (A[3] + B[3]) / 2 + M - abs(A[5] - B[5])
                if ox <= 0 or oy <= 0: continue
                moved += 1
                fa, fb = (0, 1) if A[6] else (1, 0) if B[6] else (0.5, 0.5)
                if (ox < oy) != (it_n % 60 >= 45):     # de temps en temps l'autre axe (evite les blocages au bord)
                    d = ox + 0.01; s_ = 1 if A[4] >= B[4] else -1
                    A[4] += s_ * d * fa; B[4] -= s_ * d * fb
                else:
                    d = oy + 0.01; s_ = 1 if A[5] >= B[5] else -1
                    A[5] += s_ * d * fa; B[5] -= s_ * d * fb
        for it in items:
            if not it[6]:
                it[4] = min(max(it[4], 0.4 + it[2] / 2), BW - 0.4 - it[2] / 2)
                it[5] = min(max(it[5], 0.4 + it[3] / 2), BH - 2.4 - it[3] / 2)
        return moved

    for outer in range(150):
        k_att = 0.25 * (1 - outer / 150)
        for a, it in enumerate(items):
            if it[6] or not adj[a] or it[0] in TOP_INIT: continue
            wsum = sum(w for _, w in adj[a])
            tx = sum(items[b][4] * w for b, w in adj[a]) / wsum
            ty = sum(items[b][5] * w for b, w in adj[a]) / wsum
            it[4] += k_att * (tx - it[4]); it[5] += k_att * (ty - it[5])
        for k in range(15):
            if not separate(k): break
    for it_n in range(6000):
        moved = separate(it_n)
        if not moved: break
    # legalisation : un composant encore en conflit est deplace vers la place libre la plus proche
    def conflict(A):
        for B in items:
            if B is A or not (set(A[8]) & set(B[8])): continue
            if (A[2] + B[2]) / 2 + M - abs(A[4] - B[4]) > 0 and (A[3] + B[3]) / 2 + M - abs(A[5] - B[5]) > 0:
                return True
        return False
    for A in items:
        if A[6] or not conflict(A): continue
        x0, y0, best = A[4], A[5], None
        for r in [0.25 * k for k in range(1, 60)]:
            for k in range(24):
                ang = 2 * math.pi * k / 24
                A[4] = min(max(x0 + r * math.cos(ang), 0.4 + A[2] / 2), BW - 0.4 - A[2] / 2)
                A[5] = min(max(y0 + r * math.sin(ang), 0.4 + A[3] / 2), BH - 2.4 - A[3] / 2)
                if not conflict(A): best = (A[4], A[5]); break
            if best: break
        A[4], A[5] = best if best else (x0, y0)
        moved = sum(1 for B in items if not B[6] and conflict(B))
    print("relaxation: %d iterations, %d chevauchements restants" % (it_n + 1, moved))

    for ref, fp, w, h, cx, cy, fixed, sym, face in items:
        if fp is None or sym in ("SLOT", "HOLE") or ref == "J13": continue
        if ref in EDGE_PADS: fixed_pos = True
        else: fixed_pos = False
        b = fp.GetBoundingBox(False, False)
        p = fp.GetPosition()
        dx = cx - (pcbnew.ToMM(b.GetX()) - O[0] + w / 2); dy = cy - (pcbnew.ToMM(b.GetY()) - O[1] + h / 2)
        nx = round((pcbnew.ToMM(p.x) + dx) / 0.05) * 0.05; ny = round((pcbnew.ToMM(p.y) + dy) / 0.05) * 0.05
        if not fixed_pos: fp.SetPosition(pcbnew.VECTOR2I(mm(nx), mm(ny)))
        if sym == "PAD":                                    # nom du signal sur la serigraphie
            fp.Reference().SetVisible(False)
            v = fp.Value(); v.SetVisible(True); v.SetLayer(pcbnew.F_SilkS)
            v.SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8))); v.SetTextThickness(mm(0.15))
            v.SetTextAngleDegrees(90)
            v.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT if ref in EDGE_PADS else pcbnew.GR_TEXT_H_ALIGN_CENTER)
            v.SetPosition(pcbnew.VECTOR2I(fp.GetPosition().x, fp.GetPosition().y - mm(1.5 if ref in EDGE_PADS else 0)))
            if ref not in EDGE_PADS:
                v.SetTextAngleDegrees(0); v.SetPosition(pcbnew.VECTOR2I(fp.GetPosition().x, fp.GetPosition().y - mm(1.5)))
            continue
        # reperes : sur la couche Fab (plan de montage), la serigraphie reste lisible
        t = fp.Reference()
        t.SetLayer(pcbnew.B_Fab if fp.IsFlipped() else pcbnew.F_Fab)
        t.SetTextSize(pcbnew.VECTOR2I(mm(0.5), mm(0.5))); t.SetTextThickness(mm(0.08))
        t.SetPosition(fp.GetPosition()); t.SetTextAngleDegrees(0)
        fp.Value().SetVisible(False)
    j13 = board.FindFootprintByReference("J13")
    j13.Value().SetVisible(False)
    j13.Reference().SetLayer(pcbnew.F_Fab)

    # --- contour
    pts = [(0, 0), (BW, 0), (BW, BH), (0, BH)]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        s_ = pcbnew.PCB_SHAPE(board); s_.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s_.SetStart(V(*a)); s_.SetEnd(V(*b)); s_.SetLayer(pcbnew.Edge_Cuts); s_.SetWidth(mm(0.1)); board.Add(s_)
    for txt, x, y, size, lay, ang in (("SG-1000 RGB", 24.5, 1.6, 0.9, pcbnew.F_SilkS, 0),
                                      ("MD2 mini-DIN", 5.5, 44.6, 0.8, pcbnew.B_SilkS, 0)):
        t = pcbnew.PCB_TEXT(board); t.SetText(txt); t.SetLayer(lay); t.SetPosition(V(x, y))
        t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size))); t.SetTextThickness(mm(0.15))
        t.SetTextAngleDegrees(ang)
        if lay == pcbnew.B_SilkS: t.SetMirrored(True)
        board.Add(t)
    serigraphie(board)
    pcbnew.SaveBoard(pcbf, board)
    ok = pcbnew.ExportSpecctraDSN(board, dsnf)
    fix_dsn(dsnf)
    nb = sum(1 for f in board.GetFootprints() if f.IsFlipped())
    print("carte %.2f x %.2f mm, %d empreintes (%d dessous), DSN %s" % (BW, BH, len(board.GetFootprints()), nb, "ok" if ok else "ECHEC"))

def gnd_fanout(board, gnd):
    """Une via (0.6/0.3) a cote de chaque pastille CMS de masse, reliee par une piste courte :
    la masse est ensuite assuree par les plans des deux faces, Freerouting ne la route pas."""
    obst = []          # (x, y, rayon) en mm : pastilles et vias deja poses
    for fp in board.GetFootprints():
        for p in fp.Pads():
            bb = p.GetBoundingBox()
            obst.append((pcbnew.ToMM(bb.GetCenter().x), pcbnew.ToMM(bb.GetCenter().y),
                         pcbnew.ToMM(max(bb.GetWidth(), bb.GetHeight())) / 2, p, fp.IsFlipped(), p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD))
    hx, hy = O[0] + HOLE[0], O[1] + HOLE[1]
    n = 0
    for fp in board.GetFootprints():
        fc = fp.GetPosition()
        for p in fp.Pads():
            if p.GetNetname() != "GND" or p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD: continue
            px, py = pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)
            ox, oy = px - pcbnew.ToMM(fc.x), py - pcbnew.ToMM(fc.y)
            base = math.atan2(oy, ox) if abs(ox) + abs(oy) > 1e-3 else 0
            sz = p.GetBoundingBox()
            half = pcbnew.ToMM(max(sz.GetWidth(), sz.GetHeight())) / 2
            done = False
            for dist in (half + 0.65, half + 0.9, half + 1.2, half + 1.6, half + 2.0):
                for k in (0, 1, -1, 2, -2, 3, -3, 4):
                    a = base + k * math.pi / 4
                    vx, vy = px + dist * math.cos(a), py + dist * math.sin(a)
                    if not (O[0] + 0.8 < vx < O[0] + BW - 0.8 and O[1] + 0.8 < vy < O[1] + BH - 0.8): continue
                    if math.hypot(vx - hx, vy - hy) < HOLE_KEEPOUT / 2 + 0.5: continue
                    ok = True
                    for (qx, qy, r, q, flipped, th) in obst:
                        if q is p: continue
                        # sur l'autre face, une pastille CMS ne gene pas la via... sauf la piste ; on reste prudent
                        if math.hypot(vx - qx, vy - qy) < r + 0.3 + 0.25:
                            ok = False; break
                    if not ok: continue
                    # la piste pastille -> via ne doit pas frôler une autre pastille de la meme face
                    for t in (0.35, 0.6, 0.85):
                        mx_, my_ = px + (vx - px) * t, py + (vy - py) * t
                        for (qx, qy, r, q, flipped, th) in obst:
                            if q is p or not (th or flipped == fp.IsFlipped()): continue
                            if q.GetNetname() != "GND" and math.hypot(mx_ - qx, my_ - qy) < r + 0.15 + 0.2:
                                ok = False; break
                        if not ok: break
                    if not ok: continue
                    v = pcbnew.PCB_VIA(board); v.SetPosition(pcbnew.VECTOR2I(mm(vx), mm(vy)))
                    v.SetWidth(mm(0.6)); v.SetDrill(mm(0.3)); v.SetNet(gnd); board.Add(v)
                    t = pcbnew.PCB_TRACK(board); t.SetStart(p.GetPosition()); t.SetEnd(v.GetPosition())
                    t.SetWidth(mm(0.3)); t.SetLayer(pcbnew.B_Cu if fp.IsFlipped() else pcbnew.F_Cu); t.SetNet(gnd)
                    board.Add(t)
                    obst.append((vx, vy, 0.3, v, None, True)); n += 1; done = True
                    break
                if done: break
            if not done: print("  pas de via de masse pour", fp.GetReference(), p.GetNumber())
    print("vias de masse :", n)

def fix_dsn(dsnf):
    """L'API Python de KiCad 7 ne lit pas le .kicad_pro : on applique ici les regles
    (pistes 0.15 mm / 0.3 mm pour l'alimentation, isolement 0.13 mm, vias 0.5/0.25 mm)."""
    d = open(dsnf).read()
    d = d.replace("(clearance 200.1)", "(clearance 130)").replace("(clearance 200.1 (type", "(clearance 130 (type").replace("(width 200)", "(width 150)").replace("Via[0-1]_600:300_um", "Via[0-1]_500:250_um") \
         .replace("(circle F.Cu 600)", "(circle F.Cu 500)").replace("(circle B.Cu 600)", "(circle B.Cu 500)")
    # contour retreci de 0.1 mm : Freerouting n'applique pas l'isolement cuivre / bord de 0.25 mm
    mb = re.search(r"\(boundary\s*\(path pcb 0\s+([-\d\s.]+)\)", d)
    v = [float(x) for x in mb.group(1).split()]
    xs, ys = v[0::2], v[1::2]
    x0, x1, y0, y1 = min(xs) + 100, max(xs) - 100, min(ys) + 100, max(ys) - 100
    d = d[:mb.start(1)] + "%g %g  %g %g  %g %g  %g %g  %g %g" % (x1, y0, x0, y0, x0, y1, x1, y1, x1, y0) + d[mb.end(1):]
    m = re.search(r'\(class kicad_default (.*?)\n      \(circuit', d, re.S)
    names = re.findall(r'"[^"]*"|\S+', m.group(1))
    pw = [n for n in POWER_NETS if n != "GND"]          # GND : piste normale, renforcee par les plans de masse
    keep = [n for n in names if n.strip('"') not in pw and n.strip('"') != "GND"]
    power = " ".join(n for n in names if n.strip('"') in pw)
    d = d[:m.start(1)] + " ".join(keep) + d[m.end(1):]
    i = d.index("(class kicad_default")
    # masse : classe a part, ignoree par Freerouting (option -inc Masse) ; reliee ensuite par les plans
    d = d[:i] + "(class Masse GND\n      (circuit\n        (use_via Via[0-1]_500:250_um)\n      )\n" \
              "      (rule\n        (width 300)\n        (clearance 130)\n      )\n    )\n    " + d[i:]
    d = d[:i] + ("(class Power %s\n      (circuit\n        (use_via Via[0-1]_500:250_um)\n      )\n"
                 "      (rule\n        (width 300)\n        (clearance 130)\n      )\n    )\n    " % power) + d[i:]
    open(dsnf, "w").write(d)

def gnd_zones(board):
    out = {}
    for z in board.Zones():
        if z.GetNetname() == "GND" and not z.GetIsRuleArea():
            for L in (pcbnew.F_Cu, pcbnew.B_Cu):
                if z.IsOnLayer(L): out[L] = z
    return out


def main_tester(board):
    """in_main(x, y) -> (point sur un morceau du plan F relie a la masse principale, idem B)."""
    from reparer_routage import gnd_clusters
    pieces, comp, main, _, _ = gnd_clusters(board)
    def in_main(x, y):
        pt = pcbnew.VECTOR2I(mm(x), mm(y))
        return tuple(any(LL == L and comp.get(("Z", LL, k)) == main and polys.Contains(pt, k)
                         for (LL, k), polys in pieces.items()) for L in (pcbnew.F_Cu, pcbnew.B_Cu))
    return in_main


def prune_gnd_vias(board):
    """Supprime les vias et pistes de masse dont la composante connexe ne contient aucune pastille
    (elles maintiennent des ilots de plan isoles que KiCad ne peut plus supprimer)."""
    from reparer_routage import gnd_clusters
    pieces, comp, main, pads, vias, tracks = gnd_clusters(board, with_tracks=True)
    with_pads = {comp[("P", id(p))] for p in pads}
    dead = [v for v in vias if comp[("V", id(v))] not in with_pads]
    dead += [t for t in tracks if comp[("T", id(t))] not in with_pads]
    for v in dead: board.Delete(v)
    return len(dead)


def stitch(board, gnd, pitch=1.0, spacing=2.2, via=0.5, drill=0.25):
    """Vias de couture : la ou les plans de masse des deux faces se recouvrent (via entierement
    dans le cuivre de masse des deux cotes, donc isolement garanti), espacees d'au moins `spacing`."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    zones = gnd_zones(board); in_main = main_tester(board)
    zf, zb = zones[pcbnew.F_Cu], zones[pcbnew.B_Cu]
    holes = [(pcbnew.ToMM(v.GetPosition().x), pcbnew.ToMM(v.GetPosition().y), pcbnew.ToMM(v.GetWidth()) / 2)
             for v in board.GetTracks() if v.Type() == pcbnew.PCB_VIA_T]
    for fp in board.GetFootprints():
        for p in fp.Pads():
            if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                bb = p.GetBoundingBox()
                holes.append((pcbnew.ToMM(bb.GetCenter().x), pcbnew.ToMM(bb.GetCenter().y),
                              pcbnew.ToMM(max(bb.GetWidth(), bb.GetHeight())) / 2))
    placed = []
    r = via / 2 + 0.05
    x0, y0 = O[0] + 0.8, O[1] + 0.8
    nx, ny = int((BW - 1.6) / pitch) + 1, int((BH - 1.6) / pitch) + 1
    for j in range(ny):
        for i in range(nx):
            x, y = x0 + i * pitch, y0 + j * pitch
            if any(math.hypot(x - a, y - b) < spacing for a, b in placed): continue
            if any(math.hypot(x - a, y - b) < rr + via / 2 + 0.25 for a, b, rr in holes): continue
            pts = [(x, y)] + [(x + r * math.cos(k * math.pi / 4), y + r * math.sin(k * math.pi / 4)) for k in range(8)]
            if all(zf.HitTestFilledArea(pcbnew.F_Cu, pcbnew.VECTOR2I(mm(a), mm(b))) and
                   zb.HitTestFilledArea(pcbnew.B_Cu, pcbnew.VECTOR2I(mm(a), mm(b))) for a, b in pts) and any(in_main(x, y)):
                v = pcbnew.PCB_VIA(board); v.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
                v.SetWidth(mm(via)); v.SetDrill(mm(drill)); v.SetNet(gnd); board.Add(v)
                placed.append((x, y))
    return len(placed)


def remove_dangling(board, max_rounds=60):
    """Supprime les vias et bouts de piste que le DRC de KiCad signale comme non relies
    (residus de Freerouting ou des reroutages), jusqu'a disparition. Renvoie (carte rechargee, nombre)."""
    import tempfile
    from reparer_routage import reload
    total = 0
    for _ in range(max_rounds):
        rpt = tempfile.mktemp(suffix=".rpt")
        pcbnew.WriteDRCReport(board, rpt, pcbnew.EDA_UNITS_MILLIMETRES, False)
        txt = open(rpt).read(); os.remove(rpt)
        dead = []
        for kind, blk in re.findall(r"\[(via_dangling|track_dangling)\]:[^\n]*\n(.*?)(?=\n\[|\Z)", txt, re.S):
            m = re.search(r"@\(([\d.-]+) mm, ([\d.-]+) mm\): (Via|Track) \[([^\]]+)\](?: on ([FB]\.Cu))?(?:, length ([\d.]+) mm)?", blk)
            if not m: continue
            pt = pcbnew.VECTOR2I(mm(float(m.group(1))), mm(float(m.group(2))))
            for t in board.GetTracks():
                if t.GetNetname() != m.group(4) or t in dead: continue
                if m.group(3) == "Via" and t.Type() == pcbnew.PCB_VIA_T and t.HitTest(pt, mm(0.01)):
                    dead.append(t); break
                if m.group(3) == "Track" and t.Type() == pcbnew.PCB_TRACE_T and t.GetLayerName() == m.group(5) \
                        and t.HitTest(pt, mm(0.01)) and abs(pcbnew.ToMM(t.GetLength()) - float(m.group(6))) < 0.002:
                    dead.append(t); break
        if not dead: break
        if os.environ.get("DEBUG_DANGLING"):
            print("   ", sorted(set((t.GetNetname(), "via" if t.Type() == pcbnew.PCB_VIA_T else "piste") for t in dead)))
        for t in dead: board.Delete(t)
        total += len(dead)
        board = reload(board)            # KiCad 7 : DRC instable apres suppression sans rechargement
    return board, total


def fix_zone_islands(board, gnd, via=0.5, drill=0.25):
    """Ilots de remplissage de masse sans via ni trou : une via la ou l'ilot recouvre le plan de l'autre face."""
    zones = gnd_zones(board); in_main = main_tester(board)
    links = [v.GetPosition() for v in board.GetTracks() if v.Type() == pcbnew.PCB_VIA_T]
    links += [p.GetPosition() for fp in board.GetFootprints() for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
    holes = [(pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y), pcbnew.ToMM(max(p.GetBoundingBox().GetWidth(), p.GetBoundingBox().GetHeight())) / 2)
             for fp in board.GetFootprints() for p in fp.Pads() if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)]
    holes += [(pcbnew.ToMM(v.GetPosition().x), pcbnew.ToMM(v.GetPosition().y), via / 2) for v in board.GetTracks() if v.Type() == pcbnew.PCB_VIA_T]
    r = via / 2 + 0.05
    n = 0
    for L, z in zones.items():
        other = zones[pcbnew.B_Cu if L == pcbnew.F_Cu else pcbnew.F_Cu]
        polys = z.GetFilledPolysList(L)
        areas = [abs(polys.Outline(i).Area()) for i in range(polys.OutlineCount())]
        if not areas: continue
        main = areas.index(max(areas))
        for i in range(polys.OutlineCount()):
            if i == main or any(polys.Contains(pt, i) for pt in links): continue
            bb = polys.Outline(i).BBox()
            ok = False
            for gx in range(int(pcbnew.ToMM(bb.GetLeft()) * 10), int(pcbnew.ToMM(bb.GetRight()) * 10) + 1):
                for gy in range(int(pcbnew.ToMM(bb.GetTop()) * 10), int(pcbnew.ToMM(bb.GetBottom()) * 10) + 1):
                    x, y = gx / 10, gy / 10
                    if any(math.hypot(x - a, y - b) < rr + via / 2 + 0.25 for a, b, rr in holes): continue
                    pts = [(x, y)] + [(x + r * math.cos(k * math.pi / 4), y + r * math.sin(k * math.pi / 4)) for k in range(8)]
                    if in_main(x, y)[1 if L == pcbnew.F_Cu else 0] and all(polys.Contains(pcbnew.VECTOR2I(mm(a), mm(b)), i) for a, b in pts) and \
                       all(other.HitTestFilledArea(other.GetLayer(), pcbnew.VECTOR2I(mm(a), mm(b))) for a, b in pts):
                        v = pcbnew.PCB_VIA(board); v.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
                        v.SetWidth(mm(via)); v.SetDrill(mm(drill)); v.SetNet(gnd); board.Add(v)
                        holes.append((x, y, via / 2)); n += 1; ok = True
                        break
                if ok: break
    print("  ilots de remplissage : %d vias ajoutees" % n)
    return n


def fix_islands(board, gnd, via=0.5, drill=0.25):
    """Lit les connexions de masse manquantes (rapport DRC) et pose, pres de chaque pastille isolee,
    une via entierement contenue dans le cuivre de masse des deux faces."""
    import tempfile
    rpt = tempfile.mktemp(suffix=".rpt")
    pcbnew.WriteDRCReport(board, rpt, pcbnew.EDA_UNITS_MILLIMETRES, False)
    txt = open(rpt).read()
    zones = gnd_zones(board); in_main = main_tester(board)
    targets = set()
    for blk in txt.split("[unconnected_items]")[1:]:
        for m in re.finditer(r"@\(([\d.]+) mm, ([\d.]+) mm\): (?:PTH )?Pad \S+ \[GND\]", blk[:400]):
            targets.add((float(m.group(1)), float(m.group(2))))
    vias = [(pcbnew.ToMM(v.GetPosition().x), pcbnew.ToMM(v.GetPosition().y)) for v in board.GetTracks() if v.Type() == pcbnew.PCB_VIA_T]
    holes = []
    for fp in board.GetFootprints():
        for p in fp.Pads():
            if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                bb = p.GetBoundingBox()
                holes.append((pcbnew.ToMM(bb.GetCenter().x), pcbnew.ToMM(bb.GetCenter().y), pcbnew.ToMM(max(bb.GetWidth(), bb.GetHeight())) / 2))
    r = via / 2 + 0.05
    n = 0
    for tx, ty in sorted(targets):
        cands = []
        for i in range(-16, 17):
            for j in range(-16, 17):
                x, y = tx + i * 0.2, ty + j * 0.2
                dd = math.hypot(x - tx, y - ty)
                if dd > 3.2: continue
                cands.append((dd, x, y))
        for dd, x, y in sorted(cands):
            if any(math.hypot(x - a, y - b) < via + 0.25 for a, b in vias): continue
            if any(math.hypot(x - a, y - b) < rr + via / 2 + 0.25 for a, b, rr in holes): continue
            pts = [(x, y)] + [(x + r * math.cos(k * math.pi / 4), y + r * math.sin(k * math.pi / 4)) for k in range(8)]
            if all(zones[L].HitTestFilledArea(L, pcbnew.VECTOR2I(mm(a), mm(b))) for L in (pcbnew.F_Cu, pcbnew.B_Cu) for a, b in pts) and any(in_main(x, y)):
                v = pcbnew.PCB_VIA(board); v.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
                v.SetWidth(mm(via)); v.SetDrill(mm(drill)); v.SetNet(gnd); board.Add(v)
                vias.append((x, y)); n += 1
                break
    os.remove(rpt)
    print("  ilots de masse : %d pastilles isolees, %d vias ajoutees" % (len(targets), n))
    return n

def regles_projet(pcbf):
    """Ecrit les classes de nets dans le .kicad_pro (KiCad les utilise pour le DRC et le routage manuel)."""
    import json
    pro = os.path.splitext(pcbf)[0] + ".kicad_pro"
    d = json.load(open(pro)) if os.path.exists(pro) else {}
    base = {"bus_width": 12, "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25, "diff_pair_width": 0.2, "line_style": 0,
            "microvia_diameter": 0.3, "microvia_drill": 0.1, "pcb_color": "rgba(0, 0, 0, 0.000)",
            "schematic_color": "rgba(0, 0, 0, 0.000)", "wire_width": 6, "clearance": 0.13,
            "via_diameter": 0.5, "via_drill": 0.25}
    ns = d.setdefault("net_settings", {})
    ns["classes"] = [dict(base, name="Default", track_width=0.15), dict(base, name="Power", track_width=0.3)]
    ns["netclass_patterns"] = [{"netclass": "Power", "pattern": n} for n in POWER_NETS if n != "GND"]
    ns.setdefault("meta", {"version": 3})
    rules = d.setdefault("board", {}).setdefault("design_settings", {}).setdefault("rules", {})
    rules.update({"min_clearance": 0.13, "min_track_width": 0.15, "min_via_diameter": 0.5, "min_through_hole_diameter": 0.25,
                  "min_copper_edge_clearance": 0.25, "min_hole_to_hole": 0.25})
    json.dump(d, open(pro, "w"), indent=2)

def route(pcbf, sesf, dsn_suite=None):
    """Importe le SES. Avec dsn_suite : pistes seules, puis export d'un DSN pour une passe de
    Freerouting supplementaire (il complete les liaisons manquantes en gardant l'existant)."""
    board = pcbnew.LoadBoard(pcbf)
    ses = sexpr(open(sesf).read())[0]
    routes = [x for x in ses if isinstance(x, list) and x[0] == "routes"][0]
    res = [x for x in routes if isinstance(x, list) and x[0] == "resolution"][0]
    scale = {"um": 1e-3, "mm": 1.0, "mil": 0.0254}[res[1]] / float(res[2])      # unite -> mm
    vias_def = {}
    lib = [x for x in routes if isinstance(x, list) and x[0] == "library_out"]
    if lib:
        for ps in lib[0][1:]:
            if ps[0] == "padstack":
                d = [float(sh[1][2]) for sh in ps[2:] if sh[0] == "shape" and sh[1][0] == "circle"]
                m = re.search(r"_(\d+):(\d+)_um", ps[1])
                vias_def[ps[1]] = (d[0] * scale if d else 0.5, int(m.group(2)) / 1000 if m else 0.25)
    netout = [x for x in routes if isinstance(x, list) and x[0] == "network_out"][0]
    layers = {"F.Cu": pcbnew.F_Cu, "B.Cu": pcbnew.B_Cu}
    nt, nv = 0, 0
    old_vias = [(pcbnew.ToMM(v.GetPosition().x), pcbnew.ToMM(v.GetPosition().y))
                for v in board.GetTracks() if v.Type() == pcbnew.PCB_VIA_T]
    for net in netout[1:]:
        ni = board.FindNet(net[1])             # la masse aussi, si Freerouting l'a routee (sans -inc Masse)
        for el in net[2:]:
            if el[0] == "wire":
                path = el[1]
                lay, w = layers[path[1]], float(path[2]) * scale
                c = [float(v) * scale for v in path[3:]]
                pts = [(c[i], -c[i + 1]) for i in range(0, len(c), 2)]
                for a, b in zip(pts, pts[1:]):
                    t = pcbnew.PCB_TRACK(board)
                    t.SetStart(pcbnew.VECTOR2I(mm(a[0]), mm(a[1]))); t.SetEnd(pcbnew.VECTOR2I(mm(b[0]), mm(b[1])))
                    t.SetWidth(mm(w)); t.SetLayer(lay); t.SetNet(ni); board.Add(t); nt += 1
            elif el[0] == "via":
                vx, vy = float(el[2]) * scale, -float(el[3]) * scale
                if any(abs(vx - a) < 0.02 and abs(vy - b) < 0.02 for a, b in old_vias): continue   # via d'eventail deja posee
                dia, drill = vias_def.get(el[1], (0.5, 0.25))
                v = pcbnew.PCB_VIA(board)
                v.SetPosition(pcbnew.VECTOR2I(mm(float(el[2]) * scale), mm(-float(el[3]) * scale)))
                v.SetWidth(mm(dia)); v.SetDrill(mm(drill)); v.SetNet(ni); board.Add(v); nv += 1
    if dsn_suite:
        pcbnew.SaveBoard(pcbf, board)
        pcbnew.ExportSpecctraDSN(board, dsn_suite); fix_dsn(dsn_suite)
        print("%d segments, %d vias importes ; DSN de reprise : %s" % (nt, nv, dsn_suite))
        return
    # Freerouting 2.x peut ecrire un SES incomplet : liaisons signal manquantes completees par le routeur A*
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from reparer_routage import repair, repair_gnd, reload
    # segments trop pres du bord (isolement 0.25 mm) : supprimes, puis reroutes par le routeur A*
    near = [t for t in board.GetTracks() if t.Type() == pcbnew.PCB_TRACE_T and
            min(min(x - O[0], O[0] + BW - x, y - O[1], O[1] + BH - y)
                for x, y in ((pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y)),
                             (pcbnew.ToMM(t.GetEnd().x), pcbnew.ToMM(t.GetEnd().y)))) - pcbnew.ToMM(t.GetWidth()) / 2 < 0.25]
    for t in near: board.Delete(t)
    board = reload(board)
    print("segments trop pres du bord : %d" % len(near))
    board, nd = remove_dangling(board)
    print("bouts de piste orphelins supprimes : %d" % nd)
    board = repair(board)
    # plans de masse sur les deux faces
    bb = board.GetBoardEdgesBoundingBox()
    gnd = board.FindNet("GND")
    for lay in (pcbnew.F_Cu, pcbnew.B_Cu):
        z = pcbnew.ZONE(board)
        z.SetLayer(lay); z.SetNet(gnd)
        z.SetLocalClearance(mm(0.25)); z.SetMinThickness(mm(0.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(mm(0.3)); z.SetThermalReliefSpokeWidth(mm(0.35))
        ol = z.Outline(); ol.NewOutline()
        for x, y in ((bb.GetLeft(), bb.GetTop()), (bb.GetRight(), bb.GetTop()),
                     (bb.GetRight(), bb.GetBottom()), (bb.GetLeft(), bb.GetBottom())):
            ol.Append(x, y)
        board.Add(z)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    ns = stitch(board, gnd)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    for k in range(6):                                   # ilots de masse restants : via ciblee pres de la pastille
        added = fix_islands(board, gnd) + fix_zone_islands(board, gnd)
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
        ns += added
        if not added: break
    import tempfile
    for tour in range(4):            # finition : signaux, residus, masse, jusqu'a un DRC sans liaison manquante
        if tour: board = repair(board)
        board = repair_gnd(board)                        # ilots de masse restants : piste dediee
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
        board, nd = remove_dangling(board)
        if nd: print("bouts de piste orphelins supprimes : %d" % nd)
        for k in range(6):
            pcbnew.ZONE_FILLER(board).Fill(board.Zones())
            nd = prune_gnd_vias(board)
            if not nd: break
            print("  vias/pistes de masse isolees supprimees : %d" % nd)
            board = reload(board)
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
        rpt = tempfile.mktemp(suffix=".rpt")
        pcbnew.WriteDRCReport(board, rpt, pcbnew.EDA_UNITS_MILLIMETRES, False)
        txt = open(rpt).read(); os.remove(rpt)
        if not re.search(r"\[(unconnected_items|track_dangling|via_dangling)\]", txt): break
    board.BuildConnectivity()
    un = board.GetConnectivity().GetUnconnectedCount(False)
    print("vias de couture de masse : %d" % ns)
    pcbnew.SaveBoard(pcbf, board)
    regles_projet(pcbf)
    police(pcbf)
    print("%d segments, %d vias importes ; connexions non routees : %d" % (nt, nv, un))

def serigraphie(board):
    """Positions des textes, calées pour la police TrueType (plus large que la police KiCad)."""
    for fp in board.GetFootprints():
        ref = fp.GetReference(); v = fp.Value(); p = fp.GetPosition()
        if ref in ("J7", "J8"):
            # "VSYNK" / "HSYNK" sur le schema d'origine, mais ce sont les niveaux de commutation
            # Peritel : +12 V (broche 8) et ~1 V sur 75 ohms (broche 16, blanking RVB). La valeur
            # garde le nom d'origine (couche Fab) ; la serigraphie porte le nom reel.
            v.SetLayer(pcbnew.F_Fab); v.SetVisible(True); v.SetBold(True)
            label = {"J7": "+12V", "J8": "BLK"}[ref]
            t = [g for g in fp.GraphicalItems() if isinstance(g, pcbnew.FP_TEXT)
                 and g.GetText() in (label, label.replace("1", "I"))]
            if t: t = t[0]
            else:
                t = pcbnew.FP_TEXT(fp); t.SetType(pcbnew.FP_TEXT.TEXT_is_DIVERS); t.SetText(label); fp.Add(t)
            t.SetLayer(pcbnew.F_SilkS); t.SetTextThickness(mm(0.15))
            t.SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8))); t.SetTextAngleDegrees(0)
            t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER); t.SetPosition(pcbnew.VECTOR2I(p.x, p.y - mm(1.5)))
    texts = [d for d in board.GetDrawings() if isinstance(d, pcbnew.PCB_TEXT)]
    for fp in board.GetFootprints():
        texts += [fp.Reference(), fp.Value()] + [g for g in fp.GraphicalItems() if isinstance(g, pcbnew.FP_TEXT)]
    for t in texts:                                        # la police n'existe qu'en Bold
        if t.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS): t.SetBold(True)
    for d in board.GetDrawings():
        if isinstance(d, pcbnew.PCB_TEXT) and d.GetLayer() == pcbnew.F_SilkS and d.GetText().startswith("SG-"):
            d.SetTextAngleDegrees(0); d.SetPosition(V(24.5, 1.6))
        if isinstance(d, pcbnew.PCB_TEXT) and d.GetLayer() == pcbnew.B_SilkS and d.GetText().startswith("MD2"):
            d.SetTextAngleDegrees(0); d.SetPosition(V(5.5, 44.6))     # bande libre en bas a gauche

POLICE = "Maru PCB Carte"           # police TrueType du serigraphie (a installer sur le poste)

def police(pcbf, face=POLICE):
    """Sérigraphie : police TrueType, et les chiffres 1 et 0 écrits I et O."""
    board = pcbnew.LoadBoard(pcbf); serigraphie(board); pcbnew.SaveBoard(pcbf, board)
    s = open(pcbf).read(); out = []; pos = 0
    for m in re.finditer(r'\((gr_text|fp_text)( \w+)? "((?:[^"\\]|\\.)*)"', s):
        e = s.find("(effects", m.end()); seg = s[m.start():e]
        if "SilkS" not in seg or " hide" in seg: continue
        f = s.find("(font", e) + len("(font")
        out.append(s[pos:m.start(3)])
        out.append(m.group(3).replace("1", "I").replace("0", "O"))
        out.append(s[m.end(3):f])
        out.append(' (face "%s")' % face)
        m2 = re.match(r' \(face "[^"]*"\)', s[f:])                     # remplace une police deja posee
        pos = f + (m2.end() if m2 else 0)
    out.append(s[pos:]); open(pcbf, "w").write("".join(out))
    board = pcbnew.LoadBoard(pcbf); pcbnew.SaveBoard(pcbf, board)   # ecrit le render_cache
    regles_projet(pcbf)


if __name__ == "__main__":
    {"placer": place, "router": route, "police": police}[sys.argv[1]](*sys.argv[2:])
