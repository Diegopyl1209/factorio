#!/usr/bin/env python3
"""Experimentos del informe: tamaño de subgrafos, nodos inactivos, contraste con LP,
contraste con búsqueda exhaustiva y tiempos."""
import time, math, itertools, collections
from fractions import Fraction as F
from planificador import *

g = Grafo("datos_factorio.json")
ALFA = F(1, 2)
c = costo_maquinas(g, ALFA)

OBJ = [("electronic-circuit", 60), ("solid-fuel", 60), ("plastic-bar", 120),
       ("advanced-circuit", 60), ("sulfur", 60), ("chemical-science-pack", 60),
       ("production-science-pack", 60), ("utility-science-pack", 60), ("satellite", 1),
       ("nuclear-fuel", 1)]

def n_combos(ps):
    """Número de elecciones sigma posibles en el subgrafo (producto de alternativas)."""
    return math.prod(len(g.prod[p]) for p in ps if p not in g.crudas)

print("== Grafo completo:", g.tamano())
t0 = time.perf_counter(); pi, rho, sigma, kappa = precios(g, c); tdp = time.perf_counter() - t0
print(f"DP de precios sobre todo el grafo: {tdp*1000:.1f} ms")

print("\n== Subgrafos y nodos inactivos")
print(f"{'objetivo':26s}{'prod.alc':>9s}{'rec.alc':>8s}{'prod.act':>9s}{'rec.act':>8s}{'prod.inact':>11s}{'rec.inact':>10s}{'combos':>12s}")
filas = {}
for obj, T in OBJ:
    ps, rs = g.ancestros(obj)
    plan = planificar(g, obj, T, ALFA)
    ra = set(plan["recetas"])
    # productos activos: los que tienen demanda positiva en el plan (incluye materias primas usadas)
    pa = {p for p, d in plan["demanda"].items() if d > 0} | {obj}
    print(f"{obj:26s}{len(ps):9d}{len(rs):8d}{len(pa):9d}{len(ra):8d}{len(ps)-len(pa):11d}{len(rs)-len(ra):10d}{n_combos(ps):12.3g}")
    filas[obj] = (ps, rs, pa, ra, plan)

print("\n== Contraste con LP (cota inferior fraccionaria que acredita subproductos)")
print(f"{'objetivo':26s}{'DP entero':>10s}{'DP fracc.':>10s}{'cota DP':>9s}{'LP':>9s}{'ent/LP':>8s}{'t DP ms':>9s}{'t LP ms':>9s}")
for obj, T in OBJ:
    t0 = time.perf_counter(); plan = planificar(g, obj, T, ALFA); t1 = (time.perf_counter() - t0) * 1000
    lp = lp_referencia(g, obj, T, ALFA)
    print(f"{obj:26s}{float(plan['costo']):10.3f}{float(plan['fraccionario']):10.3f}{float(plan['cota_inferior']):9.3f}{lp['costo']:9.3f}{float(plan['costo'])/lp['costo']:8.3f}{t1:9.1f}{lp['t']*1000:9.1f}")

# ---------- búsqueda exhaustiva sobre sigma (oráculo) ----------
def exhaustivo(obj, T, limite=300000):
    """Enumera todas las elecciones sigma de los productos necesarios y evalúa cada una
    con 'evaluar'. Devuelve (mejor costo entero, nº de elecciones evaluadas) o None si excede."""
    ps, rs = g.ancestros(obj)
    libres = sorted(p for p in ps if p not in g.crudas)
    if n_combos(ps) > limite: return None
    mejor, cnt = None, 0
    for combo in itertools.product(*[g.prod[p] for p in libres]):
        s = dict(zip(libres, combo))
        r = evaluar(g, c, s, obj, T); cnt += 1
        if r and (mejor is None or r["costo"] < mejor): mejor = r["costo"]
    return mejor, cnt

print("\n== DP vs búsqueda exhaustiva (costo entero, criterio alfa=1/2)")
for obj, T in OBJ:
    for TT in sorted({T, 1, 7, 100, 1000}):
        ex = None
        t0 = time.perf_counter()
        ex = exhaustivo(obj, TT)
        te = (time.perf_counter() - t0) * 1000
        if ex is None: continue
        plan = planificar(g, obj, TT, ALFA)
        gap = float(plan["costo"] / ex[0]) if ex[0] else 1
        print(f"{obj:26s} T={TT:5d} DP={float(plan['costo']):8.4f} exhaustivo={float(ex[0]):8.4f} razón={gap:.4f} combos={ex[1]:7d} t_ex={te:8.1f} ms")


# =====================================================================================
# Tablas del informe (agregado): reproducen las cifras de las Secciones 1 y 6.
# =====================================================================================
import statistics

print("\n\n######## TABLAS DEL INFORME ########")

