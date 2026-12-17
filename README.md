# SG-1000 → RGB (« SUB P.C.B. CIRCUIT for RGB »)

Transcription KiCad d'un schéma d'origine : décodeur différence de couleur
(R-Y, B-Y, Y) vers RGB, avec séparateur de synchro et alimentation à découpage
TL497 (9 V → ~12 V).

Principe : on remplace le TMS9918 d'origine (sortie composite) par un TMS9928, qui sort
Y, R-Y et B-Y ; cette carte, posée à la place du modulateur RF1, les décode en RGB pour une
prise mini-DIN 9 type Mega Drive 2. Pas de composite (broche 4 non câblée).

- `sg1000_rgb.kicad_sch` : schéma (format KiCad 7, s'ouvre dans KiCad 8/9)
- `sg1000_rgb.kicad_pcb` : circuit imprimé CMS 2 couches, 33,11 × 45,66 mm, à la place du modulateur RF1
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
C7 = 0,47 µF/16 V, R50 = 2,7 kΩ, C1, C3, C5 et C15 **non montés** (DNP) : vérifié sur la carte RGB d'origine d'un SC-3000 ; leurs empreintes restent sur le PCB, exclues de la BOM et du fichier de placement.
Transistors en SOT-23 (B=1, E=2, C=3), équivalents CMS des 2SC945 / 2SA733 / 2SA934.

## PCB CMS (emplacement RF1)

> **Routage terminé** : DRC KiCad sans erreur électrique (0 liaison manquante, 0 défaut
> d'isolement, 0 défaut cuivre/bord, 0 piste orpheline). Restent le contact des courtyards
> GND2/J16 (0,06 mm, pastilles à 0,47 mm) et le contour du mini-DIN qui déborde du bord (voulu).

- Carte **33,11 × 45,66 mm**, 2 couches, composants **sur les deux faces** : la zone RF1
  relevée (33,11 × 44,66 mm), rallongée de 1 mm en bas pour que la pastille de l'encoche
  basse tienne dans le contour.
- **4 trous oblongs métallisés 1,0 × 3,04 mm (masse)** alignés sur les encoches de la carte mère :
  on y soude des languettes (ou des queues de composant / du fil rigide) qui traversent la
  carte mère, ce qui donne la fixation et la masse.
- **Trou Ø 4,8 mm** en face de celui de la carte mère, entouré d'une **zone interdite Ø 9 mm
  sur les deux faces** (ni composant, ni piste, ni via, ni cuivre) pour la vis / colonnette
  du boîtier. Cercle sérigraphié des deux côtés.
- **Mini-DIN 9 femelle coudé** (CUI MD-90S ou équivalent) en haut à gauche, **dans l'axe de la
  cinch antenne d'origine** (traits de sérigraphie de RF1 à 2,63 et 10,67 mm du bord gauche :
  axe à 6,65 mm), face avant 2,2 mm au-delà du bord arrière comme la cinch. Le trou du
  boîtier sera peut-être à agrandir (~10 mm). La pastille de masse GND1 est en partie sous le
  corps du DIN : **souder son fil avant de monter le DIN**.
  **brochage Mega Drive 2** : 1 B, 2 +5V, 3 G, 4 CVBS, 5 CSYNC, 6 audio mono, 7 R,
  8 audio G, 9 audio D, blindage = masse. L'audio mono est envoyée sur 6, 8 et 9.
  Le brochage vient du schéma du projet 9DIN2VGA. L'empreinte MD-90S accepte **les deux
  révisions CUI** (avant et après 03/2022, voir `docs/fiches_techniques/CUI_MD-90S_mini_DIN.pdf`) :
  trous oblongs sur la rangée avant et la languette de masse, trous de 1,15 mm à l'arrière.
- **6 pastilles à souder (fils), alignées sur le bord bas**, 1,5 × 2,5 mm, nom en
  sérigraphie. De gauche à droite : **AUDIO** à l'aplomb de la broche 4 de RF1, **9V** (vers
  IC1, juste au-dessus), **+5V** à l'aplomb de la broche 2 de RF1, puis **R-Y, B-Y, Y**
  (sorties du TMS9928), près de leurs composants. Les broches 1 (commutateur de canal) et 3
  (vidéo RF) de RF1 ne servent pas. La masse passe par les 4 languettes, pas de pastille GND.
  L'audio est câblée vers le mini-DIN (broches 6, 8 et 9), le +5 V vers la broche 2.
  La broche 4 (CVBS) n'est pas câblée.
