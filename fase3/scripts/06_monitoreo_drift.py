"""E6 · Laboratorio 15: Data Drift con PSI (Population Stability Index) por columna (Listado A.9).

Uso:
  06_monitoreo_drift.py [ruta_datos_nuevos] [--simular]
Con --simular se aplica SIMULAR_DRIFT para demostrar en la defensa que el monitor lo detecta.
Nuestras columnas son z-scores (centrados en 0), así que multiplicar por 1,10 casi no las mueve:
se permite también un desplazamiento aditivo ("suma").
"""
import sys
import numpy as np
from pyspark.sql import functions as F
from pyspark.ml.feature import Bucketizer
import comun as C

args = [a for a in sys.argv[1:] if not a.startswith("--")]
RUTA_ACTUAL = args[0] if args else C.RUTA_NUEVOS
SIMULAR = "--simular" in sys.argv
# Equivale a que todos los sensores marquen +0,5 desviaciones habituales sobre su nivel normal
# (p. ej., un reefer 1-2 °C más caliente): una deriva de calibración generalizada.
SIMULAR_DRIFT = {"z_prom": ("suma", 0.5)} if SIMULAR else {}

spark = C.crear_spark("06_monitoreo_drift")
referencia = spark.read.parquet(C.RUTA_LIMPIO)          # lo que vio el modelo al entrenar
actual = C.limpiar(spark.read.parquet(RUTA_ACTUAL), con_objetivo=False)
for col, (op, valor) in SIMULAR_DRIFT.items():
    actual = actual.withColumn(col, F.col(col) + valor if op == "suma" else F.col(col) * valor)
referencia, actual = referencia.cache(), actual.cache()


def psi(ref, act, col, n_bins=10, eps=1e-4):
    """PSI = Σ (q - p) · ln(q / p), con bins definidos por los deciles de la referencia."""
    cortes = ref.approxQuantile(col, [float(x) for x in np.linspace(0.1, 0.9, n_bins - 1)], 0.001)
    splits = [-float("inf")] + sorted(set(cortes)) + [float("inf")]
    bucket = Bucketizer(splits=splits, inputCol=col, outputCol="bin")

    def proporciones(df):
        conteo = np.zeros(len(splits) - 1)
        for fila in bucket.transform(df.select(col).dropna()).groupBy("bin").count().collect():
            conteo[int(fila["bin"])] = fila["count"]
        return np.clip(conteo / conteo.sum(), eps, None)

    p, q = proporciones(ref), proporciones(act)
    return float(np.sum((q - p) * np.log(q / p)))


print(f"Referencia: {C.RUTA_LIMPIO}\nActual:     {RUTA_ACTUAL} {SIMULAR_DRIFT or ''}\n")
print(f"  {'columna':<18} {'media ref':>10} {'media act':>10} {'PSI':>8}  estado")
filas = []
for c in C.COLS_NUMERICAS:
    valor = psi(referencia, actual, c)
    estado = ("ESTABLE" if valor < 0.10 else
              "CAMBIO MODERADO: vigilar" if valor < 0.25 else
              "CAMBIO SIGNIFICATIVO: evaluar reentrenamiento")
    m_ref = referencia.select(F.avg(c)).first()[0]
    m_act = actual.select(F.avg(c)).first()[0]
    print(f"  {c:<18} {m_ref:10.3f} {m_act:10.3f} {valor:8.4f}  {estado}")
    filas.append({"sensor": c, "media_ref": m_ref, "media_act": m_act, "psi": valor, "estado": estado})
C.guardar_resultado("06_drift_simulado" if SIMULAR else "06_drift",
                    {"ruta_actual": RUTA_ACTUAL,
                     "drift_simulado": {k: list(v) for k, v in SIMULAR_DRIFT.items()},
                     "filas": filas})
spark.stop()
