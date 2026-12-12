#!/usr/bin/env python3
"""Planificador de producción para Factorio basado en grafos dirigidos (prototipo).

Algoritmo (ver informe):
  1. grafo bipartito producto--receta, acíclico (verificado con orden topológico);
  2. programación dinámica en orden topológico: precio unitario mínimo pi(p) de cada
     producto y receta designada sigma(p) (relajación con máquinas fraccionarias);
  3. propagación de la demanda en orden topológico inverso: ejecuciones e_r;
  4. elección entera del tipo de máquina de cada receta: M = ceil(e / C).

Todos los cálculos usan fracciones exactas (sin errores de punto flotante).
"""
import json, math, argparse, time, collections
from fractions import Fraction as F


def fr(x, d=100000):
    return F(x).limit_denominator(d)


class Ciclo(Exception):
    pass


class Grafo:
    def __init__(self, ruta, crudas_extra=()):
        d = json.load(open(ruta))
        self.maquinas = {m: dict(v, velocidad=fr(v["velocidad"]), kw=fr(v["kw"]),
                                 contaminacion=fr(v["contaminacion"]))
                         for m, v in d["maquinas"].items()}
        self.recetas = {}
        for rid, r in d["recetas"].items():
            self.recetas[rid] = {"nombre": r["nombre"], "t": fr(r["tiempo"]),
                                 "ent": {p: fr(n) for p, n in r["entrada"].items()},
                                 "sal": {p: fr(n) for p, n in r["salida"].items()},
                                 "maq": r["maquinas"]}
        self.crudas_extra = set(crudas_extra)
        self._construir()

    def _construir(self):
        prod = collections.defaultdict(list)       # producto -> recetas que lo generan
        cons = collections.defaultdict(list)       # producto -> recetas que lo consumen
        for rid, r in self.recetas.items():
            for p in r["sal"]:
                prod[p].append(rid)
            for p in r["ent"]:
                cons[p].append(rid)
        self.productos = sorted(set(prod) | set(cons))
        self.prod, self.cons = prod, cons
        self.crudas = {p for p in self.productos if p not in prod} | \
                      (self.crudas_extra & set(self.productos))
        self.orden = self._orden_topologico()

    def _productores(self, p):
        return [] if p in self.crudas else self.prod[p]

    def _orden_topologico(self):
        """Kahn sobre productos (arista ingrediente -> salida). Lanza Ciclo si hay uno."""
        grado = {p: 0 for p in self.productos}
        sig = collections.defaultdict(set)
        for r in self.recetas.values():
            for o in r["sal"]:
                if o in self.crudas:
                    continue
                for i in r["ent"]:
                    if o not in sig[i]:
                        sig[i].add(o); grado[o] += 1
        cola = collections.deque(sorted(p for p, g in grado.items() if g == 0))
        orden = []
        while cola:
            v = cola.popleft(); orden.append(v)
            for w in sorted(sig[v]):
                grado[w] -= 1
                if grado[w] == 0:
                    cola.append(w)
        if len(orden) != len(self.productos):
            raise Ciclo("el grafo tiene ciclos: " +
                        ", ".join(sorted(set(self.productos) - set(orden))[:10]))
        return orden

    # ---------- tamaño del grafo ----------
    def tamano(self):
        aristas = sum(len(r["ent"]) + len(r["sal"]) for r in self.recetas.values())
        return {"productos": len(self.productos), "crudas": len(self.crudas),
                "recetas": len(self.recetas), "aristas": aristas,
                "multisalida": sum(1 for r in self.recetas.values() if len(r["sal"]) > 1)}

    def ancestros(self, objetivo):
        """Productos y recetas que pueden contribuir a fabricar 'objetivo'."""
        ps, rs, pila = set(), set(), [objetivo]
        while pila:
            p = pila.pop()
            if p in ps:
                continue
            ps.add(p)
            for rid in self._productores(p):
                if rid not in rs:
                    rs.add(rid)
                    pila.extend(self.recetas[rid]["ent"])
        return ps, rs


