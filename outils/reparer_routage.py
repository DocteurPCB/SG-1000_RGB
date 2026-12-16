#!/usr/bin/env python3
"""Routeur de reparation : termine les liaisons laissees ouvertes par Freerouting.

A* sur une grille de 0.1 mm, deux couches, vias autorisees. Les obstacles sont le cuivre des
autres nets (pastilles, pistes, vias) gonfle de l'isolement + demi-largeur de piste, et le bord
de carte. Les plans de masse ne sont pas des obstacles (ils sont recalcules ensuite).

  reparer_routage.py <carte.kicad_pcb> [GND]     (GND : traite aussi les ilots de masse)
"""
import heapq, math, os, re, sys, tempfile
import numpy as np
from scipy import ndimage
import pcbnew

RES = 0.1          # pas de grille (mm)
CLR = 0.13         # isolement
TW = 0.15          # largeur des pistes ajoutees
VIA, DRILL = 0.5, 0.25
EDGE = 0.25        # isolement cuivre / bord
PAINT = 0.075      # marge de rasterisation (>= RES / sqrt(2) / ... garantit l'isolement reel)
LAYERS = (pcbnew.F_Cu, pcbnew.B_Cu)
mm = pcbnew.FromMM


def unconnected_pairs(board):
    rpt = tempfile.mktemp(suffix=".rpt")
    pcbnew.WriteDRCReport(board, rpt, pcbnew.EDA_UNITS_MILLIMETRES, False)
    txt = open(rpt).read(); os.remove(rpt)
    pairs = []
    for blk in txt.split("[unconnected_items]")[1:]:
        its = re.findall(r"@\(([\d.-]+) mm, ([\d.-]+) mm\): ([^\[\n]*)\[([^\]]+)\] (?:on ([FB]\.Cu))?", blk[:600])[:2]
        if len(its) < 2: continue
        pairs.append([(float(x), float(y), d.strip(), net, lay) for x, y, d, net, lay in its])
    return pairs


class Grid:
    def __init__(self, board):
        self.b = board
        bb = board.GetBoardEdgesBoundingBox()
        self.x0, self.y0 = pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY())
        self.nx = int(pcbnew.ToMM(bb.GetWidth()) / RES) + 1
        self.ny = int(pcbnew.ToMM(bb.GetHeight()) / RES) + 1
        self.owner = {L: np.full((self.ny, self.nx), -2, np.int32) for L in LAYERS}   # -2 libre, -1 interdit
        self.smd = np.zeros((self.ny, self.nx), bool)                                    # pas de via dans une pastille
        self.padown = {L: np.full((self.ny, self.nx), -2, np.int32) for L in LAYERS}  # pastilles seules
        self.exact = {L: np.full((self.ny, self.nx), -2, np.int32) for L in LAYERS}   # cuivre sans marge
        self.edge_dist = None
        for fp in board.GetFootprints():
            for p in fp.Pads():
                self.paint(p, p.GetNetCode(), [L for L in LAYERS if p.IsOnLayer(L)], smd=p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD)
                for i, j in self.cells(p, acc=PAINT):
                    for L in LAYERS:
                        if p.IsOnLayer(L): self.padown[L][i, j] = p.GetNetCode()
                if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                    self.paint(p, -1, LAYERS)
        for t in board.GetTracks():
            if t.Type() == pcbnew.PCB_VIA_T: self.paint(t, t.GetNetCode(), LAYERS)
            else: self.paint(t, t.GetNetCode(), [t.GetLayer()])
        inside = np.zeros((self.ny, self.nx), bool)
        inside[1:-1, 1:-1] = True
        self.edge_dist = ndimage.distance_transform_edt(inside) * RES

    def ij(self, x, y):
        return int(round((y - self.y0) / RES)), int(round((x - self.x0) / RES))

    def xy(self, i, j):
        return self.x0 + j * RES, self.y0 + i * RES

    def cells(self, item, layer=None, acc=0.0):
        bb = item.GetBoundingBox()
        i0, j0 = self.ij(pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop()))
        i1, j1 = self.ij(pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom()))
        out = []
        for i in range(max(i0 - 1, 0), min(i1 + 2, self.ny)):
            for j in range(max(j0 - 1, 0), min(j1 + 2, self.nx)):
                x, y = self.xy(i, j)
                if item.HitTest(pcbnew.VECTOR2I(mm(x), mm(y)), mm(acc)): out.append((i, j))
        return out

    def paint(self, item, net, layers, smd=False):
        # marge de peinture : tout point de cuivre a une cellule peinte a moins de RES/sqrt(2)
        for i, j in self.cells(item, acc=PAINT):
            for L in layers:
                if self.owner[L][i, j] != -1: self.owner[L][i, j] = net
        for i, j in self.cells(item):
            for L in layers:
                if self.exact[L][i, j] != -1: self.exact[L][i, j] = net
            if smd: self.smd[i, j] = True

    def free_maps(self, net, soft=False):
        """soft : seules les pastilles des autres nets sont des obstacles (pistes traversables)."""
        trace, via = {}, None
        dist = {}
        for L in LAYERS:
            src = self.padown[L] if soft else self.owner[L]
            other = (src != -2) & (src != net)
            dist[L] = ndimage.distance_transform_edt(~other) * RES
            trace[L] = (dist[L] >= CLR + TW / 2 + PAINT) & (self.edge_dist >= EDGE + TW / 2 + RES / 2)
            trace[L] |= self.exact[L] == net            # on peut cheminer sur le cuivre deja pose du net
        via = np.ones((self.ny, self.nx), bool)
        for L in LAYERS:
            via &= (dist[L] >= CLR + VIA / 2 + PAINT)
        via &= (self.edge_dist >= EDGE + VIA / 2 + RES) & ~self.smd
        return trace, via


