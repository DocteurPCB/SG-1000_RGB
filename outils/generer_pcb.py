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
POWER_NETS = ("GND", "9V", "/+12V")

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

def place(netf, schf, pcbf, dsnf):
    comps, nets = parse_netlist(netf)
    pos = parse_positions(schf)
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(2)
    netinfo = {}
    for name in sorted(set(nets.values())):
        ni = pcbnew.NETINFO_ITEM(board, name); board.Add(ni); netinfo[name] = ni

    items = []   # [ref, fp, w, h, cx, cy, fixed]
    for ref, c in sorted(comps.items()):
        fp = load_fp(c["footprint"])
        fp.SetReference(ref); fp.SetValue(c["value"])
        sym, sx, sy, r = pos[ref]
        vertical_native = sym in ("R", "RV", "C", "CP", "L", "POT")
        vertical = (r in (0, 180)) == vertical_native
        if sym in ("R", "C", "CP", "L", "D", "DZ") and vertical:
            fp.SetOrientationDegrees(90)
        if sym == "TL497":
            fp.SetOrientationDegrees(90)
        for pad in fp.Pads():
            n = nets.get((ref, pad.GetNumber()))
            if n: pad.SetNet(netinfo[n])
        t = fp.Reference(); t.SetTextSize(pcbnew.VECTOR2I(mm(1.0), mm(1.0))); t.SetTextThickness(mm(0.15))
        fp.Value().SetVisible(False)
        board.Add(fp)
        x, y, w, h = bbox_mm(fp)
        items.append([ref, fp, w, h, sx, sy, False, sym])

    # --- dimensions de la carte d'apres la surface occupee
    M = 1.6                                  # marge entre composants (canaux de routage)
    area = sum((w + M) * (h + M) for _, _, w, h, *_ in items)
    xs = [i[4] for i in items]; ys = [i[5] for i in items]
    sxr, syr = max(xs) - min(xs), max(ys) - min(ys)
    aspect = sxr / syr
    H = math.sqrt(area * 1.9 / aspect); W = H * aspect
    W, H = math.ceil(W / 2.54) * 2.54 + 10, math.ceil(H / 2.54) * 2.54 + 6
    EDGE = 4.0
    for it in items:
        it[4] = EDGE + 6 + (it[4] - min(xs)) / sxr * (W - 2 * EDGE - 14)
        it[5] = EDGE + 2 + (it[5] - min(ys)) / syr * (H - 2 * EDGE - 4)

    # --- pastilles d'entree a gauche, de sortie a droite, reparties regulierement
    left = sorted([i for i in items if i[7] == "PAD" and i[4] < W / 3], key=lambda i: i[5])
    right = sorted([i for i in items if i[7] == "PAD" and i[4] >= W / 3], key=lambda i: i[5])
    for grp, x in ((left, 3.5), (right, W - 3.5)):
        for k, it in enumerate(grp):
            it[4] = x; it[5] = 12 + k * (H - 24) / max(1, len(grp) - 1); it[6] = True

    # --- trous de fixation M3 aux coins (obstacles fixes)
    for k, (hx, hy) in enumerate(((4, 4), (W - 4, 4), (4, H - 4), (W - 4, H - 4))):
        fp = load_fp("MountingHole:MountingHole_3.2mm_M3"); fp.SetReference("H%d" % (k + 1))
        fp.Reference().SetVisible(False); fp.Value().SetVisible(False)
        board.Add(fp)
        items.append(["H%d" % (k + 1), fp, 6.4, 6.4, hx, hy, True, "HOLE"])

    # --- suppression des chevauchements (relaxation)
    for it_n in range(4000):
        moved = 0
        for a in range(len(items)):
            A = items[a]
            for b in range(a + 1, len(items)):
                B = items[b]
                ox = (A[2] + B[2]) / 2 + M - abs(A[4] - B[4])
                oy = (A[3] + B[3]) / 2 + M - abs(A[5] - B[5])
                if ox <= 0 or oy <= 0 or (A[6] and B[6]): continue
                moved += 1
                fa, fb = (0, 1) if A[6] else (1, 0) if B[6] else (0.5, 0.5)
                if ox < oy:
                    d = ox + 0.01; s = 1 if A[4] >= B[4] else -1
                    A[4] += s * d * fa; B[4] -= s * d * fb
                else:
                    d = oy + 0.01; s = 1 if A[5] >= B[5] else -1
                    A[5] += s * d * fa; B[5] -= s * d * fb
        for it in items:
            if not it[6]:
                it[4] = min(max(it[4], EDGE + 3 + it[2] / 2), W - EDGE - 3 - it[2] / 2)
                it[5] = min(max(it[5], 1.5 + it[3] / 2), H - 1.5 - it[3] / 2)
        if not moved: break
    print("relaxation: %d iterations, %d chevauchements restants" % (it_n + 1, moved))

    for ref, fp, w, h, cx, cy, fixed, sym in items:
        x, y, _, _ = bbox_mm(fp)
        p = fp.GetPosition()
        dx, dy = cx - (x + w / 2), cy - (y + h / 2)
        nx = round((pcbnew.ToMM(p.x) + dx) / 0.635) * 0.635
        ny = round((pcbnew.ToMM(p.y) + dy) / 0.635) * 0.635
        fp.SetPosition(pcbnew.VECTOR2I(mm(nx), mm(ny)))
        pads = list(fp.Pads())
        if sym in ("R", "D", "DZ", "L") and pads:          # repere centre sur le corps
            cx = sum(p.GetPosition().x for p in pads) // len(pads)
            cy = sum(p.GetPosition().y for p in pads) // len(pads)
            fp.Reference().SetPosition(pcbnew.VECTOR2I(cx, cy))
        if sym == "PAD":                                    # nom du signal au lieu de Jn
            fp.Reference().SetVisible(False)
            v = fp.Value(); v.SetVisible(True); v.SetLayer(pcbnew.F_SilkS)
            v.SetTextSize(pcbnew.VECTOR2I(mm(1.0), mm(1.0))); v.SetTextThickness(mm(0.15))
            v.SetPosition(pcbnew.VECTOR2I(fp.GetPosition().x, fp.GetPosition().y - mm(2.2)))

    # --- contour
    pts = [(0, 0), (W, 0), (W, H), (0, H)]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        s = pcbnew.PCB_SHAPE(board); s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pcbnew.VECTOR2I(mm(a[0]), mm(a[1]))); s.SetEnd(pcbnew.VECTOR2I(mm(b[0]), mm(b[1])))
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.1)); board.Add(s)
    # --- marquage
    for txt, x, y, size in (("SG-1000 RGB - SUB P.C.B. CIRCUIT for RGB", W / 2, H - 1.6, 1.2),):
        t = pcbnew.PCB_TEXT(board); t.SetText(txt); t.SetLayer(pcbnew.F_SilkS)
        t.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y))); t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
        t.SetTextThickness(mm(0.2)); board.Add(t)
    pcbnew.SaveBoard(pcbf, board)
    ok = pcbnew.ExportSpecctraDSN(board, dsnf)
    fix_dsn(dsnf)
    print("carte %.1f x %.1f mm, %d empreintes, DSN %s" % (W, H, len(items), "ok" if ok else "ECHEC"))

