"""E6 · Laboratorio 15: cargar el modelo guardado en un proceso NUEVO y puntuar datos nuevos (Listado A.8)."""
import sys
import json
from pyspark.sql import functions as F
from pyspark.ml import PipelineModel
from pyspark.ml.functions import vector_to_array
import comun as C

VERSION = sys.argv[2] if len(sys.argv) > 2 else "v1"
RUTA_NUEVOS = sys.argv[1] if len(sys.argv) > 1 else C.RUTA_NUEVOS
RUTA_SALIDA = ("/data/predictions/resultados.parquet" if VERSION == "v1"
               else f"/data/predictions/resultados_{VERSION}.parquet")

spark = C.crear_spark("05_inferencia_batch")
ruta_modelo = f"{C.RUTA_MODELOS}/{C.NOMBRE_MODELO}_{VERSION}"
modelo = PipelineModel.load(ruta_modelo)   # el bestModel del CrossValidator ES un PipelineModel
with open(f"{ruta_modelo}/info_modelo.json", encoding="utf-8") as f:
    info = json.load(f)
etapas = [type(s).__name__ for s in modelo.stages]
print("Etapas cargadas:", etapas)
print(f"Umbral de la versión {VERSION}: {info['umbral']}")

nuevos = spark.read.parquet(RUTA_NUEVOS)
faltan = set(info["columnas_entrada"]) - set(nuevos.columns)   # contrato de entrada
if faltan:
    raise ValueError(f"Los datos nuevos no traen las columnas: {faltan}")

tiene_etiqueta = C.COL_OBJETIVO in nuevos.columns
nuevos = C.limpiar(nuevos, con_objetivo=tiene_etiqueta)        # MISMA limpieza que en entrenamiento
pred = (modelo.transform(nuevos)
        .withColumn("prob_falla", vector_to_array("probability")[1])
        .withColumn("alerta", (F.col("prob_falla") >= info["umbral"]).cast("double"))
        .withColumn("version_modelo", F.lit(VERSION))
        .withColumn("fecha_inferencia", F.current_timestamp())).cache()

salida = pred.select(*C.COLS_ID, *info["columnas_entrada"], "prob_falla", "alerta",
                     "version_modelo", "fecha_inferencia")
salida.write.mode("overwrite").parquet(RUTA_SALIDA)
n, n_alertas = pred.count(), pred.filter(F.col("alerta") == 1.0).count()
print(f"Lecturas puntuadas: {n:,} | alertas de falla: {n_alertas:,} ({n_alertas / n:.2%})")
salida.select(*C.COLS_ID, "variable", "entidad_tipo", "prob_falla", "alerta") \
      .orderBy(F.desc("prob_falla")).show(8, truncate=False)

res = {"version": VERSION, "etapas": etapas, "umbral": info["umbral"], "ruta_nuevos": RUTA_NUEVOS,
       "lecturas": n, "alertas": n_alertas, "porcentaje_alertas": n_alertas / n,
       "referencia_test": info["metricas_test"]}
if tiene_etiqueta:                 # si los datos nuevos traen la verdad, medimos
    cm = C.matriz_confusion(pred, "alerta")
    m = C.metricas(cm)
    m["pr_auc"] = C.auc(pred, "areaUnderPR")
    C.imprimir_matriz("Datos nuevos vs. realidad", cm, m)
    print("  Referencia en test al entrenar:", info["metricas_test"])
    res["cm"], res["metricas"] = cm, m
    por_tipo = (pred.groupBy("entidad_tipo")
                .agg(F.count("*").alias("ventanas"), F.sum("alerta").cast("int").alias("alertas"),
                     F.sum("label").cast("int").alias("fallas_reales"))
                .orderBy(F.desc("fallas_reales"), F.desc("alertas")))
    por_tipo.show()
    res["alertas_por_tipo"] = [r.asDict() for r in por_tipo.collect()]
print("Resultados en", RUTA_SALIDA)
C.guardar_resultado("05_inferencia" if VERSION == "v1" else f"05_inferencia_{VERSION}", res)
spark.stop()
