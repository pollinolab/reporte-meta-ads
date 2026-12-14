"""Modelos de datos y cálculo de métricas.

Regla central de la herramienta: toda comparación es entre dos ventanas de
fechas explícitas (periodo actual vs periodo anterior). Nunca se mezclan datos
acumulados con datos de una ventana.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional


@dataclass(frozen=True)
class Periodo:
    desde: date
    hasta: date

    def __post_init__(self) -> None:
        if self.hasta < self.desde:
            raise ValueError(
                f"La fecha final ({self.hasta}) es anterior a la inicial ({self.desde})."
            )

    @property
    def dias(self) -> int:
        return (self.hasta - self.desde).days + 1

    def anterior(self) -> "Periodo":
        """Ventana de la misma duración, justo antes de esta."""
        hasta = self.desde - timedelta(days=1)
        return Periodo(hasta - timedelta(days=self.dias - 1), hasta)

    @classmethod
    def mes(cls, anio: int, mes: int) -> "Periodo":
        inicio = date(anio, mes, 1)
        sig = date(anio + (mes == 12), mes % 12 + 1, 1)
        return cls(inicio, sig - timedelta(days=1))

    def mes_anterior(self) -> "Periodo":
        """Mes calendario anterior al mes en que empieza este periodo."""
        ultimo = self.desde.replace(day=1) - timedelta(days=1)
        return Periodo.mes(ultimo.year, ultimo.month)

    def etiqueta(self) -> str:
        return f"{self.desde:%d/%m/%Y} al {self.hasta:%d/%m/%Y} ({self.dias} días)"


@dataclass
class Metricas:
    """Métricas base de una campaña o de la cuenta en un periodo."""

    nombre: str
    gasto: float = 0.0
    impresiones: int = 0
    alcance: Optional[int] = None  # None cuando no se puede conocer (ver total_campanas)
    clics: int = 0  # clics en el enlace
    resultados: float = 0.0

    # Derivadas. Devuelven None cuando el denominador es 0 para no inventar cifras.
    @property
    def ctr(self) -> Optional[float]:
        return _div(self.clics * 100, self.impresiones)

    @property
    def cpc(self) -> Optional[float]:
        return _div(self.gasto, self.clics)

    @property
    def cpm(self) -> Optional[float]:
        return _div(self.gasto * 1000, self.impresiones)

    @property
    def costo_por_resultado(self) -> Optional[float]:
        return _div(self.gasto, self.resultados)

    @property
    def frecuencia(self) -> Optional[float]:
        if self.alcance is None:
            return None
        return _div(self.impresiones, self.alcance)

    @property
    def tasa_conversion(self) -> Optional[float]:
        return _div(self.resultados * 100, self.clics)


@dataclass
class DatosPeriodo:
    periodo: Periodo
    cuenta: Metricas
    campanas: list[Metricas] = field(default_factory=list)
    moneda: str = "USD"


def total_campanas(campanas: list[Metricas], nombre: str = "Total") -> Metricas:
    """Suma campañas. El alcance NO se suma: una persona puede ver varias
    campañas, así que sumar alcances lo infla. Queda en None salvo que la
    fuente entregue el alcance deduplicado de la cuenta."""
    return Metricas(
        nombre=nombre,
        gasto=sum(c.gasto for c in campanas),
        impresiones=sum(c.impresiones for c in campanas),
        alcance=None,
        clics=sum(c.clics for c in campanas),
        resultados=sum(c.resultados for c in campanas),
    )


def variacion(actual: Optional[float], anterior: Optional[float]) -> Optional[float]:
    """Variación porcentual. None si no hay base para comparar."""
    if actual is None or anterior is None or anterior == 0:
        return None
    return (actual - anterior) / anterior * 100


def _div(a: float, b: float) -> Optional[float]:
    return a / b if b else None