- **J7 / J8** (« VSYNK » / « HSYNK » sur le schéma d'origine) ne sont pas des synchros : ce
  sont les niveaux de commutation Péritel, +12 V (broche 8, commutation lente) et environ 1 V
  sur 75 Ω via R42/R43 (broche 16, blanking RVB). Avec le mini-DIN MD2 ils ne servent pas
  (le câble les fabrique à partir du +5 V de la broche 2) : simples pastilles de test,
  sérigraphiées « +I2V » et « BLK » (la valeur garde le nom d'origine, sur la couche Fab).
- **Sérigraphie** en police TrueType **Maru PCB Carte Bold**, les chiffres 1 et 0 écrits
  I et O (« SG-IOOO RGB »). Le rendu de chaque texte est enregistré dans le fichier PCB
  (`render_cache`), donc la carte s'affiche et se fabrique même sans la police installée ;
  pour modifier les textes dans KiCad, installer la police sur le poste.
- Face dessus : mini-DIN, alimentation TL497 (SOIC-14, 2 selfs Bourns SRN4018 220 µH,
  2 chimiques 220 µF/16 V 6,3 × 7,7 mm, même empreinte que les 6,3 × 5,4 introuvables en 16 V), ajustables Bourns 3314J, séparateur de synchro.
  Face dessous : canaux R, G, B (0603, SOT-23, SOD-323) — rien de plus haut que ~1,1 mm.
- Équivalences CMS : 2SC945 → MMBT3904, 2SA733 → MMBT3906, 2SA934 → SS8550,
  1SSA136 → 1N4148WS, RD6.2 → BZT52C6V2S (pièces basic / preferred JLCPCB, voir `outils/lcsc.csv`),
  TL497CN → TL497ACD (à souder soi-même : épuisé chez LCSC), C7 0,47 µF en céramique 0603.
  VR2/VR3 : 500 Ω (3314J-1-501E), le 470 Ω n'existe pas en 3314J. Brochage SOT-23 : B=1, E=2, C=3.
- Règles : pistes 0,15 mm (alimentation 0,3 mm), isolement 0,13 mm, vias 0,5/0,25 mm,
  cuivre–bord 0,25 mm (dans les capacités standard JLCPCB / PCBWay en 2 couches),
  plans de masse sur les deux faces avec vias de couture. Repères sur les couches Fab
  (plan de montage).
- Les deux 220 µF (C10, C11, sur le +12 V comme J7) sont en bas à gauche ; les trois
  ajustables (VR1–VR3) en haut à droite, à côté du mini-DIN.
- Empreintes du projet : `SG1000_RGB.pretty` (générées par `outils/generer_empreintes.py`).

Régénérer (KiCad 7, Java 21, Freerouting 1.9 sous Xvfb) :

```bash
kicad-cli sch export netlist -o /tmp/net.net sg1000_rgb.kicad_sch
python3 outils/generer_pcb.py placer /tmp/net.net sg1000_rgb.kicad_sch sg1000_rgb.kicad_pcb /tmp/board.dsn
sed -i 's/Ω/R/g' /tmp/board.dsn
```

```bash
xvfb-run -a java -jar freerouting-1.9.0.jar -de /tmp/board.dsn -do /tmp/board.ses -mp 100
```

```bash
python3 outils/generer_pcb.py router sg1000_rgb.kicad_pcb /tmp/board.ses
```

```bash
python3 outils/rendu_pcb.py sg1000_rgb.kicad_pcb rendus
```

Freerouting route aussi la masse (pas de `-inc Masse`) : toutes les pastilles de masse sont
reliées par des pistes, les plans de masse ne font que compléter. Freerouting 1.9 bloque si
le DSN contient « Ω » (d'où le `sed`). Freerouting 2.1 n'est pas utilisable ici : il recharge
en cours de route d'anciennes versions de la carte et écrit un SES où des nets entiers
manquent. L'étape `router` supprime les résidus signalés par le DRC, complète les liaisons
restantes avec `outils/reparer_routage.py` (routeur A* sur grille de 0,1 mm, avec
arrachage/reroutage des nets voisins si besoin), pose les plans de masse et les vias de
couture, puis applique la police de sérigraphie.

La version précédente, tout traversant (134,5 × 94,9 mm), est dans l'historique git (commit 6ecc655).

## Relevé de l'emplacement RF1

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

## Fabrication JLCPCB

`python3 outils/fabrication.py sg1000_rgb.kicad_pcb fabrication` génère dans `fabrication/` :

- `gerber_sg1000_rgb.zip` : Gerber + perçages (2 couches, 1,6 mm) ;
- `bom_complet.csv` / `cpl_complet.csv` : assemblage des deux faces ;
- `bom_dessous.csv` / `cpl_dessous.csv` : assemblage d'une seule face (option Economic, moins cher),
  le reste est listé dans `a_souder_soi_meme.csv`.

Le TL497 (IC1) n'est jamais monté par JLCPCB : il est fourni et soudé à la main. C1, C3, C5 et C15
ne sont pas montés. **Vérifier les rotations dans l'aperçu JLCPCB** avant de valider (les
transistors SOT-23, IC1 et le DIN sont les plus susceptibles d'être tournés).