def costo_maquinas(g, alfa):
    """c_m = alfa*P_m/P_max + (1-alfa)*Q_m/Q_max   (alfa en [0,1], fracción)."""
    alfa = fr(alfa)
    pmax = max(m["kw"] for m in g.maquinas.values())
    qmax = max(m["contaminacion"] for m in g.maquinas.values())
    return {k: alfa * m["kw"] / pmax + (1 - alfa) * m["contaminacion"] / qmax
            for k, m in g.maquinas.items()}


def capacidad(g, rid, m):
    """C_{r,m}: ejecuciones por minuto de una máquina de tipo m."""
    return 60 * g.maquinas[m]["velocidad"] / g.recetas[rid]["t"]


def precios(g, c):
    """Programación dinámica sobre el DAG (orden topológico de productos).
    pi[p]: costo mínimo (fraccionario) de producir 1 unidad/min de p.
    rho[p]: materias primas por unidad de p (criterio de desempate).
    sigma[p]: receta elegida para p."""
    kappa = {rid: min(c[m] / capacidad(g, rid, m) for m in r["maq"])
             for rid, r in g.recetas.items()}
    pi, rho, sigma = {}, {}, {}
    for p in g.orden:
        if p in g.crudas:
            pi[p], rho[p] = F(0), F(1)
            continue
        mejor = None
        for rid in g.prod[p]:
            r = g.recetas[rid]
            q = r["sal"][p]
            costo = (kappa[rid] + sum(n * pi[i] for i, n in r["ent"].items())) / q
            mp = sum(n * rho[i] for i, n in r["ent"].items()) / q
            clave = (costo, mp, rid)
            if mejor is None or clave < mejor:
                mejor = clave
        pi[p], rho[p], sigma[p] = mejor[0], mejor[1], mejor[2]
    return pi, rho, sigma, kappa


def evaluar(g, c, sigma, objetivo, tasa):
    """Dada una elección de receta sigma(p), propaga la demanda y elige máquinas.
    Devuelve None si sigma no cubre algún producto necesario."""
    tasa = fr(tasa)
    if objetivo in g.crudas:
        return {"recetas": {}, "crudas": {objetivo: tasa}, "costo": F(0), "kw": F(0), "cont": F(0)}
    # recetas activas (alcanzables siguiendo sigma)
    act, pila = set(), [objetivo]
    vistos = set()
    while pila:
        p = pila.pop()
        if p in vistos or p in g.crudas:
            continue
        vistos.add(p)
        if p not in sigma:
            return None
        rid = sigma[p]
        if rid not in act:
            act.add(rid); pila.extend(g.recetas[rid]["ent"])
    # orden de recetas: s depende de sigma(i) para cada ingrediente i no crudo
    dep = {rid: set() for rid in act}
    sig = collections.defaultdict(set)
    for s in act:
        for i in g.recetas[s]["ent"]:
            if i not in g.crudas:
                r0 = sigma[i]
                if r0 != s and s not in sig[r0]:
                    sig[r0].add(s); dep[s].add(r0)
    grado = {s: len(dep[s]) for s in act}
    cola = collections.deque(sorted(s for s in act if grado[s] == 0))
    topo = []
    while cola:
        v = cola.popleft(); topo.append(v)
        for w in sorted(sig[v]):
            grado[w] -= 1
            if grado[w] == 0:
                cola.append(w)
    D = collections.defaultdict(F); D[objetivo] = tasa
    e, crudas = {}, collections.defaultdict(F)
    for rid in reversed(topo):                       # consumidores antes que productores
        r = g.recetas[rid]
        e[rid] = max(D[p] / q for p, q in r["sal"].items() if sigma.get(p) == rid and D[p] > 0)
        for i, n in r["ent"].items():
            D[i] += n * e[rid]
            if i in g.crudas:
                crudas[i] += n * e[rid]
    # elección entera de máquina: M = ceil(e/C); menor c_m*M, luego menor excedente
    plan, total, kw, cont = {}, F(0), F(0), F(0)
    for rid in topo:
        r = g.recetas[rid]
        opciones = []
        for m in r["maq"]:
            C = capacidad(g, rid, m)
            M = math.ceil(e[rid] / C)
            opciones.append((c[m] * M, M * C - e[rid], m, M, C))
        costo, ocio, m, M, C = min(opciones)
        plan[rid] = {"e": e[rid], "maquina": m, "M": M, "C": C, "ocio": ocio, "costo": costo,
                     "opciones": opciones}
        total += costo; kw += M * g.maquinas[m]["kw"]; cont += M * g.maquinas[m]["contaminacion"]
    return {"recetas": plan, "crudas": dict(crudas), "costo": total, "kw": kw, "cont": cont,
            "demanda": dict(D)}


