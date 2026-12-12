"""Capa de presentación para la web. Se ejecuta en el navegador (Pyodide).

Solo da formato a los resultados: todos los cálculos los hace planificador.py, el mismo
archivo que se usa por línea de comandos.
"""
import collections
import json

import planificador as pl

_cache = {}


def _grafo(extra=()):
    clave = tuple(sorted(extra))
    if clave not in _cache:
        _cache[clave] = pl.Grafo("datos_factorio.json", list(clave))
    return _cache[clave]


def productos():
    """Productos que se pueden pedir (todos los que no son materia prima)."""
    g = _grafo()
    return json.dumps(sorted(p for p in g.productos if p not in g.crudas))


def consultar(producto, tasa, alfa, extra_csv, refinar):
    """Calcula el plan y lo devuelve como JSON (o {"error": ...})."""
    try:
        g0 = _grafo()
        extra = [x.strip() for x in extra_csv.split(",") if x.strip()]
        if producto not in g0.productos or producto in g0.crudas:
            return json.dumps({"error": f"'{producto}' no es un producto que se pueda fabricar."})
        desconocidas = [x for x in extra if x not in g0.productos]
        if desconocidas:
            return json.dumps({"error": "Materia prima desconocida: " + ", ".join(desconocidas)})
        if producto in extra:
            return json.dumps({"error": "El producto objetivo no puede ser a la vez materia prima."})
        if not tasa > 0:
            return json.dumps({"error": "La tasa debe ser mayor que 0."})
        if not 0 <= alfa <= 1:
            return json.dumps({"error": "α debe estar entre 0 y 1."})

        g = _grafo(extra)
        T, A = pl.fr(tasa), pl.fr(alfa)
        plan = pl.planificar(g, producto, T, A)
        if refinar:
            mejor, sg = pl.refinar(g, pl.costo_maquinas(g, A), plan["sigma"], producto, T)
            mejor.update(sigma=sg, cota_inferior=plan["cota_inferior"], fraccionario=plan["fraccionario"])
            plan = mejor

        tipos = collections.Counter()
        recetas = []
        for rid, p in sorted(plan["recetas"].items(), key=lambda kv: -kv[1]["e"]):
            nombre = g.maquinas[p["maquina"]]["nombre"]
            tipos[nombre] += p["M"]
            recetas.append({"receta": rid, "e": float(p["e"]), "maquina": nombre,
                            "M": p["M"], "ocio": float(p["ocio"])})

        pl.a_dot(g, producto, plan, "/tmp/plan.dot")
        with open("/tmp/plan.dot", encoding="utf-8") as f:
            dot = f.read()

        return json.dumps({
            "costo": float(plan["costo"]), "fraccionario": float(plan["fraccionario"]),
            "kw": float(plan["kw"]), "cont": float(plan["cont"]),
            "n_maquinas": sum(tipos.values()),
            "recetas": recetas,
            "tipos": [[k, v] for k, v in tipos.most_common()],
            "crudas": [[k, float(v)] for k, v in sorted(plan["crudas"].items())],
            "dot": dot,
        })
    except Exception as e:  # cualquier problema se informa en la página
        return json.dumps({"error": f"{type(e).__name__}: {e}"})