def astar(g, net, starts, goals, trace, via, pen=None):
    goalset = set(goals)
    from scipy.spatial import cKDTree
    kd = cKDTree(np.array([(q[1], q[2]) for q in goals], float))
    def h(i, j):
        return float(kd.query((i, j))[0])
    openh, best, prev = [], {}, {}
    for s in starts:
        best[s] = 0.0; heapq.heappush(openh, (h(s[1], s[2]), 0.0, s))
    steps = [(-1, 0, 1), (1, 0, 1), (0, -1, 1), (0, 1, 1), (-1, -1, 1.414), (-1, 1, 1.414), (1, -1, 1.414), (1, 1, 1.414)]
    n = 0
    while openh:
        f, c, s = heapq.heappop(openh)
        if c > best.get(s, 1e18): continue
        if s in goalset:
            path = [s]
            while path[-1] in prev: path.append(prev[path[-1]])
            return path[::-1]
        n += 1
        if n > 2_000_000: return None
        l, i, j = s
        L = LAYERS[l]
        for di, dj, w in steps:
            a, b = i + di, j + dj
            if 0 <= a < g.ny and 0 <= b < g.nx and (trace[L][a, b] or (l, a, b) in goalset):
                t = (l, a, b); nc = c + w + (pen[L][a, b] if pen is not None else 0)
                if nc < best.get(t, 1e18):
                    best[t] = nc; prev[t] = s; heapq.heappush(openh, (nc + h(a, b), nc, t))
        if via[i, j]:
            t = (1 - l, i, j); nc = c + 25
            if trace[LAYERS[1 - l]][i, j] and nc < best.get(t, 1e18):
                best[t] = nc; prev[t] = s; heapq.heappush(openh, (nc + h(i, j), nc, t))
    return None


