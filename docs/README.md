# Documentation

Documents de référence du projet SG-1000 → RGB.

## schemas/
- `sub_pcb_circuit_for_rgb_original.png` : schéma d'origine dessiné à la main, « SUB P.C.B. CIRCUIT for RGB ». C'est la source de `sg1000_rgb.kicad_sch` (seule différence : R50 = 2,7 kΩ).
- `sg1000_rgb_schema_kicad.pdf` : le schéma KiCad refait (`sg1000_rgb.kicad_sch`) exporté en PDF (A3, vectoriel).
- Schémas SG-1000 d'Enri : http://www43.tok2.com/home/cmpslv/ (rubrique Sega). Le site ne répondait pas au moment de la constitution de ce dossier, ils ne sont donc pas copiés ici.

## fiches_techniques/
- `TI_TMS9918A_TMS9928A_TMS9929A_VDP_data_manual.pdf` : manuel Texas Instruments des VDP (scan, 104 pages). Le TMS9928A sort Y / R-Y / B-Y au lieu du composite du TMS9918A.
  Source : https://www.cs.columbia.edu/~sedwards/papers/TMS9918.pdf
- `CUI_MD-90S_mini_DIN.pdf` : fiche technique CUI du mini-DIN 9 MD-90S (deux brochages : avant et après 03/2022). Source : LCSC C7301302.
- `TI_VDP_programmers_guide.pdf` : guide du programmeur des VDP TI.
  Source : http://map.grauw.nl/

## carte_mere/
- `SG1000_avec_straps_gerber_v3.zip` : Gerber de la carte mère SG-1000 redessinée (DocteurPCB 2026, simple face). Ce sont les cotes utilisées pour l'emplacement RF1.
- `apercu_carte_mere.png`, `zone_rf1.png` : rendus du Gerber, la carte entière et un zoom sur RF1.
- `scan_sg1000_cote_composants.jpg` : scan de la carte mère SG-1000 d'origine, côté composants. Mesures RF1 : cadre 33,1 × 44,9 mm, traits de la cinch à 2,65 et 10,79 mm du bord gauche, trou de vis Ø 4,8 vers (7,5 ; 17,1) : concordent avec le Gerber à ~0,2 mm. Sur la carte mère SC-3000 (voir photos), pas de trou de vis et cinch ~1,6 mm plus à droite.
- `../gabarit_rf1.png` : gabarit de la carte RGB superposé à la zone RF1.

Brochage du connecteur RF1 d'origine : 1 commutateur de canal (non utilisé), 2 +5 V, 3 vidéo RF (non utilisée), 4 audio.

## Connecteur mini-DIN 9 Mega Drive 2
Brochage (vue côté soudure de la fiche femelle) : 1 B, 2 +5 V, 3 G, 4 CVBS (non câblé), 5 CSYNC, 6 audio mono, 7 R, 8 audio G, 9 audio D, blindage GND.
Référence : https://consolesunleashed.com (image non reproduite ici pour des raisons de droits ; attention, les étiquettes audio G/D y sont inversées sur la vue de dessous).
Embase : CUI MD-90S ou Kycon KMDGX-9S-BS.

## photos_carte_rgb_origine/
Carte RGB d'origine (« SUB P.C.B. ») montée sur la carte mère, à la place du modulateur RF.
- `carte_rgb_vue_ensemble.jpg`, `carte_rgb_vue_rapprochee.jpg` : photos du projet (exemplaire version France).
- `net_carte_rgb_face_composants.jpg`, `net_cn7_cn8_vr1_vr2.jpg`, `net_carte_mere_complete.jpg` : photos trouvées sur internet (source non identifiée), autre exemplaire.

Constats : C1, C3 et C5 non montés sur les deux exemplaires ; pas de C15 sérigraphié. D'où le marquage DNP dans le schéma.
Un exemplaire a les deux selfs axiales L1/L2, l'autre une seule self grise.

Les documents tiers (Texas Instruments, Enri, consolesunleashed, photos trouvées sur internet) restent la propriété de leurs auteurs.