def planificar(g, objetivo, tasa, alfa=F(1, 2)):
    c = costo_maquinas(g, alfa)
    pi, rho, sigma, kappa = precios(g, c)
    plan = evaluar(g, c, sigma, objetivo, tasa)
    plan["sigma"] = sigma
    plan["cota_inferior"] = pi[objetivo] * fr(tasa)     # exacta (relajación) si no hay multisalida
    plan["fraccionario"] = sum(kappa[rid] * p["e"] for rid, p in plan["recetas"].items())
    return plan


# ----------------------------- LP de referencia -----------------------------
def lp_referencia(g, objetivo, tasa, alfa=F(1, 2)):
    """Programa lineal (máquinas fraccionarias, subproductos aprovechables): es lo que
    resuelven las calculadoras de la comunidad. Sirve de cota inferior y de contraste."""
    import numpy as np
    from scipy.optimize import linprog
    c = costo_maquinas(g, alfa)
    ps, rs = g.ancestros(objetivo)
    rs = sorted(rs); pn = sorted(p for p in ps if p not in g.crudas)
    ip = {p: k for k, p in enumerate(pn)}
    A = np.zeros((len(pn), len(rs))); cost = np.zeros(len(rs))
    for j, rid in enumerate(rs):
        r = g.recetas[rid]
        cost[j] = float(min(c[m] / capacidad(g, rid, m) for m in r["maq"]))
        for p, q in r["sal"].items():
            if p in ip: A[ip[p], j] += float(q)
        for p, n in r["ent"].items():
            if p in ip: A[ip[p], j] -= float(n)
    b = np.zeros(len(pn)); b[ip[objetivo]] = float(tasa)
    t0 = time.perf_counter()
    res = linprog(cost, A_ub=-A, b_ub=-b, bounds=(0, None), method="highs")
    return {"costo": res.fun, "x": dict(zip(rs, res.x)), "t": time.perf_counter() - t0}


def a_dot(g, objetivo, plan, ruta):
    """Grafo resultado en formato Graphviz: aristas anotadas con el flujo (unidades/min)."""
    sigma = plan["sigma"]; L = ["digraph plan {", "  rankdir=LR; node [fontsize=10];"]
    nm = lambda p: p.replace("-", "_")
    usados = set()
    for rid, p in plan["recetas"].items():
        r = g.recetas[rid]; e = p["e"]
        L.append(f'  r_{nm(rid)} [shape=box, style=filled, fillcolor=lightgray, label="{rid}\\n'
                 f'{p["M"]} x {g.maquinas[p["maquina"]]["nombre"]}\\ne = {float(e):.2f}/min"];')
        for i, n in r["ent"].items():
            usados.add(i); L.append(f'  p_{nm(i)} -> r_{nm(rid)} [label="{float(n * e):.2f}"];')
        for o, q in r["sal"].items():
            usados.add(o)
            est = "" if sigma.get(o) == rid and plan["demanda"].get(o, 0) > 0 else ", style=dashed, color=gray"
            L.append(f'  r_{nm(rid)} -> p_{nm(o)} [label="{float(q * e):.2f}"{est}];')
    for p in usados:
        forma = "ellipse" + (", peripheries=2" if p == objetivo else "")
        L.append(f'  p_{nm(p)} [shape={forma}, label="{p}"];')
    L.append("}")
    open(ruta, "w").write("\n".join(L))


