# SG-1000 → RGB (« SUB P.C.B. CIRCUIT for RGB »)

Transcription KiCad d'un schéma d'origine : décodeur différence de couleur
(R-Y, B-Y, Y) vers RGB, avec séparateur de synchro et alimentation à découpage
TL497 (9 V → ~12 V).

- `sg1000_rgb.kicad_sch` : schéma (format KiCad 7, s'ouvre dans KiCad 8/9)
- `sg1000_rgb.pdf`, `sg1000_rgb_apercu.png` : exports du schéma
- `outils/generer_schema.py` : génère le schéma
- `outils/verifier_netlist.py` : compare la netlist exportée par KiCad au relevé de l'original

Vérification :

```bash
python3 outils/generer_schema.py sg1000_rgb.kicad_sch
kicad-cli sch export netlist -o /tmp/net.net sg1000_rgb.kicad_sch
python3 outils/verifier_netlist.py /tmp/net.net
```

Points interprétés (voir aussi les notes sur le schéma) : rail +V du canal G
connecté malgré l'absence de point sur l'original, R31 = 750 Ω, R30 = 2,7 kΩ,
C7 = 0,47 µF/16 V, R50 = 2,7 kΩ, C5 et C15 sans valeur indiquée.
Transistors TO-92 câblés en E-C-B (2SC945 / 2SA733 / 2SA934).
