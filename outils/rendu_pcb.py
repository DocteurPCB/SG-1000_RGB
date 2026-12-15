#!/usr/bin/env python3
"""Rendu 'realiste' du PCB (vue dessus / dessous) a partir des couches exportees par kicad-cli.

  rendu_pcb.py <carte.kicad_pcb> <dossier_sortie>

Necessite kicad-cli, node + playwright (pour rasteriser les SVG) et Pillow."""
import os, subprocess, sys, tempfile
from PIL import Image, ImageChops, ImageFilter

PX_PER_MM = 20
JS = r"""
const { chromium } = require('playwright'); const fs = require('fs');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage();
  for (const [src, dst, w, h] of JSON.parse(process.argv[2])) {
    await p.setViewportSize({width: w, height: h});
    let svg = fs.readFileSync(src, 'utf8');
    await p.setContent('<html><body style="margin:0;background:#fff">' + svg + '</body></html>');
    await p.evaluate(([w, h]) => { const s = document.querySelector('svg');
      s.setAttribute('width', w); s.setAttribute('height', h); }, [w, h]);
    await p.screenshot({path: dst});
  }
  await b.close();
})();
"""

def main(pcb, outdir):
    import pcbnew
    bb = pcbnew.LoadBoard(pcb).GetBoardEdgesBoundingBox()
    W = round(pcbnew.ToMM(bb.GetWidth()) * PX_PER_MM); H = round(pcbnew.ToMM(bb.GetHeight()) * PX_PER_MM)
    tmp = tempfile.mkdtemp()
    layers = ["Edge.Cuts", "F.Cu", "B.Cu", "F.Mask", "B.Mask", "F.SilkS", "B.SilkS"]
    jobs = []
    for mirror in (False, True):
        for L in layers:
            svg = os.path.join(tmp, "%s%s.svg" % (L, "_m" if mirror else ""))
            cmd = ["kicad-cli", "pcb", "export", "svg", "--black-and-white", "--page-size-mode", "2",
                   "--exclude-drawing-sheet", "--drill-shape-opt", "2", "-l", L + ",Edge.Cuts", "-o", svg, pcb]
            if mirror: cmd.insert(4, "--mirror")
            subprocess.run(cmd, check=True, capture_output=True)
            jobs.append([svg, svg[:-4] + ".png", W, H])
    js = os.path.join(tmp, "r.js"); open(js, "w").write(JS)
    import json
    subprocess.run(["node", js, json.dumps(jobs)], check=True)

    def mask(name, mirror):   # noir dans le SVG -> 255
        im = Image.open(os.path.join(tmp, "%s%s.png" % (name, "_m" if mirror else ""))).convert("L")
        return ImageChops.invert(im).point(lambda v: 255 if v > 100 else 0)

    for mirror, side, other in ((False, "F", "B"), (True, "B", "F")):
        edge = mask("Edge.Cuts", mirror)
        cu = ImageChops.subtract(mask(side + ".Cu", mirror), edge)
        cu_back = ImageChops.subtract(mask(other + ".Cu", mirror), edge)
        opening = ImageChops.subtract(mask(side + ".Mask", mirror), edge)
        silk = ImageChops.subtract(mask(side + ".SilkS", mirror), edge)
        holes = ImageChops.subtract(opening, cu)            # trou = ouverture sans cuivre
        img = Image.new("RGB", (W, H), (20, 70, 35))          # vernis sur FR4
        img.paste((16, 58, 30), mask=cu_back.filter(ImageFilter.GaussianBlur(1.5)).point(lambda v: v // 3))
        img.paste((44, 120, 58), mask=cu)                     # cuivre sous vernis
        img.paste((214, 175, 70), mask=opening)               # pastilles dorees
        img.paste((235, 235, 225), mask=silk)                 # serigraphie
        img.paste((30, 30, 30), mask=holes)                   # percages
        img.paste((10, 10, 10), mask=edge)                    # contour
        out = os.path.join(outdir, "pcb_%s.png" % ("dessus" if side == "F" else "dessous"))
        img.save(out); print(out)

if __name__ == "__main__":
    main(*sys.argv[1:])