# --------------------------------- salida ---------------------------------
def imprimir(g, objetivo, tasa, plan):
    print(f"Objetivo: {float(fr(tasa)):g} {objetivo}/min")
    print(f"{'receta':34s} {'e/min':>9s} {'máquina':>22s} {'M':>4s} {'ociosa':>8s}")
    for rid, p in sorted(plan["recetas"].items(), key=lambda kv: -kv[1]["e"]):
        print(f"{rid:34s} {float(p['e']):9.2f} {g.maquinas[p['maquina']]['nombre']:>22s} "
              f"{p['M']:4d} {float(p['ocio']):8.2f}")
    tot = collections.Counter()
    for p in plan["recetas"].values():
        tot[g.maquinas[p["maquina"]]["nombre"]] += p["M"]
    print("máquinas por tipo:", dict(tot))
    print("materias primas/min:", {k: round(float(v), 2) for k, v in sorted(plan['crudas'].items())})
    print(f"costo entero = {float(plan['costo']):.4f} | precio*tasa (pi(z)*T) = {float(plan['cota_inferior']):.4f}"
          f" | {float(plan['kw']):g} kW | contaminación {float(plan['cont']):g}/min")


def refinar(g, c, sigma, objetivo, tasa, max_pasadas=20):
    """Mejora local opcional: cambia la receta de un producto activo si baja el costo
    entero; repite hasta que ningún cambio mejore. Nunca empeora el plan del DP."""
    mejor = evaluar(g, c, sigma, objetivo, tasa); sigma = dict(sigma)
    for _ in range(max_pasadas):
        mejoro = False
        for p in sorted(sigma):
            if p not in mejor["demanda"] or mejor["demanda"][p] <= 0 or len(g.prod[p]) < 2:
                continue
            for rid in g.prod[p]:
                if rid == sigma[p]:
                    continue
                s2 = dict(sigma); s2[p] = rid
                r2 = evaluar(g, c, s2, objetivo, tasa)
                if r2 and r2["costo"] < mejor["costo"]:
                    sigma, mejor, mejoro = s2, r2, True
        if not mejoro:
            break
    return mejor, sigma


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("producto"); ap.add_argument("tasa", type=float, help="unidades por minuto")
    ap.add_argument("--datos", default="datos_factorio.json")
    ap.add_argument("--alfa", type=float, default=0.5, help="peso de la electricidad (0..1); contaminación = 1-alfa")
    ap.add_argument("--crudas", default="", help="productos a tratar como materia prima, separados por coma")
    ap.add_argument("--lp", action="store_true", help="contrastar con programación lineal (scipy)")
    ap.add_argument("--refinar", action="store_true", help="aplicar la mejora local al plan del DP")
    ap.add_argument("--dot", default="", help="escribir el grafo resultado (Graphviz) en este archivo")
    a = ap.parse_args()
    g = Grafo(a.datos, [x for x in a.crudas.split(",") if x])
    plan = planificar(g, a.producto, fr(a.tasa), fr(a.alfa))
    if a.refinar:
        mejor, sg = refinar(g, costo_maquinas(g, fr(a.alfa)), plan["sigma"], a.producto, fr(a.tasa))
        mejor.update(sigma=sg, cota_inferior=plan["cota_inferior"], fraccionario=plan["fraccionario"]); plan = mejor
    imprimir(g, a.producto, a.tasa, plan)
    if a.dot:
        a_dot(g, a.producto, plan, a.dot)
    if a.lp:
        lp = lp_referencia(g, a.producto, a.tasa, fr(a.alfa))
        print(f"LP fraccionario = {lp['costo']:.4f}  ({lp['t']*1000:.1f} ms)")
