# SG-1000 → RGB (« SUB P.C.B. CIRCUIT for RGB »)

Transcription KiCad d'un schéma d'origine : décodeur différence de couleur
(R-Y, B-Y, Y) vers RGB, avec séparateur de synchro et alimentation à découpage
TL497 (9 V → ~12 V).

- `sg1000_rgb.kicad_sch` : schéma (format KiCad 7, s'ouvre dans KiCad 8/9)
- `sg1000_rgb.kicad_pcb` : circuit imprimé (2 couches, 134,5 × 94,9 mm, tout traversant)
- `sg1000_rgb.pdf`, `sg1000_rgb_apercu.png` : exports du schéma
- `rendus/pcb_dessus.png`, `rendus/pcb_dessous.png` : rendus du PCB
- `outils/generer_schema.py` : génère le schéma
- `outils/verifier_netlist.py` : compare la netlist exportée par KiCad au relevé de l'original
- `outils/generer_pcb.py` : placement des empreintes (calqué sur la disposition du schéma),
  export pour Freerouting, puis import du routage et plans de masse
- `outils/rendu_pcb.py` : rendu « réaliste » des deux faces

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

## PCB

![Dessus](rendus/pcb_dessus.png)

- Pistes 0,4 mm, alimentation (GND, 9V, +12V) en 0,8 mm, isolement 0,25 mm, vias 0,8/0,4 mm.
- Plans de masse sur les deux faces, 4 trous de fixation M3.
- Entrées (R-Y, B-Y, Y, 9V, GND) à gauche, sorties (R, G, B, VSYNK, HSYNK, SYNK, GND) à droite.
- Routage automatique Freerouting 2.1 : 0 connexion non routée, 1 via. DRC : aucune erreur
  électrique (restent 2 chevauchements de sérigraphie mineurs autour de C5).
- Empreintes : résistances 1/4 W (pas de 7,62 mm), TO-92 E-C-B, DO-35, DIP-14, ajustables
  Bourns 3386P, condensateurs céramiques disque et chimiques radiaux, selfs radiales 7,8 mm.

Régénérer (KiCad 7, Java 21, Freerouting 2.1) :

```bash
kicad-cli sch export netlist -o /tmp/net.net sg1000_rgb.kicad_sch
python3 outils/generer_pcb.py placer /tmp/net.net sg1000_rgb.kicad_sch sg1000_rgb.kicad_pcb /tmp/board.dsn
java -jar freerouting-2.1.0.jar -de /tmp/board.dsn -do /tmp/board.ses -mp 40 --gui.enabled=false
python3 outils/generer_pcb.py router sg1000_rgb.kicad_pcb /tmp/board.ses
python3 outils/rendu_pcb.py sg1000_rgb.kicad_pcb rendus
```

## Emplacement RF1 (version CMS à venir)

La carte doit tenir à la place du modulateur RF d'origine (RF1, en haut à gauche de la
carte mère). Relevé sur le Gerber de la carte mère (`gabarit_rf1.kicad_pcb`,
`outils/gabarit_rf1.py`, `docs/gabarit_rf1.png`) :

- Zone RF1 : **33,11 × 44,66 mm** (sérigraphie X 30,87…63,98, Y 44,85…89,51 dans le Gerber).
- **Trou rond Ø 4,8 mm** : à 7,33 mm du bord gauche et 17,32 mm du bord haut.
- **4 perçages oblongs 1,0 × 3,04 mm** (pattes du boîtier, reliés à la masse), centres
  depuis le coin haut-gauche : haut (13,64 ; 1,67) horizontal, bas (13,54 ; 44,04)
  horizontal, gauche (1,54 ; 22,86) vertical, droite (31,87 ; 23,01) vertical.
- Connecteur RF1 4 broches, pas de 2,5 mm, à 2,64 mm sous le bord bas (hors zone).
- Bord de la carte mère à 2,72 mm au-dessus de la zone.
