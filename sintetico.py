#!/usr/bin/env python3
"""Instancias sintéticas: (a) escalamiento DP vs búsqueda exhaustiva,
(b) calidad entera del DP frente al óptimo exhaustivo en instancias aleatorias."""
import json, random, time, math, itertools, tempfile, os, statistics
from fractions import Fraction as F
import planificador as pl

BASE = json.load(open("datos_factorio.json"))
ASM = ["assembling-machine-1", "assembling-machine-2", "assembling-machine-3"]

def generar(n_prod, k_alt, n_crudas=4, semilla=0, cadena=True):
    """DAG por capas: n_prod productos no crudos, cada uno con k_alt recetas alternativas
    (1 salida, 1-3 ingredientes de capas anteriores)."""
    rnd = random.Random(semilla)
    crudas = [f"c{i}" for i in range(n_crudas)]
    prods = crudas[:]
    rec = {}
    for j in range(n_prod):
        p = f"p{j}"
        for a in range(k_alt):
            if cadena:   # familia A: cada producto usa al anterior (todos alcanzables)
                otros = [x for x in prods if x != prods[-1]]
                ing = [prods[-1]] + rnd.sample(otros, min(len(otros), rnd.randint(0, 2)))
            else:        # familia B: ingredientes al azar (parte de la cadena queda inactiva)
                ing = rnd.sample(prods, min(len(prods), rnd.randint(1, 3)))
            rec[f"r{j}_{a}"] = {"nombre": f"r{j}_{a}", "tiempo": rnd.choice([0.5, 1, 2, 3.2, 5]),
                                "entrada": {i: rnd.randint(1, 5) for i in ing},
                                "salida": {p: rnd.choice([1, 1, 2, 4])}, "maquinas": ASM}
        prods.append(p)
    return {"maquinas": BASE["maquinas"], "recetas": rec}, f"p{n_prod-1}"

def cargar(d):
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False); json.dump(d, f); f.close()
    g = pl.Grafo(f.name); os.unlink(f.name); return g

def exhaustivo(g, c, obj, T):
    ps, _ = g.ancestros(obj); libres = sorted(p for p in ps if p not in g.crudas)
    mejor = None
    for combo in itertools.product(*[g.prod[p] for p in libres]):
        r = pl.evaluar(g, c, dict(zip(libres, combo)), obj, T)
        if r and (mejor is None or r["costo"] < mejor): mejor = r["costo"]
    return mejor, math.prod(len(g.prod[p]) for p in libres)

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--instancias", type=int, default=30, help="instancias por familia (el informe usa 150)")
    a = ap.parse_args()

    print("== (a) escalamiento: 3 recetas por producto, cadena de n productos no crudos")
    print(f"{'n':>6s}{'combinaciones':>16s}{'t exhaustivo [s]':>18s}{'t DP [ms]':>11s}")
    for n in (4, 6, 8, 10):
        d, obj = generar(n, 3, semilla=7); g = cargar(d); c = pl.costo_maquinas(g, F(1, 2))
        t0 = time.perf_counter(); ex, comb = exhaustivo(g, c, obj, 100); te = time.perf_counter() - t0
        t0 = time.perf_counter(); pl.planificar(g, obj, 100); td = (time.perf_counter() - t0) * 1000
        print(f"{n:6d}{comb:16d}{te:18.2f}{td:11.2f}", flush=True)
    for n in (100, 1000, 5000):
        d, obj = generar(n, 3, semilla=7); g = cargar(d)
        t0 = time.perf_counter(); pl.planificar(g, obj, 100); td = (time.perf_counter() - t0) * 1000
        print(f"{n:6d}{'3^'+str(n):>16s}{'--':>18s}{td:11.2f}", flush=True)

    for nombre, n, cad in (("A (cadena, n=6)", 6, True), ("B (ingredientes al azar, n=7)", 7, False)):
        print(f"\n== (b) familia {nombre}: DP y DP+refinar frente al óptimo exhaustivo")
        Ts = (1, 10, 100, 1000); res = {T: ([], []) for T in Ts}
        for s in range(a.instancias):
            d, obj = generar(n, 3, semilla=100 + s, cadena=cad); g = cargar(d); c = pl.costo_maquinas(g, F(1, 2))
            pi, rho, sg, kp = pl.precios(g, c)
            for T in Ts:
                ex, _ = exhaustivo(g, c, obj, T)
                dp = pl.evaluar(g, c, sg, obj, T)["costo"]; rf, _ = pl.refinar(g, c, sg, obj, T)
                res[T][0].append(float(dp / ex)); res[T][1].append(float(rf["costo"] / ex))
        for T, (v, w) in res.items():
            k = len(v)
            print(f"T={T:5d}: DP óptimo {sum(x < 1+1e-12 for x in v):3d}/{k}, media {statistics.mean(v):.4f}, máx {max(v):.3f} | "
                  f"DP+refinar óptimo {sum(x < 1+1e-12 for x in w):3d}/{k}, media {statistics.mean(w):.4f}, máx {max(w):.3f}")
