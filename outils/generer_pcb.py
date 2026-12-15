#!/usr/bin/env python3
"""Genere le PCB (KiCad 7, API pcbnew) a partir du schema.

  generer_pcb.py placer  <netlist.net> <schema.kicad_sch> <sortie.kicad_pcb> <sortie.dsn>
  generer_pcb.py router  <carte.kicad_pcb> <freerouting.ses>

'placer' : empreintes, nets, placement calque sur la disposition du schema, export Specctra DSN.
'router' : importe les pistes/vias du fichier SES de Freerouting, ajoute les plans de masse.
"""
import math, re, sys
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
HOLE_KEEPOUT = 9.0     # zone interdite (vis / colonnette du boitier) : ni composant, ni piste, ni via, ni cuivre
MDIN = (25.0, 6.15)                                                    # face avant au ras du bord arriere
EDGE_PADS = ["J1", "J2", "J3", None, None, None, None, "J10", "J11", "J12", "J14", "J15", "J16"]
REG = {"IC1", "L1", "L2", "C10", "C11", "TR17", "D8", "D9", "R44", "R45", "R46", "R47", "R48", "C8", "C9"}
SYNC = {"TR15", "TR16", "R37", "R38", "R39", "R40", "R41", "R42", "R43", "C7"}
TOP_FREE = {"VR1", "VR2", "VR3", "J7", "J8"} | REG | SYNC
# face superieure : positions de depart (centre, angle) ; la relaxation ne fait qu'ajuster
TOP_INIT = {"VR1": (4.0, 4.5, 0), "VR2": (2.8, 30.5, 0), "VR3": (8.4, 30.5, 0), "J7": (2.2, 38.5, 0), "J8": (5.0, 38.5, 0),
            "L1": (19.9, 15.4, 0), "L2": (25.3, 15.4, 0), "R44": (30.2, 14.3, 0), "R45": (30.2, 16.2, 0),
            "R48": (30.2, 18.1, 0), "D8": (29.9, 20.0, 0), "D9": (29.9, 22.0, 0), "TR17": (29.0, 25.4, 0),
            "IC1": (21.8, 21.6, 90), "C8": (16.6, 25.6, 90), "R46": (19.0, 27.0, 0), "R47": (22.0, 27.0, 0),
            "C9": (25.0, 27.0, 0), "C11": (20.9, 33.6, 90), "C10": (28.6, 33.6, 90)}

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
    board.SetCopperLayerCount(4)                       # F.Cu / In1 = plan de masse / In2 = signaux / B.Cu
    board.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
    board.SetLayerName(pcbnew.In1_Cu, "In1.Cu")
    ds = board.GetDesignSettings()
    ds.m_CopperEdgeClearance = mm(0.3); ds.m_TrackMinWidth = mm(0.2); ds.m_ViasMinSize = mm(0.6); ds.m_MinThroughDrill = mm(0.3); ds.m_MinClearance = mm(0.2)
    netinfo = {}
    for name in sorted(set(nets.values())):
        ni = pcbnew.NETINFO_ITEM(board, name); board.Add(ni); netinfo[name] = ni

    def add(fp, ref, val):
        fp.SetReference(ref); fp.SetValue(val)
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
            items.append([ref + "_pins", None, 9.8, 8.3, MDIN[0], 7.85, True, sym, "B"])
            continue
        vertical_native = sym in ("R", "RV", "C", "CP", "L", "POT")
        vertical = (r in (0, 180)) == vertical_native
        if sym in ("R", "C", "CP", "D", "DZ") and vertical: fp.SetOrientationDegrees(90)
        if ref in EDGE_PADS:
            k = EDGE_PADS.index(ref)
            x = 2.0 + k * 2.5 if k < 3 else 17.6 + (k - 7) * 2.5
            items.append([ref, fp, 1.6, 1.6, x, BH - 1.15, True, sym, "F"]); continue
        if ref in TOP_INIT:
            cx, cy, a = TOP_INIT[ref]
            fp.SetOrientationDegrees(a)
            w, h = bb(fp)
            items.append([ref, fp, w, h, cx, cy, False, sym, "F"]); continue
        w, h = bb(fp)
        if ref in SYNC:                                     # separateur de synchro : face superieure, a gauche
            cx = 1.5 + (sx - min(pos[r][1] for r in SYNC)) / 120.0 * 12 / 4
            cy = 20 + (sy - min(pos[r][2] for r in SYNC)) / 40.0 * 18 / 4
            items.append([ref, fp, w, h, cx, cy, False, sym, "F"]); continue
        # petits composants : face inferieure, disposition calquee sur le schema
        fp.Flip(fp.GetPosition(), False)
        cx = 1.5 + (sx - sx0) / (sx1 - sx0) * (BW - 3)
        cy = 1.5 + (sy - sy0) / (sy1 - sy0) * (BH - 4.5)
        items.append([ref, fp, w, h, cx, cy, False, sym, "B"])

    for name, (x, y, a) in SLOTS.items():
        fp = load_any("SG1000_RGB:Languette_GND_Oblong_1.0x3.04"); fp.SetOrientationDegrees(a)
        add(fp, name, "GND"); fp.Pads()[0].SetNet(netinfo["GND"]); fp.SetPosition(V(x, y))
        fp.Reference().SetVisible(False)
        w, h = (4.0, 2.0) if a == 0 else (2.0, 4.0)
        items.append([name, fp, w, h, x, y, True, "SLOT", "FB"])
    fp = load_any("SG1000_RGB:Trou_NPTH_4.8mm"); add(fp, "H1", "Trou 4.8"); fp.SetPosition(V(*HOLE))
    items.append(["H1", fp, HOLE_KEEPOUT, HOLE_KEEPOUT, HOLE[0], HOLE[1], True, "HOLE", "FB"])
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    ls = pcbnew.LSET()
    for l_ in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu): ls.AddLayer(l_)
    z.SetLayerSet(ls)
    z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowCopperPour(True)
    z.SetDoNotAllowPads(True); z.SetDoNotAllowFootprints(True)
    z.SetZoneName("Zone vis trou 4.8")
    ol = z.Outline(); ol.NewOutline()
    for k in range(32):
        a = 2 * math.pi * k / 32
        ol.Append(V(HOLE[0] + HOLE_KEEPOUT / 2 * math.cos(a), HOLE[1] + HOLE_KEEPOUT / 2 * math.sin(a)))
    board.Add(z)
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
            if it[6] or not adj[a]: continue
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
        b = fp.GetBoundingBox(False, False)
        p = fp.GetPosition()
        dx = cx - (pcbnew.ToMM(b.GetX()) - O[0] + w / 2); dy = cy - (pcbnew.ToMM(b.GetY()) - O[1] + h / 2)
        nx = round((pcbnew.ToMM(p.x) + dx) / 0.05) * 0.05; ny = round((pcbnew.ToMM(p.y) + dy) / 0.05) * 0.05
        fp.SetPosition(pcbnew.VECTOR2I(mm(nx), mm(ny)))
        if sym == "PAD":                                    # nom du signal sur la serigraphie
            fp.Reference().SetVisible(False)
            v = fp.Value(); v.SetVisible(True); v.SetLayer(pcbnew.F_SilkS)
            v.SetTextSize(pcbnew.VECTOR2I(mm(0.7), mm(0.7))); v.SetTextThickness(mm(0.12))
            v.SetTextAngleDegrees(90)
            v.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_RIGHT if ref in EDGE_PADS else pcbnew.GR_TEXT_H_ALIGN_CENTER)
            v.SetPosition(pcbnew.VECTOR2I(fp.GetPosition().x, fp.GetPosition().y - mm(1.1 if ref in EDGE_PADS else 0)))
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
    for txt, x, y, size, lay, ang in (("SG-1000 RGB", 3.6, 11.5, 0.9, pcbnew.F_SilkS, 90),
                                      ("MD2 mini-DIN", 3.6, 11.5, 0.8, pcbnew.B_SilkS, 90)):
        t = pcbnew.PCB_TEXT(board); t.SetText(txt); t.SetLayer(lay); t.SetPosition(V(x, y))
        t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size))); t.SetTextThickness(mm(0.15))
        t.SetTextAngleDegrees(ang)
        if lay == pcbnew.B_SilkS: t.SetMirrored(True)
        board.Add(t)
    # plan de masse interne (exporte comme 'plane' : Freerouting y raccorde la masse par des vias)
    z = pcbnew.ZONE(board); z.SetLayer(pcbnew.In1_Cu); z.SetNet(netinfo["GND"])
    z.SetLocalClearance(mm(0.3)); z.SetMinThickness(mm(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(mm(0.3)); z.SetThermalReliefSpokeWidth(mm(0.35))
    ol = z.Outline(); ol.NewOutline()
    for x, y in ((0.3, 0.3), (BW - 0.3, 0.3), (BW - 0.3, BH - 0.3), (0.3, BH - 0.3)): ol.Append(V(x, y))
    board.Add(z)
    pcbnew.SaveBoard(pcbf, board)
    ok = pcbnew.ExportSpecctraDSN(board, dsnf)
    fix_dsn(dsnf)
    nb = sum(1 for f in board.GetFootprints() if f.IsFlipped())
    print("carte %.2f x %.2f mm, %d empreintes (%d dessous), DSN %s" % (BW, BH, len(board.GetFootprints()), nb, "ok" if ok else "ECHEC"))

def fix_dsn(dsnf):
    """L'API Python de KiCad 7 ne lit pas le .kicad_pro : on applique ici les regles
    (pistes 0.2 mm / 0.3 mm pour l'alimentation, isolement 0.2 mm, vias 0.6/0.3 mm)."""
    d = open(dsnf).read()
    d = d.replace("(clearance 200.1)", "(clearance 200)")
    m = re.search(r'\(class kicad_default (.*?)\n      \(circuit', d, re.S)
    names = re.findall(r'"[^"]*"|\S+', m.group(1))
    pw = [n for n in POWER_NETS if n != "GND"]          # GND : piste normale, renforcee par les plans de masse
    keep = [n for n in names if n.strip('"') not in pw]
    power = " ".join(n for n in names if n.strip('"') in pw)
    d = d[:m.start(1)] + " ".join(keep) + d[m.end(1):]
    i = d.index("(class kicad_default")
    d = d[:i] + ("(class Power %s\n      (circuit\n        (use_via Via[0-1]_600:300_um)\n      )\n"
                 "      (rule\n        (width 300)\n        (clearance 200)\n      )\n    )\n    " % power) + d[i:]
    open(dsnf, "w").write(d)

def route(pcbf, sesf):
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
                vias_def[ps[1]] = (d[0] * scale if d else 0.6, int(m.group(2)) / 1000 if m else 0.3)
    netout = [x for x in routes if isinstance(x, list) and x[0] == "network_out"][0]
    layers = {"F.Cu": pcbnew.F_Cu, "B.Cu": pcbnew.B_Cu, "In1.Cu": pcbnew.In1_Cu, "In2.Cu": pcbnew.In2_Cu}
    nt, nv = 0, 0
    for net in netout[1:]:
        ni = board.FindNet(net[1])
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
                dia, drill = vias_def.get(el[1], (0.6, 0.3))
                v = pcbnew.PCB_VIA(board)
                v.SetPosition(pcbnew.VECTOR2I(mm(float(el[2]) * scale), mm(-float(el[3]) * scale)))
                v.SetWidth(mm(dia)); v.SetDrill(mm(drill)); v.SetNet(ni); board.Add(v); nv += 1
    # plans de masse sur les deux faces
    bb = board.GetBoardEdgesBoundingBox()
    gnd = board.FindNet("GND")
    for lay in (pcbnew.F_Cu, pcbnew.B_Cu):
        z = pcbnew.ZONE(board)
        z.SetLayer(lay); z.SetNet(gnd)
        z.SetLocalClearance(mm(0.3)); z.SetMinThickness(mm(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(mm(0.3)); z.SetThermalReliefSpokeWidth(mm(0.35))
        ol = z.Outline(); ol.NewOutline()
        for x, y in ((bb.GetLeft(), bb.GetTop()), (bb.GetRight(), bb.GetTop()),
                     (bb.GetRight(), bb.GetBottom()), (bb.GetLeft(), bb.GetBottom())):
            ol.Append(x, y)
        board.Add(z)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    board.BuildConnectivity()
    un = board.GetConnectivity().GetUnconnectedCount(False)
    pcbnew.SaveBoard(pcbf, board)
    print("%d segments, %d vias importes ; connexions non routees : %d" % (nt, nv, un))

if __name__ == "__main__":
    {"placer": place, "router": route}[sys.argv[1]](*sys.argv[2:])