def fix_dsn(dsnf):
    """L'API Python de KiCad 7 ne lit pas le .kicad_pro : on applique ici les regles
    (pistes 0.4 mm / 0.8 mm pour l'alimentation, isolement 0.25 mm, vias 0.8/0.4 mm)."""
    d = open(dsnf).read()
    d = d.replace("Via[0-1]_600:300_um", "Via[0-1]_800:400_um").replace("(circle F.Cu 600)", "(circle F.Cu 800)") \
         .replace("(circle B.Cu 600)", "(circle B.Cu 800)")
    d = d.replace("(width 200)", "(width 400)").replace("(clearance 200.1)", "(clearance 250)")
    m = re.search(r'\(class kicad_default (.*?)\n      \(circuit', d, re.S)
    names = re.findall(r'"[^"]*"|\S+', m.group(1))
    keep = [n for n in names if n.strip('"') not in POWER_NETS]
    power = " ".join(n for n in names if n.strip('"') in POWER_NETS)
    d = d[:m.start(1)] + " ".join(keep) + d[m.end(1):]
    i = d.index("(class kicad_default")
    d = d[:i] + ("(class Power %s\n      (circuit\n        (use_via Via[0-1]_800:400_um)\n      )\n"
                 "      (rule\n        (width 800)\n        (clearance 250)\n      )\n    )\n    " % power) + d[i:]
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
                vias_def[ps[1]] = (d[0] * scale if d else 0.8, int(m.group(2)) / 1000 if m else 0.4)
    netout = [x for x in routes if isinstance(x, list) and x[0] == "network_out"][0]
    layers = {"F.Cu": pcbnew.F_Cu, "B.Cu": pcbnew.B_Cu}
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
                dia, drill = vias_def.get(el[1], (0.8, 0.4))
                v = pcbnew.PCB_VIA(board)
                v.SetPosition(pcbnew.VECTOR2I(mm(float(el[2]) * scale), mm(-float(el[3]) * scale)))
                v.SetWidth(mm(dia)); v.SetDrill(mm(drill)); v.SetNet(ni); board.Add(v); nv += 1
    # plans de masse sur les deux faces
    bb = board.GetBoardEdgesBoundingBox()
    gnd = board.FindNet("GND")
    for lay in (pcbnew.F_Cu, pcbnew.B_Cu):
        z = pcbnew.ZONE(board)
        z.SetLayer(lay); z.SetNet(gnd)
        z.SetLocalClearance(mm(0.5)); z.SetMinThickness(mm(0.3))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(mm(0.5)); z.SetThermalReliefSpokeWidth(mm(0.5))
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
