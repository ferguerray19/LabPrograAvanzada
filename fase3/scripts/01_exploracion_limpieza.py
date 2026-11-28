"""E2 · Exploración y limpieza del dataset propio (Listado A.4 del runbook)."""
import numpy as np
from pyspark.sql import functions as F
from pyspark.ml.feature import VectorAssembler
from pyspark.ml.stat import Correlation
import comun as C

spark = C.crear_spark("01_exploracion_limpieza")
crudo = spark.read.parquet(C.RUTA_DATOS)
res = {}

print("=== 1. Esquema y tamaño ===")
crudo.printSchema()
n_crudo = crudo.count()
print(f"Filas: {n_crudo:,}")

print("=== 2. Nulos por columna (una sola pasada) ===")
nulos = crudo.select([F.sum(F.col(c).isNull().cast("int")).alias(c)
                      for c in crudo.columns]).first().asDict()
for c, n in nulos.items():
    print(f"  {c:<20} {n:>9,} ({n / n_crudo:.2%})")

print("=== 3. Limpieza determinista ===")
limpio = C.limpiar(crudo).cache()
n_limpio = limpio.count()
print(f"Filas tras limpiar: {n_limpio:,} (eliminadas: {n_crudo - n_limpio:,})")

print("=== 4. Balance de clases ===")
clases = {str(int(r["label"])): r["count"] for r in limpio.groupBy("label").count().collect()}
limpio.groupBy("label").count().orderBy("label").show()
n_falla = clases.get("1", 0)
print(f"Prevalencia de FALLA: {n_falla / n_limpio:.2%} (= línea base del PR-AUC)")
print("Fallas por tipo de equipo:")
limpio.groupBy("entidad_tipo").agg(F.count("*").alias("ventanas"),
                                   F.sum("label").cast("int").alias("fallas")).orderBy(F.desc("fallas")).show()

print("=== 5. Resumen estadístico ===")
resumen_df = limpio.select(C.COLS_NUMERICAS).summary("mean", "stddev", "min", "50%", "max")
resumen_df.show()
resumen = {c: {} for c in C.COLS_NUMERICAS}
for fila in resumen_df.collect():
    clave = {"50%": "p50"}.get(fila["summary"], fila["summary"])
    for c in C.COLS_NUMERICAS:
        resumen[c][clave] = float(fila[c]) if fila[c] is not None else None

print("=== 6. Outliers por regla IQR (se REPORTAN, no se borran) ===")
cuartiles = np.array(limpio.approxQuantile(C.COLS_NUMERICAS, [0.25, 0.75], 0.01))
q1, q3 = cuartiles[:, 0], cuartiles[:, 1]
iqr = q3 - q1
lim_inf, lim_sup = q1 - 1.5 * iqr, q3 + 1.5 * iqr
tasa_global = n_falla / n_limpio
outliers = []
for c, lo, hi in zip(C.COLS_NUMERICAS, lim_inf, lim_sup):
    fuera = limpio.filter(~F.col(c).between(float(lo), float(hi)))
    n_fuera = fuera.count()
    tasa = fuera.filter(F.col("label") == 1.0).count() / n_fuera if n_fuera else 0.0
    outliers.append({"columna": c, "lim_inf": float(lo), "lim_sup": float(hi),
                     "fuera": n_fuera, "tasa_falla": tasa})
    print(f"  {c:<18} rango [{lo:9.2f}, {hi:9.2f}]  fuera: {n_fuera:>7,}  "
          f"% falla entre ellos: {tasa:6.2%} (global {tasa_global:.2%})")

print("=== 7. Correlación entre columnas numéricas (matriz NumPy) ===")
vec = VectorAssembler(inputCols=C.COLS_NUMERICAS, outputCol="v",
                      handleInvalid="skip").transform(limpio)
corr = Correlation.corr(vec, "v").first()[0].toArray()
np.set_printoptions(precision=2, suppress=True, linewidth=150)
print(C.COLS_NUMERICAS)
print(corr)

print("=== 8. Guardar dataset limpio ===")
limpio.write.mode("overwrite").parquet(C.RUTA_LIMPIO)
print("Guardado en", C.RUTA_LIMPIO)

res.update({"filas_crudo": n_crudo, "filas_limpio": n_limpio, "eliminadas": n_crudo - n_limpio,
            "nulos": nulos, "clases": clases, "prevalencia": n_falla / n_limpio,
            "tasa_global": tasa_global, "outliers": outliers, "resumen": resumen,
            "correlacion": {"columnas": C.COLS_NUMERICAS, "matriz": np.round(corr, 4).tolist()}})
C.guardar_resultado("01_limpieza", res)
spark.stop()