# ---- Tabla 3: tamaño del grafo ----
print("\n== Tabla 3: tamaño del grafo")
ing = sum(len(r["ent"]) for r in g.recetas.values())
sal = sum(len(r["sal"]) for r in g.recetas.values())
multi = {p: len(g.prod[p]) for p in g.productos if p not in g.crudas and len(g.prod[p]) > 1}
alc = [len(g.ancestros(p)[1]) for p in g.productos if p not in g.crudas]
print(f"productos {len(g.productos)} (materias primas {len(g.crudas)}) | recetas {len(g.recetas)} "
      f"(una salida / varias: {sum(len(r['sal']) == 1 for r in g.recetas.values())} / "
      f"{sum(len(r['sal']) > 1 for r in g.recetas.values())})")
print(f"arcos {ing + sal} (ingrediente->receta {ing} / receta->producto {sal})")
print(f"productos con más de una receta: {len(multi)} {multi}")
print(f"recetas alcanzables hacia un producto: mediana {statistics.median(alc):g} / máximo {max(alc)}")

# ---- Experimento 1: tipo de máquina según alfa (placas como materias primas) ----
print("\n== Experimento 1: 60 circuitos/min, placas como materias primas")
g1 = Grafo("datos_factorio.json", ["iron-plate", "copper-plate"])
for a in (F(1), F(1, 2), F(1, 4), F(0)):
    pl = planificar(g1, "electronic-circuit", 60, a)
    ms = {rid: g1.maquinas[p["maquina"]]["nombre"] + f" x{p['M']}" for rid, p in pl["recetas"].items()}
    print(f"alfa={str(a):4s} {ms} | {float(pl['kw']):g} kW | contam. {float(pl['cont']):g} | Z={float(pl['costo']):.3f}")
pl = planificar(g, "electronic-circuit", 60, ALFA)
tot = collections.Counter()
for p in pl["recetas"].values():
    tot[g.maquinas[p["maquina"]]["nombre"]] += p["M"]
print(f"cadena completa (alfa=1/2): {dict(tot)} | Z={float(pl['costo']):.3f}")

# ---- Experimento 2: recetas alternativas del combustible sólido ----
print("\n== Experimento 2: combustible sólido (u_r, Z entero y crudo a 60 y 600/min)")
print(f"{'receta':32s}{'u_r':>8s}{'Z@60':>9s}{'Z@600':>9s}{'crudo@60':>10s}{'crudo@600':>10s}")
for rid in g.prod["solid-fuel"]:
    r = g.recetas[rid]
    u = (kappa[rid] + sum(n * pi[i] for i, n in r["ent"].items())) / r["sal"]["solid-fuel"]
    fila = []
    for TT in (60, 600):
        s = dict(sigma); s["solid-fuel"] = rid
        ev = evaluar(g, c, s, "solid-fuel", TT)
        fila += [float(ev["costo"]), float(ev["crudas"].get("crude-oil", 0))]
    print(f"{rid:32s}{float(u):8.4f}{fila[0]:9.3f}{fila[2]:9.3f}{fila[1]:10.0f}{fila[3]:10.0f}")
print("receta elegida por el algoritmo:", sigma["solid-fuel"])

# ---- Experimento 3: ciencia química ----
print("\n== Experimento 3: 60 paquetes de ciencia química/min")
pl = planificar(g, "chemical-science-pack", 60, ALFA)
for rid, p in sorted(pl["recetas"].items(), key=lambda kv: -kv[1]["e"]):
    print(f"{rid:30s}{float(p['e']):9.2f}  {g.maquinas[p['maquina']]['nombre']:22s}{p['M']:4d}")
tot = collections.Counter()
for p in pl["recetas"].values():
    tot[g.maquinas[p["maquina"]]["nombre"]] += p["M"]
print(f"{len(pl['recetas'])} recetas | {sum(tot.values())} máquinas {dict(tot)} | "
      f"{float(pl['kw']):g} kW | contaminación {float(pl['cont']):g}/min")
print("materias primas/min:", {k: round(float(v), 1) for k, v in sorted(pl["crudas"].items())})

# ---- Tabla de validación a 60/min (Z alg., Z exhaust., Z fracc., Z PL, Fracc./PL) ----
print("\n== Tabla de validación a 60 unidades/min (alfa=1/2)")
print(f"{'objetivo':26s}{'Z alg.':>11s}{'Z exh.':>11s}{'Z fracc.':>11s}{'Z PL':>11s}{'Fracc./PL':>11s}")
VALID60 = ["electronic-circuit", "plastic-bar", "sulfur", "solid-fuel", "advanced-circuit",
           "chemical-science-pack", "production-science-pack", "utility-science-pack", "nuclear-fuel"]
for obj in VALID60:
    pl = planificar(g, obj, 60, ALFA)
    ex = exhaustivo(obj, 60)
    lp = lp_referencia(g, obj, 60, ALFA)
    print(f"{obj:26s}{float(pl['costo']):11.3f}{float(ex[0]):11.3f}{float(pl['fraccionario']):11.3f}"
          f"{lp['costo']:11.3f}{float(pl['fraccionario'])/lp['costo']:11.3f}")

# ---- Conteo de las combinaciones de la comparación con la exhaustiva ----
comb = sum(len({T, 1, 7, 100, 1000}) for _, T in OBJ)
print(f"\nCombinaciones (objetivo, tasa) comparadas con la exhaustiva: {comb} "
      f"({len(OBJ)} objetivos, tasas de 1 a 1000)")
