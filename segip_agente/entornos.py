"""Entornos de percepción y ejecutores CLI para demostración y pruebas del agente BDI."""
from __future__ import annotations

from segip_agente.agente_bdi import AgenteBDI, Entorno, MetricasEpisodio
from segip_agente.dominio import CASOS_ADICIONALES, CASOS_BASE, AccionSTRIPS


def entorno_interactivo(accion: AccionSTRIPS) -> bool:
    """Solicita al usuario por consola confirmar si completó la acción recomendada."""
    print(f"\n>> Accion: {accion.descripcion}")
    return input("   Se completo con exito? (s = si / n = fallo): ").strip().lower() == "s"


class EntornoGuionado:
    """Simula resultados deterministas para pruebas reproducibles.

    Ejemplo: ``{'nombre_accion': [False, True]}`` falla en el 1.er intento y aprueba en el 2.º.
    Toda acción no listada (o cuya lista se agote) retorna ``True``.
    """

    def __init__(self, resultados: dict[str, list[bool]] | None = None):
        self.resultados = {k: list(v) for k, v in (resultados or {}).items()}

    def __call__(self, accion: AccionSTRIPS) -> bool:
        cola = self.resultados.get(accion.nombre)
        ok = cola.pop(0) if cola else True
        print(f"\n>> Accion: {accion.descripcion}  ->  {'EXITO' if ok else 'FALLO'}")
        return ok


def ejecutar_suite(
    casos: list[tuple[str, set[str], dict[str, list[bool]]]],
    mostrar_tabla: bool = False,
) -> list[tuple[str, MetricasEpisodio]]:
    """Ejecuta una lista de escenarios guionados y retorna las métricas por caso."""
    resumen: list[tuple[str, MetricasEpisodio]] = []
    for titulo, creencias, resultados in casos:
        print("\n" + "=" * 78 + f"\n{titulo}\n" + "=" * 78)
        agente = AgenteBDI(creencias, EntornoGuionado(resultados))
        agente.ejecutar()
        resumen.append((titulo.split(" - ")[0], agente.metricas))

    if mostrar_tabla:
        print("\n" + "=" * 78)
        print("RESUMEN DE METRICAS (Python BDI + STRIPS BFS)")
        print("=" * 78)
        print(f"{'Caso':<10} {'Exito':<7} {'Plan0':<6} {'Nodos':<12} {'Replan':<7} {'Repet':<6} {'t(ms)':<8}")
        for nombre, m in resumen:
            p0 = str(m.plan_inicial_len) if m.plan_inicial_len is not None else "N/A"
            nodos = "+".join(str(x) for x in m.nodos_por_plan)
            print(
                f"{nombre:<10} {str(m.exito):<7} {p0:<6} {nodos:<12} "
                f"{m.replanificaciones:<7} {m.tramites_repetidos:<6} {m.tiempo_planificacion_ms:.3f}"
            )
    return resumen


def demo() -> list[tuple[str, MetricasEpisodio]]:
    """Ejecuta los 3 casos base (submeta automática, replanificación e inelegibilidad)."""
    return ejecutar_suite(CASOS_BASE, mostrar_tabla=False)


def pruebas() -> list[tuple[str, MetricasEpisodio]]:
    """Ejecuta los 6 casos completos e imprime la tabla comparativa de métricas."""
    return ejecutar_suite(CASOS_BASE + CASOS_ADICIONALES, mostrar_tabla=True)
