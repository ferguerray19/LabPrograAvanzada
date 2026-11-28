"""E5 · Laboratorio 14: PCA, K-Means, Silhouette y anomalías por distancia al centroide (Listado A.7).

Diferencia con el listado: se usan COLS_NO_SUPERVISADO (comportamiento del sensor), no la hora
ni la bandera delta_faltante, que no describen un régimen de operación.
"""
import numpy as np
from pyspark.sql import functions as F
from pyspark.sql.types import DoubleType
from pyspark.sql.window import Window
from pyspark.ml import Pipeline
from pyspark.ml.feature import PCA
from pyspark.ml.clustering import KMeans
from pyspark.ml.evaluation import ClusteringEvaluator
import comun as C

spark = C.crear_spark("04_no_supervisado")
df = spark.read.parquet(C.RUTA_LIMPIO)
COLS = C.COLS_NO_SUPERVISADO
res = {"columnas": COLS}

# Solo columnas numéricas, imputadas y ESCALADAS. La etiqueta no se usa para aprender.
prep = Pipeline(stages=C.construir_preprocesado(con_categoricas=False, columnas=COLS)).fit(df)
cols_sel = list(dict.fromkeys([*C.COLS_ID, "entidad_tipo", "variable", *COLS, "label", "features"]))
datos = prep.transform(df).select(*cols_sel).cache()

print("=== 1. PCA: varianza explicada ===")
n = len(COLS)
var = PCA(k=n, inputCol="features", outputCol="tmp").fit(datos).explainedVariance.toArray()
for i, (v, a) in enumerate(zip(var, np.cumsum(var)), start=1):
    print(f"  PC{i}: {v:6.2%}   acumulada {a:6.2%}")
res["varianza"], res["acumulada"] = var.tolist(), np.cumsum(var).tolist()
K_PCA = min(3, n)                                    # el laboratorio pide 3 componentes
modelo_pca = PCA(k=K_PCA, inputCol="features", outputCol="pca_features").fit(datos)
datos_pca = modelo_pca.transform(datos).cache()
print("Cargas (peso de cada columna en cada componente):")
res["cargas"] = {}
for col, fila in zip(COLS, modelo_pca.pc.toArray()):
    print(f"  {col:<18} {np.round(fila, 2)}")
    res["cargas"][col] = np.round(fila, 4).tolist()

print("\n=== 2. K-Means: barrido de K (codo + Silhouette) ===")
evaluador = ClusteringEvaluator(featuresCol="pca_features", predictionCol="cluster",
                                metricName="silhouette")
resultados = []
for k in range(2, 9):
    km = KMeans(k=k, seed=C.SEMILLA, featuresCol="pca_features", predictionCol="cluster").fit(datos_pca)
    sil = evaluador.evaluate(km.transform(datos_pca))
    resultados.append((k, km.summary.trainingCost, sil))
    print(f"  K={k}  WCSS={km.summary.trainingCost:14,.1f}  Silhouette={sil:.4f}")
res["barrido"] = [{"k": k, "wcss": w, "silhouette": s} for k, w, s in resultados]
K = max(resultados, key=lambda r: r[2])[0]            # mayor Silhouette (se contrasta con el codo)
km = KMeans(k=K, seed=C.SEMILLA, featuresCol="pca_features", predictionCol="cluster").fit(datos_pca)
asignados = km.transform(datos_pca).cache()
print(f"K elegido = {K} | tamaños = {km.summary.clusterSizes}")
res["k"], res["tamanos"] = K, list(km.summary.clusterSizes)

print("\n=== 3. ¿Qué régimen representa cada cluster? (promedios de las columnas) ===")
perfil = (asignados.groupBy("cluster")
          .agg(F.count("*").alias("lecturas"),
               *[F.round(F.avg(c), 3).alias(c) for c in COLS],
               F.round(F.avg("label"), 4).alias("tasa_falla"))
          .orderBy("cluster"))
perfil.show()
tipo_dom = {r["cluster"]: r["entidad_tipo"] for r in
            asignados.groupBy("cluster", "entidad_tipo").count()
            .withColumn("rk", F.row_number().over(
                Window.partitionBy("cluster").orderBy(F.desc("count"))))
            .filter("rk = 1").collect()}


def nombrar(r):
    """Nombre del régimen según sus promedios (z = desvíos respecto de lo habitual del sensor)."""
    if r["frac_confiable"] < 0.9:
        return "sensor degradado (lecturas no confiables)"
    if r["desv_z"] >= 1:
        sentido = "subiendo" if r["delta_z"] > 0.5 else "bajando" if r["delta_z"] < -0.5 else "sin tendencia"
        return f"oscilando dentro de la ventana, {sentido}"
    if r["delta_z"] >= 1:
        return "salto hacia arriba (queda sobre su nivel habitual)"
    if r["delta_z"] <= -1:
        return "descenso respecto de la ventana anterior"
    if r["desv_z"] < 0.1:
        return "reposo / señal estable"
    return "operación normal con variación moderada"


res["regimenes"] = []
for r in perfil.collect():
    d = r.asDict()
    d["nombre"] = nombrar(d)
    d["tipo_dominante"] = tipo_dom.get(d["cluster"])
    res["regimenes"].append(d)
    print(f"  cluster {d['cluster']}: {d['nombre']:<34} tipo dominante: {d['tipo_dominante']:<12} "
          f"tasa de falla {d['tasa_falla']:.2%}")

print("\n=== 4. Anomalías: distancia de cada lectura a SU centroide ===")
centros = np.array(km.clusterCenters())   # matriz NumPy (K x K_PCA), viaja en el closure


@F.udf(returnType=DoubleType())
def distancia_centroide(v, c):
    return float(np.linalg.norm(v.toArray() - centros[c]))


con_dist = asignados.withColumn("distancia", distancia_centroide("pca_features", "cluster"))
umbrales = con_dist.groupBy("cluster").agg(
    F.percentile_approx("distancia", 0.99, 10000).alias("umbral_p99"))
anomalias = (con_dist.join(umbrales, "cluster")
             .withColumn("anomalia", (F.col("distancia") > F.col("umbral_p99")).cast("int"))).cache()

print("¿Las anomalías coinciden con fallas reales?")
tabla = (anomalias.groupBy("anomalia")
         .agg(F.count("*").alias("lecturas"), F.sum("label").cast("int").alias("fallas_reales"),
              F.round(F.avg("label"), 4).alias("tasa_falla"))
         .orderBy("anomalia"))
tabla.show()
res["anomalias"] = [r.asDict() for r in tabla.collect()]
(anomalias.select(*C.COLS_ID, "variable", "cluster", "distancia", "umbral_p99", "anomalia")
 .write.mode("overwrite").parquet("/data/predictions/anomalias.parquet"))
print("Anomalías guardadas en /data/predictions/anomalias.parquet")
C.guardar_resultado("04_no_supervisado", res)
spark.stop()
