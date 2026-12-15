#!/usr/bin/env python3
"""Compare la netlist exportee par kicad-cli a la netlist attendue (relevee a la main sur l'original)."""
import re, sys

E = {
 "VCC": "R50.1 C12.1 R5.1 R6.1 R8.1 TR4.3 C13.1 R15.1 R17.1 R19.1 TR8.3 C14.1 R24.1 TR10.2 R30.1 R32.1 R34.1 "
        "TR14.3 TR15.3 R40.1 R42.1 J7.1 D8.1 D9.1 R47.2 C10.1 C11.1",
 "GND": "C12.2 VR1.3 R4.2 VR2.2 C1.2 R7.2 R10.2 C13.2 R14.2 VR3.2 C3.2 R18.2 R21.2 C14.2 R25.2 C15.2 R26.2 "
        "R27.1 R31.2 C5.2 R33.2 R36.2 R37.2 R38.2 R39.2 R41.2 R43.2 J11.1 J12.1 R46.2 IC1.2 C9.2 IC1.4 IC1.5 "
        "TR17.2 IC1.8 C10.2 C11.2 J13.SH",
 "9V": "J10.1 R44.1 R45.1 IC1.14",
 "a": "R50.2 VR1.1", "VR1W": "VR1.2 R1.1 R11.1",
 "R-Y": "J1.1 R4.1 R2.1 R22.1", "B-Y": "J2.1 R14.1 R12.1 R23.1",
 "Y": "J3.1 R37.1 R3.1 R13.1 R29.1 C7.2",
 "SYNK": "TR16.2 R41.1 J13.5", "HSYNK": "R42.2 R43.1 J8.1",
 "c7": "C7.1 R38.1 TR15.1", "t15c": "TR15.2 R39.1 TR16.1", "t16e": "TR16.3 R40.2",
 "t9b": "R22.2 R23.2 TR9.1", "t9c": "R24.2 TR9.2 TR10.1", "t9e": "TR9.3 D5.2", "d5k": "D5.1 R25.1 C15.1",
 "t10e": "TR10.3 R26.1 R28.1", "t11b": "R28.2 R27.2 R29.2 TR11.1", "t11c": "R30.2 TR11.2 TR12.1",
 "t11e": "TR11.3 D6.2", "d6k": "D6.1 R31.1 C5.1", "t12c": "R32.2 TR12.2 TR13.1", "t12e": "TR12.3 R33.1",
 "t13c": "R34.2 TR13.2 TR14.1", "t13e": "TR13.3 C6.1 D7.1", "gout": "TR14.2 C6.2 D7.2 R35.1 R36.1",
 "gpad": "R35.2 J13.3",
 "+5V": "J13.2 J14.1", "CVBS": "J13.4 J15.1", "AUDIO": "J13.6 J13.8 J13.9 J16.1",
 "r13": "R44.2 R45.2 L1.1 L2.1 IC1.13", "sw": "L1.2 L2.2 R48.1 D8.2 D9.2 TR17.3",
 "t17b": "R48.2 IC1.10 TR17.1", "fb": "IC1.1 R46.1 R47.1 C8.2", "p12": "IC1.12 C8.1", "p3": "IC1.3 C9.1",
}
for pre, m in (("r", dict(b="R1", i="R2", y="R3", q1="TR1", rc1="R5", d="D1", re1="R49", vr="VR2", ce="C1",
                          rc2="R6", q2="TR2", re2="R7", rc3="R8", q3="TR3", q4="TR4", cz="C2", dz="D2", rs="R9",
                          rl="R10", j="J13.7")),
               ("b", dict(b="R11", i="R12", y="R13", q1="TR5", rc1="R15", d="D3", re1="R16", vr="VR3", ce="C3",
                          rc2="R17", q2="TR6", re2="R18", rc3="R19", q3="TR7", q4="TR8", cz="C4", dz="D4", rs="R20",
                          rl="R21", j="J13.1"))):
    g = lambda s: s.format(**m)
    E[pre + "q1b"] = g("{b}.2 {i}.2 {y}.2 {q1}.1")
    E[pre + "q1c"] = g("{rc1}.2 {q1}.2 {q2}.1")
    E[pre + "q1e"] = g("{q1}.3 {d}.2")
    E[pre + "dk"] = g("{d}.1 {re1}.1 {ce}.1")
    E[pre + "vr"] = g("{re1}.2 {vr}.1")
    E[pre + "q2c"] = g("{rc2}.2 {q2}.2 {q3}.1")
    E[pre + "q2e"] = g("{q2}.3 {re2}.1")
    E[pre + "q3c"] = g("{rc3}.2 {q3}.2 {q4}.1")
    E[pre + "q3e"] = g("{q3}.3 {cz}.1 {dz}.1")
    E[pre + "out"] = g("{q4}.2 {cz}.2 {dz}.2 {rs}.1 {rl}.1")
    E[pre + "pad"] = g("{rs}.2 {j}")

def _tr(t):   # transistors SOT-23 : notation interne 1=B 2=C 3=E -> fichier B=1, E=2, C=3
    r, n = t.rsplit(".", 1)
    return "%s.%s" % (r, {"2": "3", "3": "2"}.get(n, n)) if r.startswith("TR") else t
exp = {frozenset(_tr(t) for t in v.split()) for v in E.values()}
txt = open(sys.argv[1]).read()
got = set(); names = {}
for m in re.finditer(r'\(net \(code "?\d+"?\) \(name "([^"]*)"\)(.*?)\)\s*(?=\(net |\)\s*\)\s*$)', txt, re.S):
    nodes = frozenset("%s.%s" % (a, b) for a, b in re.findall(r'\(node \(ref "([^"]+)"\) \(pin "([^"]+)"\)', m.group(2)))
    nodes = frozenset(n for n in nodes if not n.startswith("#"))
    if len(nodes) >= 1:
        got.add(nodes); names[nodes] = m.group(1)
got_multi = {n for n in got if len(n) > 1 or any(n <= e for e in exp)}
ok = True
for e in sorted(exp, key=lambda s: sorted(s)):
    if e not in got:
        ok = False
        print("MANQUANT/DIFFERENT :", sorted(e))
        for g in got:
            if g & e and g != e: print("    trouve :", names[g], sorted(g))
for g in got:
    if g not in exp and not (len(g) == 1 and list(g)[0] in ("IC1.6", "IC1.7", "IC1.9", "IC1.11")):
        ok = False
        print("INATTENDU :", names[g], sorted(g))
print("NETLIST IDENTIQUE" if ok else "ECARTS TROUVES", "(%d nets attendus, %d exportes)" % (len(exp), len(got)))
