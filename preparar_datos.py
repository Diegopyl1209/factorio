#!/usr/bin/env python3
"""Prepara las recetas y máquinas del juego (Factorio 1.1, datos de FactorioLab)
y deja un JSON reducido y sin ciclos para el planificador.

Uso:  python3 preparar_datos.py data_1.1.json datos_factorio.json
"""
import json, sys, collections

# Máquinas eléctricas de fabricación consideradas (supuesto del modelo)
MAQUINAS = ["assembling-machine-1", "assembling-machine-2", "assembling-machine-3",
            "chemical-plant", "oil-refinery", "centrifuge", "electric-furnace"]
FLAGS_EXCLUIDOS = {"technology", "mining", "burn"}


def scc(adj, nodos):
    """Tarjan iterativo: devuelve {nodo: id_componente}."""
    idx, low, on, st, comp, cnt = {}, {}, set(), [], {}, [0, 0]
    for raiz in nodos:
        if raiz in idx:
            continue
        pila = [(raiz, iter(adj[raiz]))]
        idx[raiz] = low[raiz] = cnt[0]; cnt[0] += 1; st.append(raiz); on.add(raiz)
        while pila:
            v, it = pila[-1]
            avanzo = False
            for w in it:
                if w not in idx:
                    idx[w] = low[w] = cnt[0]; cnt[0] += 1; st.append(w); on.add(w)
                    pila.append((w, iter(adj[w]))); avanzo = True; break
                elif w in on:
                    low[v] = min(low[v], idx[w])
            if avanzo:
                continue
            pila.pop()
            if pila:
                u = pila[-1][0]; low[u] = min(low[u], low[v])
            if low[v] == idx[v]:
                while True:
                    w = st.pop(); on.discard(w); comp[w] = cnt[1]
                    if w == v:
                        break
                cnt[1] += 1
    return comp


def main(entrada, salida):
    d = json.load(open(entrada))
    items = {i["id"]: i for i in d["items"]}
    maq = {}
    for m in MAQUINAS:
        mm = items[m]["machine"]
        maq[m] = {"nombre": items[m]["name"], "velocidad": mm["speed"],
                  "kw": mm["usage"], "contaminacion": mm.get("pollution", 0)}

    recetas, descartadas = {}, collections.defaultdict(list)
    for r in d["recipes"]:
        fl = set(r.get("flags", []))
        prods = [p for p in r.get("producers", []) if p in maq]
        if fl & FLAGS_EXCLUIDOS:
            descartadas["investigación / extracción / quema"].append(r["id"]); continue
        if not r.get("in"):
            descartadas["sin ingredientes"].append(r["id"]); continue
        if not prods:
            descartadas["sin máquina eléctrica considerada"].append(r["id"]); continue
        recetas[r["id"]] = {"nombre": r["name"], "tiempo": r["time"],
                            "entrada": r["in"], "salida": r["out"], "maquinas": prods}

    # Ciclos: una receta está en un ciclo si alguno de sus ingredientes y alguna de sus
    # salidas están en la misma componente fuertemente conexa (incluye autolazos).
    adj = collections.defaultdict(set)
    for r in recetas.values():
        for i in r["entrada"]:
            for o in r["salida"]:
                adj[i].add(o)
    nodos = sorted(set(adj) | {o for s in adj.values() for o in s})
    comp = scc(adj, nodos)
    en_ciclo = [rid for rid, r in recetas.items()
                if any(comp[i] == comp[o] for i in r["entrada"] for o in r["salida"])]
    for rid in en_ciclo:
        del recetas[rid]
    descartadas["en un ciclo"] = en_ciclo

    json.dump({"fuente": "FactorioLab, datos de Factorio 1.1", "maquinas": maq,
               "recetas": recetas}, open(salida, "w"), indent=1, ensure_ascii=False)
    print("recetas del juego:", len(d["recipes"]), "| retenidas:", len(recetas))
    for k, v in descartadas.items():
        print(f"  descartadas por '{k}': {len(v)}", v if len(v) < 6 else "")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
