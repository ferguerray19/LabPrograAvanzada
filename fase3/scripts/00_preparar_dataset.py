"""00 · Puente Fase 2 -> Fase 3: de lecturas sueltas a ventanas de 5 minutos.

Entrada : /data/fase2/telemetria_limpia.parquet  (capa limpia y etiquetada de la Fase 2)
Salidas : /data/processed/telemetria.parquet       días 12-01 a 17-01 -> entrenar (E2 a E5)
          /data/raw/nuevos_eventos.parquet         día 18-01          -> datos nuevos (E6)
          /data/muestra/nuevos_eventos_muestra.parquet  muestra chica para el .zip

Reproduce la lógica del Laboratorio 11 (ventanas, z-scores, banderas), con una corrección:
la LÍNEA BASE de cada sensor (promedio y desviación habitual) se calcula SOLO con los días
de entrenamiento. Si se calculara con todos los días, la tabla de entrenamiento llevaría
información del 18-01 escondida en sus z-scores (fuga temporal, la limitación que el propio
Lab 11 dejó anotada). Así, el 18-01 es de verdad un día que el modelo nunca vio.
"""
import math

from pyspark.sql import functions as F
from pyspark.sql.window import Window
import comun as C

RUTA_SILVER = "/data/fase2/telemetria_limpia.parquet"
FECHA_CORTE = "2026-01-18"     # desde esta fecha (inclusive) los datos son "nuevos"
VENTANA = "5 minutes"          # elegida en el Ejercicio 1 del Lab 11

spark = C.crear_spark("00_preparar_dataset")
silver = spark.read.parquet(RUTA_SILVER)
n_lecturas = silver.count()
print(f"Lecturas de la Fase 2: {n_lecturas:,}")

# 1) Peor calidad de la ventana: las categorías se ordenan como números y se toma el máximo
NIVEL = {"ok": 0, "asentamiento": 1, "deriva": 2, "pegado": 3}
nivel = F.lit(None).cast("int")
for nombre, n in NIVEL.items():
    nivel = F.when(F.col("calidad_sensor") == nombre, n).otherwise(nivel)
peor = F.lit(None).cast("string")
for nombre, n in NIVEL.items():
    peor = F.when(F.col("nivel_peor") == n, nombre).otherwise(peor)

# 2) Ventanas de 5 minutos por sensor (entidad_id + variable)
ventanas = (
    silver.withColumn("nivel_calidad", nivel)
    .groupBy("entidad_id", "entidad_tipo", "alimentador_id", "variable",
             F.window("timestamp_utc", VENTANA).alias("w"))
    .agg(F.avg("valor").alias("prom"),
         F.stddev_samp("valor").alias("desv"),
         F.min("valor").alias("minimo"),
         F.max("valor").alias("maximo"),
         F.count("*").alias("n_lecturas"),
         F.avg(F.col("sensor_confiable").cast("double")).alias("frac_confiable"),
         F.max("nivel_calidad").alias("nivel_peor"),
         F.max(F.col("en_falla").cast("int")).alias("etiqueta"))      # la respuesta
    .withColumn("ventana_inicio", F.col("w.start"))
    .withColumn("peor_calidad", peor)
    .drop("w", "nivel_peor")
)

# 3) Línea base SOLO con días de entrenamiento y lecturas confiables (tabla chica -> broadcast)
linea_base = (silver.filter(F.col("sensor_confiable") & (F.col("fecha") < FECHA_CORTE))
              .groupBy("entidad_id", "variable")
              .agg(F.avg("valor").alias("base_prom"), F.stddev_samp("valor").alias("base_desv")))
n_series = linea_base.count()
con_base = ventanas.join(F.broadcast(linea_base), ["entidad_id", "variable"], "left")


def dividir_seguro(num, den):
    """Spark 4 (modo ANSI) lanza error al dividir por cero: si el denominador es 0, deja nulo."""
    return F.when(den > 0, num / den)


serie = Window.partitionBy("entidad_id", "variable").orderBy("ventana_inicio")
horas = F.hour("ventana_inicio") + F.minute("ventana_inicio") / 60.0
tabla = (
    con_base
    .withColumn("z_prom", dividir_seguro(F.col("prom") - F.col("base_prom"), F.col("base_desv")))
    .withColumn("desv_z", dividir_seguro(F.col("desv"), F.col("base_desv")))
    .withColumn("rango_z", dividir_seguro(F.col("maximo") - F.col("minimo"), F.col("base_desv")))
    .withColumn("delta_z", dividir_seguro(F.col("prom") - F.lag("prom").over(serie), F.col("base_desv")))
    .withColumn("hora_sin", F.sin(2 * math.pi * horas / 24))
    .withColumn("hora_cos", F.cos(2 * math.pi * horas / 24))
    # Nulos semánticos y estructurales (se resuelven aquí porque tienen una causa conocida)
    .withColumn("desv_z", F.when(F.col("n_lecturas") < 2, F.lit(0.0)).otherwise(F.col("desv_z")))
    .withColumn("delta_faltante", F.col("delta_z").isNull().cast("double"))
    .withColumn("alimentador_id", F.coalesce(F.col("alimentador_id").cast("string"), F.lit("ninguno")))
    .withColumn("fecha", F.to_date("ventana_inicio").cast("string"))
    .select("entidad_id", "entidad_tipo", "alimentador_id", "variable", "ventana_inicio",
            "n_lecturas", "z_prom", "desv_z", "rango_z", "delta_z", "frac_confiable",
            "hora_sin", "hora_cos", "delta_faltante", "peor_calidad", "etiqueta", "fecha")
).cache()
# z_prom, desv_z, rango_z y delta_z conservan sus nulos estadísticos: los rellena el Imputer
# DENTRO del Pipeline, ajustado solo con train.

n_total = tabla.count()
entrenamiento = tabla.filter(F.col("fecha") < FECHA_CORTE)
nuevos = tabla.filter(F.col("fecha") >= FECHA_CORTE)
entrenamiento.write.mode("overwrite").partitionBy("fecha").parquet(C.RUTA_DATOS)
nuevos.write.mode("overwrite").parquet(C.RUTA_NUEVOS)
(nuevos.orderBy(F.rand(C.SEMILLA)).limit(5000).coalesce(1)
 .write.mode("overwrite").parquet("/data/muestra/nuevos_eventos_muestra.parquet"))

res = {"lecturas": n_lecturas, "series_linea_base": n_series, "fecha_corte": FECHA_CORTE,
       "ventana": VENTANA, "ventanas_total": n_total}
for nombre, df in (("entrenamiento", entrenamiento), ("nuevas", nuevos)):
    fila = df.agg(F.count("*").alias("n"), F.sum("etiqueta").alias("f")).first()
    res[f"ventanas_{nombre}"], res[f"fallas_{'entrenamiento' if nombre == 'entrenamiento' else 'nuevas'}"] = fila["n"], int(fila["f"] or 0)
res["nulos"] = tabla.select([F.sum(F.col(c).isNull().cast("int")).alias(c)
                             for c in ("z_prom", "desv_z", "rango_z", "delta_z")]).first().asDict()

print(f"Series con línea base (solo días < {FECHA_CORTE}): {n_series}")
print(f"Ventanas: {n_total:,} | entrenamiento: {res['ventanas_entrenamiento']:,} "
      f"({res['fallas_entrenamiento']:,} con falla) | nuevas: {res['ventanas_nuevas']:,} "
      f"({res['fallas_nuevas']:,} con falla)")
print("Nulos estadísticos (los imputa el Pipeline):", res["nulos"])
C.guardar_resultado("00_preparacion", res)
spark.stop()
