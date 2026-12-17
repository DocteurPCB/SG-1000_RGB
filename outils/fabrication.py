#!/usr/bin/env python3
"""Fichiers de fabrication JLCPCB (KiCad 7).

    python3 outils/fabrication.py sg1000_rgb.kicad_pcb fabrication

Produit dans le dossier de sortie :
  gerber_sg1000_rgb.zip            Gerber + percage (a charger tel quel chez JLCPCB)
  bom_complet.csv, cpl_complet.csv  assemblage des deux faces (PCBA Standard)
  bom_dessous.csv, cpl_dessous.csv  assemblage de la face dessous seulement (PCBA Economic) :
                                    les composants du dessus sont a souder soi-meme
  a_souder_soi_meme.csv            ce qui n'est pas monte par JLCPCB dans la variante choisie

Les references LCSC viennent de outils/lcsc.csv (cle : valeur + nom d'empreinte).
Exclus de l'assemblage : composants non montes (DNP), pastilles a fil, languettes, trou,
et le TL497 (epuise chez LCSC, fourni et soude par l'utilisateur).
Les rotations sont celles de KiCad : les verifier dans l'apercu 3D de JLCPCB avant de valider
(les composants polarises : transistors, diodes, chimiques, TL497, mini-DIN).
"""
import csv, os, subprocess, sys, zipfile, collections
import pcbnew

ICI = os.path.dirname(os.path.abspath(__file__))
COUCHES = "F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts"
HORS_JLC = {"C2071303"}   # TL497 : a souder soi-meme


def gerbers(pcbf, out):
    g = os.path.join(out, "gerber")
    os.makedirs(g, exist_ok=True)
    for f in os.listdir(g):
        os.remove(os.path.join(g, f))
    subprocess.run(["kicad-cli", "pcb", "export", "gerbers", "--layers", COUCHES, "--subtract-soldermask",
                    "-o", g + "/", pcbf], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["kicad-cli", "pcb", "export", "drill", "--format", "excellon", "--excellon-units", "mm",
                    "--excellon-separate-th", "--generate-map", "--map-format", "gerberx2",
                    "-o", g + "/", pcbf], check=True, stdout=subprocess.DEVNULL)
    z = os.path.join(out, "gerber_sg1000_rgb.zip")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(os.listdir(g)):
            zf.write(os.path.join(g, f), f)
    return z, sorted(os.listdir(g))


def composants(pcbf):
    lcsc = {(r["valeur"], r["empreinte"]): r for r in csv.DictReader(open(os.path.join(ICI, "lcsc.csv"), encoding="utf-8"))}
    board = pcbnew.LoadBoard(pcbf)
    ox = board.GetDesignSettings().GetAuxOrigin()
    bb = board.GetBoardEdgesBoundingBox()
    x0, y1 = bb.GetX(), bb.GetBottom()     # origine des coordonnees : coin bas-gauche de la carte
    res, ignores, inconnus = [], [], []
    for fp in board.GetFootprints():
        ref, val = fp.GetReference(), fp.GetValue()
        emp = fp.GetFPID().GetLibItemName().wx_str()
        if fp.GetAttributes() & pcbnew.FP_EXCLUDE_FROM_BOM or emp.startswith(("Pastille", "Languette", "Trou")):
            ignores.append(ref); continue
        r = lcsc.get((val.replace("Ω", ""), emp))
        if r is None:
            inconnus.append((ref, val, emp)); continue
        p = fp.GetPosition()
        res.append(dict(ref=ref, val=val, emp=emp, lcsc=r["lcsc"], fab=r["reference_fabricant"],
                        type=r["type_jlc"], face="Bottom" if fp.IsFlipped() else "Top",
                        x=pcbnew.ToMM(p.x - x0), y=pcbnew.ToMM(y1 - p.y), rot=fp.GetOrientationDegrees() % 360))
    if inconnus:
        sys.exit("composants sans reference LCSC : %s" % inconnus)
    return res


def ecrire(out, nom, liste):
    groupes = collections.OrderedDict()
    for c in sorted(liste, key=lambda c: (c["lcsc"], c["ref"])):
        groupes.setdefault((c["val"], c["emp"], c["lcsc"]), []).append(c["ref"])
    with open(os.path.join(out, "bom_%s.csv" % nom), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for (val, emp, code), refs in groupes.items():
            w.writerow([val, ",".join(sorted(refs, key=lambda r: (r.rstrip("0123456789"), int(r[len(r.rstrip("0123456789")):] or 0)))), emp, code])
    with open(os.path.join(out, "cpl_%s.csv" % nom), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for c in sorted(liste, key=lambda c: c["ref"]):
            w.writerow([c["ref"], "%.3fmm" % c["x"], "%.3fmm" % c["y"], c["face"], "%g" % c["rot"]])
    return len(groupes)


def main(pcbf, out):
    os.makedirs(out, exist_ok=True)
    z, fichiers = gerbers(pcbf, out)
    tout = composants(pcbf)
    jlc = [c for c in tout if c["lcsc"] not in HORS_JLC]
    dessous = [c for c in jlc if c["face"] == "Bottom"]
    n1 = ecrire(out, "complet", jlc)
    n2 = ecrire(out, "dessous", dessous)
    soi = [c for c in tout if c["lcsc"] in HORS_JLC or c["face"] == "Top"]
    with open(os.path.join(out, "a_souder_soi_meme.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Repere", "Valeur", "Empreinte", "LCSC", "Reference fabricant", "Remarque"])
        for c in sorted(soi, key=lambda c: c["ref"]):
            w.writerow([c["ref"], c["val"], c["emp"], c["lcsc"], c["fab"],
                        "toujours a souder soi-meme" if c["lcsc"] in HORS_JLC else "seulement en variante dessous"])
    ext = lambda L: len({c["lcsc"] for c in L if c["type"] == "extended"})
    print("gerber : %s (%d fichiers)" % (z, len(fichiers)))
    print("complet : %d composants, %d references, %d extended" % (len(jlc), n1, ext(jlc)))
    print("dessous : %d composants, %d references, %d extended" % (len(dessous), n2, ext(dessous)))
    print("a souder soi-meme (variante dessous) : %d" % len(soi))


if __name__ == "__main__":
    main(*sys.argv[1:3])
