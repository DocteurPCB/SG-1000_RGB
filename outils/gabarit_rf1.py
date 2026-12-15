#!/usr/bin/env python3
"""Gabarit de l'emplacement RF1 (modulateur d'origine) releve sur le Gerber de la SG-1000.

  gabarit_rf1.py <sortie.kicad_pcb>

Coordonnees Gerber (mm, Y vers le haut) -> KiCad (Y vers le bas) avec le coin haut-gauche
de RF1 place en (50, 50).
"""
import sys
import pcbnew

mm = pcbnew.FromMM
# --- releve Gerber (SG1000_avec_straps, outline + silkscreen_top)
RF1 = (30.87, 44.85, 63.98, 89.51)                 # rectangle serigraphie RF1 : Xmin, Ymin, Xmax, Ymax
TROU = (38.200, 72.195, 4.8)                       # trou rond (contour), centre + diametre
OBLONGS = {                                         # perçages oblongs 1.0 x 3.04 mm (pattes du boitier)
    "HAUT":   (44.511, 87.837, "h"),
    "BAS":    (44.411, 45.472, "h"),
    "GAUCHE": (32.414, 66.655, "v"),
    "DROITE": (62.736, 66.496, "v"),
}
CONN = [(55.04, 42.21), (52.55, 42.21), (50.04, 42.21), (47.55, 42.21)]   # broches 1..4 de RF1 (hors zone)

def k(x, y): return (50 + (x - RF1[0]), 50 + (RF1[3] - y))
def V(x, y): return pcbnew.VECTOR2I(mm(x), mm(y))

def main(out):
    b = pcbnew.BOARD()
    b.SetCopperLayerCount(2)
    gnd = pcbnew.NETINFO_ITEM(b, "GND"); b.Add(gnd)
    x0, y0 = k(RF1[0], RF1[3]); x1, y1 = k(RF1[2], RF1[1])
    for a, c in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        s = pcbnew.PCB_SHAPE(b); s.SetShape(pcbnew.SHAPE_T_SEGMENT); s.SetStart(V(*a)); s.SetEnd(V(*c))
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.1)); b.Add(s)

    def fp_pad(ref, x, y, drill, size, oval, plated):
        fp = pcbnew.FOOTPRINT(b); fp.SetReference(ref); fp.SetValue(ref)
        fp.Reference().SetVisible(False); fp.Value().SetVisible(False)
        p = pcbnew.PAD(fp); p.SetNumber("1")
        if plated:
            p.SetAttribute(pcbnew.PAD_ATTRIB_PTH); p.SetLayerSet(p.PTHMask()); p.SetNet(gnd)
        else:
            p.SetAttribute(pcbnew.PAD_ATTRIB_NPTH); p.SetLayerSet(p.UnplatedHoleMask())
        p.SetShape(pcbnew.PAD_SHAPE_OVAL if oval else pcbnew.PAD_SHAPE_CIRCLE)
        if oval: p.SetDrillShape(pcbnew.PAD_DRILL_SHAPE_OBLONG)
        p.SetDrillSize(V(*drill)); p.SetSize(V(*size))
        fp.Add(p); fp.SetPosition(V(x, y)); b.Add(fp)

    tx, ty = k(TROU[0], TROU[1])
    fp_pad("TROU_4.8", tx, ty, (TROU[2], TROU[2]), (TROU[2], TROU[2]), False, False)
    for name, (x, y, o) in OBLONGS.items():
        cx, cy = k(x, y)
        d = (3.04, 1.0) if o == "h" else (1.0, 3.04)
        sz = (3.84, 1.8) if o == "h" else (1.8, 3.84)
        fp_pad("OBL_" + name, cx, cy, d, sz, True, True)

    def note(t, x, y, size=1.0, layer=pcbnew.Dwgs_User):
        tt = pcbnew.PCB_TEXT(b); tt.SetText(t); tt.SetLayer(layer); tt.SetPosition(V(x, y))
        tt.SetTextSize(V(size, size)); tt.SetTextThickness(mm(size * 0.15)); b.Add(tt)

    def dim(a, c, h, layer=pcbnew.Dwgs_User):
        d = pcbnew.PCB_DIM_ALIGNED(b, pcbnew.PCB_DIM_ALIGNED_T)
        d.SetLayer(layer); d.SetStart(V(*a)); d.SetEnd(V(*c)); d.SetHeight(mm(h))
        d.SetUnits(pcbnew.EDA_UNITS_MILLIMETRES); d.SetPrecision(pcbnew.DIM_PRECISION_X_XX)
        d.SetLineThickness(mm(0.12)); d.SetTextSize(V(1.0, 1.0)); d.SetTextThickness(mm(0.15))
        b.Add(d)

    W, H = x1 - x0, y1 - y0
    dim((x0, y0), (x1, y0), -6)                      # largeur (au-dessus)
    dim((x0, y0), (x0, y1), 7)                       # hauteur (cote a gauche)
    dim((x0, ty), (tx, ty), -4)                      # trou : distance au bord gauche
    dim((tx, y0), (tx, ty), -10)                     # trou : distance au bord haut
    for name, (x, y, o) in OBLONGS.items():
        cx, cy = k(x, y)
        if name == "HAUT":   dim((x0, cy), (cx, cy), 3);  dim((cx, y0), (cx, cy), 4)
        if name == "BAS":    dim((cx, cy), (cx, y1), -4)
        if name == "GAUCHE": dim((x0, cy), (cx, cy), 4)
        if name == "DROITE": dim((cx, cy), (x1, cy), 4); dim((cx, y0), (cx, cy), -4)
    note("EMPLACEMENT RF1 (modulateur d'origine)", x0 + W / 2, y0 - 12, 1.3)
    note("Trou rond D4.8 (NPTH)", tx, ty + 4.2)
    note("4 percages oblongs 1.0 x 3.04 mm (pattes du boitier, a la masse)", x0 + W / 2, y1 + 9, 0.9)
    note("Connecteur RF1 4 broches pas 2.5 mm, 2.64 mm sous le bord bas (hors zone)", x0 + W / 2, y1 + 11, 0.9)
    for i, (x, y) in enumerate(CONN):
        cx, cy = k(x, y)
        c = pcbnew.PCB_SHAPE(b); c.SetShape(pcbnew.SHAPE_T_CIRCLE); c.SetCenter(V(cx, cy)); c.SetEnd(V(cx + 0.65, cy))
        c.SetLayer(pcbnew.Dwgs_User); c.SetWidth(mm(0.12)); b.Add(c)
        note(str(i + 1), cx, cy + 1.6, 0.8)
    pcbnew.SaveBoard(out, b)
    print("RF1 %.2f x %.2f mm ; trou D%.1f a %.2f du bord gauche, %.2f du bord haut" % (W, H, TROU[2], tx - x0, ty - y0))
    for name, (x, y, o) in OBLONGS.items():
        cx, cy = k(x, y); print("oblong %-6s centre a (%.2f ; %.2f) du coin haut-gauche, %s" % (name, cx - x0, cy - y0, "horizontal" if o == "h" else "vertical"))

if __name__ == "__main__":
    main(*sys.argv[1:])