def gnd_clusters(board, with_tracks=False):
    """Composantes connexes de la masse : morceaux de remplissage (deux faces), pastilles, pistes, vias.
    Renvoie (pieces, comp, main) : pieces[(L, k)] = (polys, k), comp[objet] = id, main = id de la
    composante qui contient le plus de pastilles."""
    parent = {}
    def f(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    def u(a, b): parent[f(a)] = f(b)
    pieces = {}
    for z in board.Zones():
        if z.GetNetname() != "GND" or z.GetIsRuleArea(): continue
        for L in LAYERS:
            if z.IsOnLayer(L):
                polys = z.GetFilledPolysList(L)
                for k in range(polys.OutlineCount()): pieces[(L, k)] = polys
    def piece_at(L, x, y):
        pt = pcbnew.VECTOR2I(x, y)
        for (LL, k), polys in pieces.items():
            if LL == L and polys.Contains(pt, k): return ("Z", LL, k)
        return None
    pads = [p for fp in board.GetFootprints() for p in fp.Pads() if p.GetNetname() == "GND"]
    tracks = [t for t in board.GetTracks() if t.GetNetname() == "GND" and t.Type() == pcbnew.PCB_TRACE_T]
    vias = [v for v in board.GetTracks() if v.GetNetname() == "GND" and v.Type() == pcbnew.PCB_VIA_T]
    for key in pieces: f(("Z",) + key)
    for p in pads:
        key = ("P", id(p)); f(key)
        bb = p.GetBoundingBox(); c = bb.GetCenter()
        hw, hh = bb.GetWidth() // 2, bb.GetHeight() // 2
        d = mm(0.15)              # au milieu de l'espace thermique : il n'y a du cuivre que sur une branche
        probes = [(c.x + hw + d, c.y), (c.x - hw - d, c.y), (c.x, c.y + hh + d), (c.x, c.y - hh - d)]
        if p.GetShape() == pcbnew.PAD_SHAPE_CIRCLE:
            r = hw + d
            probes += [(c.x + int(r * dx * 0.7071), c.y + int(r * dy * 0.7071)) for dx in (-1, 1) for dy in (-1, 1)]
        for L in LAYERS:
            if not p.IsOnLayer(L): continue
            for x, y in probes:
                z = piece_at(L, x, y)
                if z: u(key, z)
    for t in tracks:
        key = ("T", id(t)); f(key)
        for pt in (t.GetStart(), t.GetEnd()):
            z = piece_at(t.GetLayer(), pt.x, pt.y)
            if z: u(key, z)
            for p in pads:
                if p.IsOnLayer(t.GetLayer()) and p.HitTest(pt, 0): u(key, ("P", id(p)))
            for t2 in tracks:
                if t2 is not t and t2.GetLayer() == t.GetLayer() and t2.HitTest(pt, mm(0.01)): u(key, ("T", id(t2)))
            for v in vias:
                if v.HitTest(pt, 0): u(key, ("V", id(v)))
    for v in vias:
        key = ("V", id(v)); f(key)
        pt = v.GetPosition()
        for L in LAYERS:
            z = piece_at(L, pt.x, pt.y)
            if z: u(key, z)
        for p in pads:
            if p.HitTest(pt, 0): u(key, ("P", id(p)))
    count = {}
    for p in pads: count[f(("P", id(p)))] = count.get(f(("P", id(p))), 0) + 1
    main = max(count, key=count.get) if count else None
    comp = {k: f(k) for k in list(parent)}
    if with_tracks: return pieces, comp, main, pads, vias, tracks
    return pieces, comp, main, pads, vias


def raster_piece(polys, k, g):
    from matplotlib.path import Path
    jj, ii = np.meshgrid(np.arange(g.nx), np.arange(g.ny))
    pts = np.column_stack([g.x0 + jj.ravel() * RES, g.y0 + ii.ravel() * RES])
    def chain(c):
        return Path(np.array([(pcbnew.ToMM(c.CPoint(n).x), pcbnew.ToMM(c.CPoint(n).y)) for n in range(c.PointCount())]))
    m = chain(polys.Outline(k)).contains_points(pts)
    for h in range(polys.HoleCount(k)):
        m &= ~chain(polys.Hole(k, h)).contains_points(pts)
    return m.reshape(g.ny, g.nx)


def main_fill_goals(board, g):
    """Cellules des morceaux de remplissage de masse relies a la composante principale (cible des reparations GND)."""
    pieces, comp, main, _, _ = gnd_clusters(board)
    out = []
    for l, L in enumerate(LAYERS):
        m = np.zeros((g.ny, g.nx), bool)
        ks = [k for (LL, k) in pieces if LL == L and comp.get(("Z", LL, k)) == main]
        for k in ks: m |= raster_piece(pieces[(L, k)], k, g)
        m = ndimage.binary_erosion(m, iterations=int(np.ceil((TW / 2 + 0.05) / RES)))
        out += [(l, int(i), int(j)) for i, j in zip(*np.nonzero(m))]
    return out


def find_item(board, x, y, net, lay):
    p = pcbnew.VECTOR2I(mm(x), mm(y))
    L = {"F.Cu": pcbnew.F_Cu, "B.Cu": pcbnew.B_Cu}.get(lay)
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if pad.GetNetname() == net and pad.HitTest(p, 0) and (L is None or pad.IsOnLayer(L)): return pad
    for t in board.GetTracks():
        if t.GetNetname() == net and t.HitTest(p, mm(0.01)) and (L is None or t.IsOnLayer(L)): return t
    return None


def item_seeds(g, item, trace, via):
    out = []
    for i, j in g.cells(item):
        for l, L in enumerate(LAYERS):
            if item.IsOnLayer(L): out.append((l, i, j))
    return out


def lay_path(board, g, path, ni):
    pts = [(l, *g.xy(i, j)) for l, i, j in path]
    added = []
    run = [pts[0]]
    def flush(run):
        if len(run) < 2: return
        simp = [run[0]]
        for k in range(1, len(run) - 1):
            (_, x0, y0), (_, x1, y1), (_, x2, y2) = simp[-1], run[k], run[k + 1]
            if abs((x1 - x0) * (y2 - y1) - (y1 - y0) * (x2 - x1)) > 1e-6: simp.append(run[k])
        simp.append(run[-1])
        for a, b in zip(simp, simp[1:]):
            t = pcbnew.PCB_TRACK(board); t.SetStart(pcbnew.VECTOR2I(mm(a[1]), mm(a[2])))
            t.SetEnd(pcbnew.VECTOR2I(mm(b[1]), mm(b[2]))); t.SetWidth(mm(TW)); t.SetLayer(LAYERS[a[0]])
            t.SetNet(ni); board.Add(t); added.append(t)
    code = ni.GetNetCode()
    def own(k, L=None):
        l, i, j = path[k]
        return g.exact[LAYERS[l] if L is None else L][i, j] == code
    for k in range(1, len(pts)):
        if pts[k][0] != pts[k - 1][0]:
            flush(run)
            if not (own(k, LAYERS[0]) and own(k, LAYERS[1])):      # pas de via la ou le net traverse deja
                v = pcbnew.PCB_VIA(board); v.SetPosition(pcbnew.VECTOR2I(mm(pts[k][1]), mm(pts[k][2])))
                v.SetWidth(mm(VIA)); v.SetDrill(mm(DRILL)); v.SetNet(ni); board.Add(v); added.append(v)
            run = [pts[k]]
        elif own(k - 1) and own(k):                                   # deja du cuivre du net : rien a poser
            flush(run); run = [pts[k]]
        else:
            run.append(pts[k])
    flush(run)
    return added


def snapshot(board, codes):
    out = []
    for t in board.GetTracks():
        if t.GetNetCode() not in codes: continue
        if t.Type() == pcbnew.PCB_VIA_T:
            out.append(("v", t.GetNetCode(), t.GetPosition().x, t.GetPosition().y, t.GetWidth(), t.GetDrillValue()))
        else:
            out.append(("t", t.GetNetCode(), t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y, t.GetWidth(), t.GetLayer()))
    return out


def restore(board, codes, snap):
    for t in [t for t in board.GetTracks() if t.GetNetCode() in codes]: board.Delete(t)
    nets = {ni.GetNetCode(): ni for ni in board.GetNetsByNetcode().values()}
    for e in snap:
        if e[0] == "v":
            v = pcbnew.PCB_VIA(board); v.SetPosition(pcbnew.VECTOR2I(e[2], e[3])); v.SetWidth(e[4]); v.SetDrill(e[5])
            v.SetNet(nets[e[1]]); board.Add(v)
        else:
            t = pcbnew.PCB_TRACK(board); t.SetStart(pcbnew.VECTOR2I(e[2], e[3])); t.SetEnd(pcbnew.VECTOR2I(e[4], e[5]))
            t.SetWidth(e[6]); t.SetLayer(e[7]); t.SetNet(nets[e[1]]); board.Add(t)


def reroute_net(board, net):
    """Arrache toutes les pistes/vias du net et le reroute pastille par pastille (arbre)."""
    ni = board.FindNet(net); code = ni.GetNetCode()
    snap = snapshot(board, {code})
    for t in [t for t in board.GetTracks() if t.GetNetCode() == code]: board.Delete(t)
    g = Grid(board)
    pads = [p for fp in board.GetFootprints() for p in fp.Pads() if p.GetNetCode() == code]
    pads.sort(key=lambda p: (p.GetPosition().x, p.GetPosition().y))
    tree = [pads[0]]; added = []
    for p in pads[1:]:
        trace, via = g.free_maps(code)
        starts = [s for it in tree for s in item_seeds(g, it, trace, via)]
        path = astar(g, code, starts, item_seeds(g, p, trace, via), trace, via)
        if not path:
            restore(board, {code}, snap)
            return False
        new = lay_path(board, g, path, ni); added += new
        for it in new: g.paint(it, code, LAYERS if it.Type() == pcbnew.PCB_VIA_T else [it.GetLayer()])
        tree += new + [p]
    return True


def ripup_neighbors(board, net):
    """La pastille est enfermee : arrache les nets dont les pistes bordent sa poche, route le net,
    puis reroute les nets arraches. Tout est restaure en cas d'echec."""
    code = board.FindNet(net).GetNetCode()
    gnd = board.FindNet("GND").GetNetCode()
    g = Grid(board)
    trace, via = g.free_maps(code)
    region = np.zeros((g.ny, g.nx), bool)
    pads = [p for fp in board.GetFootprints() for p in fp.Pads() if p.GetNetCode() == code]
    for l, L in enumerate(LAYERS):
        lab, _ = ndimage.label(trace[L], structure=np.ones((3, 3)))
        sizes = np.bincount(lab.ravel())
        for p in pads:
            if not p.IsOnLayer(L): continue
            for k in {lab[i, j] for i, j in g.cells(p)} - {0}:
                if sizes[k] < 4000: region |= lab == k          # poche fermee
    if not region.any(): return False
    region = ndimage.binary_dilation(region, iterations=6)
    codes = set()
    for L in LAYERS:
        codes |= set(np.unique(g.owner[L][region]).tolist())
    with_tracks = {t.GetNetCode() for t in board.GetTracks()}
    victims = [c for c in codes if c >= 0 and c not in (code, gnd) and c in with_tracks]
    names = [board.FindNet(c).GetNetname() for c in victims] if False else \
            [n for n, ni in board.GetNetsByName().items() if ni.GetNetCode() in victims]
    names = [str(n) for n in names]
    snap = snapshot(board, set(victims + [code]))
    for t in [t for t in board.GetTracks() if t.GetNetCode() in victims]: board.Delete(t)
    if net == "GND":                     # masse : seulement la liaison manquante (le reste passe par les plans)
        g2 = Grid(board); tr2, via2 = g2.free_maps(code)
        p2 = astar(g2, code, sa, sb, tr2, via2)
        ok = bool(p2)
        if ok: lay_path(board, g2, p2, ni)
    else:
        ok = reroute_net(board, net)
    for n in names:
        if not ok: break
        ok = reroute_net(board, n)
    if not ok:
        restore(board, set(victims + [code]), snap)
        return False
    print("  arrache et reroute :", net, "+", ", ".join(names))
    return True


def reload(board):
    tmp = tempfile.mktemp(suffix=".kicad_pcb")
    pcbnew.SaveBoard(tmp, board)
    nb = pcbnew.LoadBoard(tmp)
    for f in (tmp, os.path.splitext(tmp)[0] + ".kicad_pro", os.path.splitext(tmp)[0] + ".kicad_prl"):
        if os.path.exists(f): os.remove(f)
    return nb


def negotiate(board, net, A, B, attempt=0, seeds=None):
    """A* souple (pistes des autres nets traversables, tres penalisees) : les nets traverses sont
    arraches, le net est route, puis ils sont reroutes. Restauration complete en cas d'echec."""
    ni = board.FindNet(net); code = ni.GetNetCode()
    gnd = board.FindNet("GND").GetNetCode()
    g = Grid(board)
    hard, hvia = g.free_maps(code)
    soft, svia = g.free_maps(code, soft=True)
    pen = {L: np.where(hard[L], 0.0, (40.0, 15.0, 80.0)[attempt % 3]) for L in LAYERS}
    if seeds:
        sa, sb = seeds
    else:
        sa, sb = item_seeds(g, A, soft, svia), item_seeds(g, B, soft, svia)
    if net == "GND" and not seeds:
        mg = main_fill_goals(board, g); ms = set(mg)
        if any(c in ms for c in sa): sa, sb = sb, sa
        if not any(c in ms for c in sa): sb = sb + mg
    path = astar(g, code, sa, sb, soft, svia, pen)
    if not path: return False
    victims = set()
    for l, i, j in path:
        for L in ([LAYERS[l]]):
            r = 4 + attempt // 3
            win = g.owner[L][max(i - r, 0):i + r + 1, max(j - r, 0):j + r + 1]
            victims |= set(np.unique(win).tolist())
    for (l1, i, j), (l2, _, _) in zip(path, path[1:]):
        if l1 != l2:
            for L in LAYERS:
                victims |= set(np.unique(g.owner[L][max(i - 5, 0):i + 6, max(j - 5, 0):j + 6]).tolist())
    with_tracks = {t.GetNetCode() for t in board.GetTracks()}
    victims = sorted(c for c in victims if c >= 0 and c not in (code, gnd) and c in with_tracks)
    names = [str(n) for n, x in board.GetNetsByName().items() if x.GetNetCode() in victims]
    if names:
        k = attempt % len(names); names = names[k:] + names[:k]       # autre ordre a chaque tentative
        if attempt % 2: names = names[::-1]
    snap = snapshot(board, set(victims + [code]))
    for t in [t for t in board.GetTracks() if t.GetNetCode() in victims]: board.Delete(t)
    if net == "GND":                     # masse : seulement la liaison manquante (le reste passe par les plans)
        g2 = Grid(board); tr2, via2 = g2.free_maps(code)
        p2 = astar(g2, code, sa, sb, tr2, via2)
        ok = bool(p2)
        if ok: lay_path(board, g2, p2, ni)
    else:
        ok = reroute_net(board, net)
    for n in names:
        if not ok: break
        ok = reroute_net(board, n)
    if not ok:
        restore(board, set(victims + [code]), snap)
        return False
    print("  negocie :", net, "(nets reroutes : %s)" % ", ".join(names))
    return True


def link_pairs(board, codes):
    """Liaisons manquantes (rapport DRC) des nets donnes, sous forme d'elements KiCad."""
    names = {ni.GetNetname() for c, ni in board.GetNetsByNetcode().items() if c in codes}
    out = []
    for (xa, ya, da, net, la), (xb, yb, db, _, lb) in unconnected_pairs(board):
        if net in names and "Zone" not in da and "Zone" not in db:
            A, B = find_item(board, xa, ya, net, la), find_item(board, xb, yb, net, lb)
            if A is not None and B is not None: out.append((net, A, B))
    return out


def negotiate_local(board, net, A, B, attempt=0):
    """Arrachage local : seuls les segments des autres nets traverses par le chemin souple sont
    supprimes ; on pose la liaison, puis on recoud les nets coupes liaison par liaison."""
    ni = board.FindNet(net); code = ni.GetNetCode()
    gnd = board.FindNet("GND").GetNetCode()
    g = Grid(board)
    hard, _ = g.free_maps(code)
    soft, svia = g.free_maps(code, soft=True)
    pen = {L: np.where(hard[L], 0.0, (40.0, 15.0, 80.0)[attempt % 3]) for L in LAYERS}
    sa, sb = item_seeds(g, A, soft, svia), item_seeds(g, B, soft, svia)
    path = astar(g, code, sa, sb, soft, svia, pen)
    if not path: return board, False
    r = mm(CLR + TW + 0.2)
    pts = [(l, pcbnew.VECTOR2I(mm(g.xy(i, j)[0]), mm(g.xy(i, j)[1]))) for l, i, j in path]
    vias_at = {k for k in range(1, len(path)) if path[k][0] != path[k - 1][0]}
    cut = []
    for t in board.GetTracks():
        c = t.GetNetCode()
        if c in (code,) or c < 0: continue
        if c == gnd and t.Type() != pcbnew.PCB_TRACE_T: continue
        for k, (l, pt) in enumerate(pts):
            if (t.IsOnLayer(LAYERS[l]) or k in vias_at) and t.HitTest(pt, r + (mm(VIA / 2) if k in vias_at else 0)):
                cut.append(t); break
    codes = {t.GetNetCode() for t in cut}
    snap = snapshot(board, codes | {code})
    for t in cut: board.Delete(t)
    board = reload(board)
    g = Grid(board); ni = board.FindNet(net); code = ni.GetNetCode()
    tr, via = g.free_maps(code)
    p2 = astar(g, code, sa, sb, tr, via)
    ok = bool(p2)
    if ok:
        lay_path(board, g, p2, ni); board = reload(board)
        for _ in range(12):                                   # recoudre les nets coupes
            board.BuildConnectivity()
            todo = [x for x in link_pairs(board, codes) if x[0] != "GND"]
            if not todo: break
            nn, a, b = todo[0]
            g = Grid(board); n2 = board.FindNet(nn); c2 = n2.GetNetCode()
            tr, via = g.free_maps(c2)
            p3 = astar(g, c2, item_seeds(g, a, tr, via), item_seeds(g, b, tr, via), tr, via)
            if not p3: ok = False; break
            lay_path(board, g, p3, n2); board = reload(board)
        else:
            ok = False
    if not ok:
        board = reload(board)
        restore(board, codes | {board.FindNet(net).GetNetCode()}, snap)
        return reload(board), False
    print("  arrachage local :", net, "(segments coupes : %d)" % len(cut))
    return board, True


def repair_gnd(board, passes=80):
    """Composantes de masse isolees (avec pastilles) reliees a la composante principale :
    depuis tout leur cuivre (pastilles, morceaux de plan) vers les plans principaux."""
    done = 0; failed = {}
    for _ in range(passes):
        if board.Zones(): pcbnew.ZONE_FILLER(board).Fill(board.Zones())
        pieces, comp, main, pads, vias = gnd_clusters(board)
        iso = {}
        for p in pads:
            c = comp[("P", id(p))]
            if c != main: iso.setdefault(c, []).append(p)
        # un echec est retente si la masse principale a grandi depuis (autre chemin possible)
        todo = [(c, ps) for c, ps in iso.items() if failed.get(tuple(sorted(p.GetParent().GetReference() + p.GetNumber() for p in ps)), -1) < done]
        if not todo: break
        c, ps = todo[0]
        key = tuple(sorted(p.GetParent().GetReference() + p.GetNumber() for p in ps))
        g = Grid(board); code = board.FindNet("GND").GetNetCode(); ni = board.FindNet("GND")
        trace, via = g.free_maps(code)
        sa = [s for p in ps for s in item_seeds(g, p, trace, via)]
        for (L, k), polys in pieces.items():
            if comp.get(("Z", L, k)) == c:
                m = raster_piece(polys, k, g) & trace[L]
                sa += [(LAYERS.index(L), int(i), int(j)) for i, j in zip(*np.nonzero(m))]
        sb = main_fill_goals(board, g)
        sb += [s for p in pads if comp[("P", id(p))] == main for s in item_seeds(g, p, trace, via)]
        path = astar(g, code, sa, sb, trace, via) if sa and sb else None
        if path:
            lay_path(board, g, path, ni); done += 1
            print("  masse isolee reliee :", ", ".join(key), "(%d pas)" % len(path))
            board = reload(board); continue
        ok = False
        for attempt in range(4):
            if negotiate(board, "GND", None, None, attempt, seeds=(sa, sb)):
                ok = True; break
        board = reload(board)
        if ok:
            done += 1; print("  masse isolee reliee (negociation) :", ", ".join(key))
        else:
            failed[key] = done; print("  echec masse isolee :", ", ".join(key))
    print("composantes de masse reliees :", done)
    return board


def repair(board, nets_filter=lambda n: n != "GND", passes=40):
    """Renvoie la carte (rechargee apres chaque arrachage : l'API KiCad 7 supporte mal les suppressions)."""
    done = 0
    tried = set(); tries = {}
    for _ in range(passes):
        if nets_filter("GND") and board.Zones():
            pcbnew.ZONE_FILLER(board).Fill(board.Zones())      # les plans changent apres chaque ajout
        board.BuildConnectivity()
        pairs = [p for p in unconnected_pairs(board) if nets_filter(p[0][3]) and "Zone" not in p[0][2] and "Zone" not in p[1][2]]
        if not pairs: break
        g = Grid(board)
        mainset = None
        if any(p[0][3] == "GND" for p in pairs):
            maingoals = main_fill_goals(board, g); mainset = set(maingoals)
        progress = False; reload_needed = False
        for (xa, ya, da, net, la), (xb, yb, db, _, lb) in pairs:
            A, B = find_item(board, xa, ya, net, la), find_item(board, xb, yb, net, lb)
            if A is None or B is None:
                print("  introuvable :", net, da, db); continue
            ni = board.FindNet(net)
            trace, via = g.free_maps(ni.GetNetCode())
            sa, sb = item_seeds(g, A, trace, via), item_seeds(g, B, trace, via)
            if net == "GND" and mainset:
                # vers le plan de masse principal (ou l'autre element) depuis l'element isole
                if any(c in mainset for c in sa): sa, sb = sb, sa
                if not any(c in mainset for c in sa): sb = sb + maingoals
            path = astar(g, ni.GetNetCode(), sa, sb, trace, via)
            if (not path or len(path) > 400) and net != "GND" and (net, "re") not in tried:
                tried.add((net, "re"))
                if reroute_net(board, net):
                    print("  net reroute entierement :", net); done += 1
                    progress = reload_needed = True; break
                reload_needed = True; break
            if not path and net != "GND" and (net, "rip") not in tried:
                tried.add((net, "rip"))
                if ripup_neighbors(board, net):
                    done += 1; progress = True
                reload_needed = True; break
            if not path and tries.get(net, 0) < (15 if net != "GND" else 6):
                tries[net] = tries.get(net, 0) + 1
                if negotiate(board, net, A, B, tries[net]):
                    done += 1; progress = True
                reload_needed = True; break
            if not path and net != "GND" and tries.get((net, "loc"), 0) < 6:
                tries[(net, "loc")] = tries.get((net, "loc"), 0) + 1
                board, okl = negotiate_local(board, net, A, B, tries[(net, "loc")])
                if okl: done += 1; progress = True
                reload_needed = True; break
            if not path:
                print("  echec :", net, "(%s -> %s)" % (da, db)); continue
            for it in lay_path(board, g, path, ni):
                g.paint(it, ni.GetNetCode(), LAYERS if it.Type() == pcbnew.PCB_VIA_T else [it.GetLayer()])
            done += 1; progress = True
            print("  repare :", net, "%d pas, %d vias" % (len(path), sum(1 for a, b in zip(path, path[1:]) if a[0] != b[0])))
        if reload_needed:
            board = reload(board); continue
        if not progress: break
    print("liaisons reparees :", done)
    return board


if __name__ == "__main__":
    b = pcbnew.LoadBoard(sys.argv[1])
    flt = (lambda n: True) if len(sys.argv) > 2 and sys.argv[2] == "GND" else (lambda n: n != "GND")
    b = repair_gnd(b) if len(sys.argv) > 2 and sys.argv[2] == "GND" else repair(b, flt)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(sys.argv[1], b)
