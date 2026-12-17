#!/usr/bin/env python3
"""Empreintes du projet (SG1000_RGB.pretty) : mini-DIN 9 coude, languette de masse oblongue, trou NPTH 4.8."""
import uuid, os
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "SG1000_RGB.pretty")
U = lambda: str(uuid.uuid4())

def line(x1, y1, x2, y2, layer, w):
    return '  (fp_line (start %g %g) (end %g %g) (stroke (width %g) (type solid)) (layer "%s") (tstamp %s))\n' % (x1, y1, x2, y2, w, layer, U())
def rect(x1, y1, x2, y2, layer, w):
    return "".join(line(*a, layer, w) for a in ((x1, y1, x2, y1), (x2, y1, x2, y2), (x2, y2, x1, y2), (x1, y2, x1, y1)))
def head(name, descr, attr="through_hole"):
    return '(footprint "%s" (version 20221018) (generator pcbnew)\n  (layer "F.Cu")\n  (descr "%s")\n  (attr %s)\n' % (name, descr, attr)
def txt(kind, val, x, y, layer, hide=False):
    return '  (fp_text %s "%s" (at %g %g) (layer "%s")%s\n    (effects (font (size 1 1) (thickness 0.15))))\n' % (kind, val, x, y, layer, " hide" if hide else "")
def save(name, s):
    open(os.path.join(OUT, name + ".kicad_mod"), "w").write(s + ")\n")

os.makedirs(OUT, exist_ok=True)
# --- mini-DIN 9 femelle coude ; face avant en y+ (a mettre au ras du bord de carte)
s = head("MiniDIN-9_CUI_MD-90S", "Embase mini-DIN 9 femelle coudee CUI MD-90S (ou equivalent). Face avant cote y+ (bord de carte). "
         "Pastillage compatible avec les deux revisions CUI (avant et apres 03/2022), d'apres la fiche MD-S.")
s += txt("reference", "REF**", 0, -7.6, "F.SilkS") + txt("value", "MiniDIN-9", 0, 0, "F.Fab")
s += rect(-7, -6.15, 7, 6.15, "F.Fab", 0.1) + rect(-7.25, -6.4, 7.25, 6.4, "F.CrtYd", 0.05)
s += line(-7.1, -6.25, 7.1, -6.25, "F.SilkS", 0.12) + line(-7.1, -6.25, -7.1, 6.25, "F.SilkS", 0.12) + line(7.1, -6.25, 7.1, 6.25, "F.SilkS", 0.12)
s += line(-7.1, 6.25, 7.1, 6.25, "F.SilkS", 0.3)
s += '  (fp_text user "AVANT" (at 0 4.8) (layer "F.SilkS")\n    (effects (font (size 0.8 0.8) (thickness 0.12))))\n'
# Pastillage compatible avec les deux revisions CUI (fiche MD-S du 08/05/2022) :
#   avant 03/2022 : rangees a 8.2 / 11.0 mm de la face, masse a 4.85 (fente 2.5 x 1), trous 1.0
#   apres 03/2022 : rangees a 8.5 / 11.0 mm de la face, masse a 4.7 (fente 2.2 x 0.7), trous 0.9
# Face avant en y = +6.15 ; chaque trou est centre entre les deux positions et agrandi (oblong
# pour la rangee avant, qui bouge de 0.3 mm en y).
ANC = {1: (1.5, -2.05), 2: (-0.5, -2.05), 3: (3.85, -2.05), 6: (-3.85, -2.05),
       4: (1.9, -4.85), 5: (0, -4.85), 7: (3.85, -4.85), 8: (-1.9, -4.85), 9: (-3.85, -4.85)}
NOU = {1: (1.3, -2.35), 2: (-0.7, -2.35), 3: (4.0, -2.35), 6: (-4.0, -2.35),
       4: (2.0, -4.85), 5: (0, -4.85), 7: (4.0, -4.85), 8: (-2.0, -4.85), 9: (-4.0, -4.85)}
for n in sorted(ANC):
    x = (ANC[n][0] + NOU[n][0]) / 2; y = (ANC[n][1] + NOU[n][1]) / 2
    forme = "rect" if n == 1 else "oval"
    if n in (1, 2, 3, 6):    # rangee avant : trou oblong 1.1 x 1.45 (vertical)
        s += '  (pad "%d" thru_hole %s (at %g %g) (size 1.6 1.95) (drill oval 1.1 1.45) (layers "*.Cu" "*.Mask") (tstamp %s))\n' % (n, forme, x, y, U())
    else:                    # rangee arriere : trou rond 1.15, pastille 1.5 (couronne 0.175)
        s += '  (pad "%d" thru_hole %s (at %g %g) (size 1.5 1.5) (drill 1.15) (layers "*.Cu" "*.Mask") (tstamp %s))\n' % (n, "rect" if n == 1 else "circle", x, y, U())
s += '  (pad "SH" thru_hole oval (at 0 1.375) (size 3.6 2.0) (drill oval 2.6 1.2) (layers "*.Cu" "*.Mask") (tstamp %s))\n' % U()
save("MiniDIN-9_CUI_MD-90S", s)
# --- languette de masse dans les encoches oblongues de la carte mere
s = head("Languette_GND_Oblong_1.0x3.04", "Trou oblong metallise 1.0 x 3.04 mm aligne sur les encoches de masse du bloc RF1 de la SG-1000")
s += txt("reference", "REF**", 0, -2.8, "F.SilkS", True) + txt("value", "GND", 0, 2.8, "F.Fab")
s += '  (pad "1" thru_hole oval (at 0 0) (size 3.84 1.8) (drill oval 3.04 1) (layers "*.Cu" "*.Mask") (tstamp %s))\n' % U()
s += rect(-2.2, -1.15, 2.2, 1.15, "F.CrtYd", 0.05)
save("Languette_GND_Oblong_1.0x3.04", s)
# --- pastille CMS pour fil soude a la main (alignee au ras du bord de carte, cote y+)
s = head("Pastille_Fil_1.5x2.5", "Pastille CMS 1.5 x 2.5 mm pour fil soude a la main, pas de 2.5 mm", "smd")
s += txt("reference", "REF**", 0, -2.2, "F.SilkS", True) + txt("value", "FIL", 0, 2.2, "F.Fab")
s += '  (pad "1" smd rect (at 0 0) (size 1.5 2.5) (layers "F.Cu" "F.Mask") (tstamp %s))\n' % U()
s += rect(-0.95, -1.45, 0.95, 1.45, "F.CrtYd", 0.05)
save("Pastille_Fil_1.5x2.5", s)
# --- trou de fixation (vis) metallise 4.8 mm, couronne de masse 8 mm sur les deux faces
s = head("Trou_Vis_4.8mm_GND", "Trou de fixation metallise 4.8 mm (vis traversant la carte mere SG-1000), couronne 8 mm reliee a la masse, place libre 9 mm pour la tete")
s += txt("reference", "REF**", 0, -5.2, "F.SilkS", True) + txt("value", "Vis", 0, 5.2, "F.Fab", True)
s += '  (pad "1" thru_hole circle (at 0 0) (size 8 8) (drill 4.8) (layers "*.Cu" "*.Mask") (tstamp %s))\n' % U()
s += '  (fp_circle (center 0 0) (end 4.5 0) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd") (tstamp %s))\n' % U()
s += '  (fp_circle (center 0 0) (end 4.5 0) (stroke (width 0.05) (type solid)) (fill none) (layer "B.CrtYd") (tstamp %s))\n' % U()
save("Trou_Vis_4.8mm_GND", s)
# --- trou non metallise 4.8 mm
s = head("Trou_NPTH_4.8mm", "Trou non metallise 4.8 mm (en face du trou de la carte mere SG-1000)", "exclude_from_pos_files exclude_from_bom")
s += txt("reference", "REF**", 0, -3.5, "F.SilkS", True) + txt("value", "Trou 4.8", 0, 3.5, "F.Fab", True)
s += '  (pad "" np_thru_hole circle (at 0 0) (size 4.8 4.8) (drill 4.8) (layers "*.Cu" "*.Mask") (tstamp %s))\n' % U()
s += '  (fp_circle (center 0 0) (end 2.9 0) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd") (tstamp %s))\n' % U()
s += '  (fp_circle (center 0 0) (end 2.7 0) (stroke (width 0.12) (type solid)) (fill none) (layer "F.SilkS") (tstamp %s))\n' % U()
save("Trou_NPTH_4.8mm", s)
print("empreintes ecrites dans", os.path.normpath(OUT))
