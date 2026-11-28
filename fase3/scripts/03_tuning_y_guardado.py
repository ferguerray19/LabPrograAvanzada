"""E4 · Laboratorios 13 y 15: desbalance, CrossValidator, umbral y guardado del modelo (Listado A.6).

Uso:  03_tuning_y_guardado.py [version] [--excluir col1,col2]
  v1 (por defecto): todas las columnas de la ficha.
  v2: --excluir alimentador_id  (ver la sección de inferencia: v1 aprendió un atajo por alimentador)
"""
import json
import os
import sys
import time
import datetime
from pyspark.sql import functions as F
from pyspark.ml import Pipeline
from pyspark.ml.classification import RandomForestClassifier
from pyspark.ml.tuning import ParamGridBuilder, CrossValidator
from pyspark.ml.functions import vector_to_array
import comun as C

args = [a for a in sys.argv[1:] if not a.startswith("--")]
VERSION = args[0] if args else "v1"
EXCLUIR = sys.argv[sys.argv.index("--excluir") + 1].split(",") if "--excluir" in sys.argv else []
C.COLS_NUMERICAS = [c for c in C.COLS_NUMERICAS if c not in EXCLUIR]
C.COLS_CATEGORICAS = [c for c in C.COLS_CATEGORICAS if c not in EXCLUIR]
spark = C.crear_spark(f"03_tuning_y_guardado_{VERSION}")
df = spark.read.parquet(C.RUTA_LIMPIO)
train, test = df.randomSplit([0.8, 0.2], seed=C.SEMILLA)            # mismo test que en el Lab 12
train_cv, valid = train.randomSplit([0.85, 0.15], seed=C.SEMILLA)   # valid: solo para elegir el umbral
res = {"version": VERSION, "excluidas": EXCLUIR}
print(f"Versión {VERSION} | columnas excluidas: {EXCLUIR or 'ninguna'}")

# 1) Pesos por clase calculados SOLO con datos de entrenamiento: w_c = N / (2 * N_c)
conteo = {r["label"]: r["count"] for r in train_cv.groupBy("label").count().collect()}
n_normal, n_falla = conteo.get(0.0, 0), conteo.get(1.0, 0)
n_total = n_normal + n_falla
w_falla, w_normal = n_total / (2 * n_falla), n_total / (2 * n_normal)
print(f"Fallas en train: {n_falla:,} de {n_total:,} | peso FALLA = {w_falla:.2f} | peso NORMAL = {w_normal:.4f}")
res["pesos"] = {"n_falla": n_falla, "n_total": n_total, "peso_falla": w_falla, "peso_normal": w_normal}
train_cv = train_cv.withColumn("peso", F.when(F.col("label") == 1.0, w_falla)
                                        .otherwise(w_normal)).cache()

# 2) Pipeline COMPLETO como estimador: cada pliegue ajusta su propio Imputer/Scaler (sin fuga)
rf = RandomForestClassifier(labelCol="label", featuresCol="features",
                            weightCol="peso", seed=C.SEMILLA)
pipeline = Pipeline(stages=C.construir_preprocesado() + [rf])
malla = (ParamGridBuilder()
         # El runbook propone [5, 8, 10]; nuestra curva de sobreajuste (02) muestra que el
         # PR-AUC de test sigue subiendo hasta maxDepth 10-15 y la brecha aparece en 15.
         .addGrid(rf.maxDepth, [8, 12, 15])
         .addGrid(rf.numTrees, [20, 50])
         .build())                       # 6 combinaciones x 3 pliegues = 18 entrenamientos + 1
cv = CrossValidator(estimator=pipeline, estimatorParamMaps=malla,
                    evaluator=C.evaluador_auc("areaUnderPR"),
                    numFolds=3, parallelism=2, seed=C.SEMILLA)
t0 = time.time()
cv_model = cv.fit(train_cv)
res["tiempo_cv_s"] = round(time.time() - t0, 1)
print(f"CrossValidator terminado en {res['tiempo_cv_s']:.0f} s")

print("\n  PR-AUC medio (3 pliegues) por combinación:")
res["cv"] = []
for params, valor in sorted(zip(malla, cv_model.avgMetrics), key=lambda x: -x[1]):
    p = {q.name: v for q, v in params.items()}
    print("   ", p, f"-> {valor:.4f}")
    res["cv"].append({**p, "pr_auc": valor})
mejor = cv_model.bestModel                     # PipelineModel: preprocesado + bosque
mejor_rf = mejor.stages[-1]
print(f"Mejor: maxDepth={mejor_rf.getMaxDepth()} numTrees={mejor_rf.getNumTrees}")
res["mejor"] = {"maxDepth": mejor_rf.getMaxDepth(), "numTrees": mejor_rf.getNumTrees}

# 3) Elegir el umbral de decisión con el conjunto de VALIDACIÓN (nunca con test)
prob = lambda d: mejor.transform(d).withColumn("p_falla", vector_to_array("probability")[1])
pred_valid = prob(valid).cache()
print("\n  Umbral | Precision | Recall | F1   (validación)")
tabla = []
for u in [0.95, 0.9, 0.85, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1]:
    m = C.metricas(C.matriz_confusion(
        pred_valid.withColumn("pred_u", (F.col("p_falla") >= u).cast("double")), "pred_u"))
    tabla.append((u, m))
    print(f"  {u:>5} | {m['precision']:9.4f} | {m['recall']:6.4f} | {m['f1']:.4f}")
res["umbrales"] = [{"umbral": u, "precision": m["precision"], "recall": m["recall"], "f1": m["f1"]}
                   for u, m in tabla]
UMBRAL = max(tabla, key=lambda t: t[1]["f1"])[0]   # criterio: máximo F1 en validación
print(f"Umbral elegido: {UMBRAL}")
res["umbral"] = UMBRAL

# 4) Evaluación FINAL en test, una sola vez
pred_test = prob(test).withColumn("alerta", (F.col("p_falla") >= UMBRAL).cast("double")).cache()
cm = C.matriz_confusion(pred_test, "alerta")
m = C.metricas(cm)
m["roc_auc"] = C.auc(pred_test, "areaUnderROC")
m["pr_auc"] = C.auc(pred_test, "areaUnderPR")
C.imprimir_matriz(f"TEST · Random Forest ponderado · umbral {UMBRAL}", cm, m)
prevalencia = test.filter(F.col("label") == 1.0).count() / test.count()
print(f"  Línea base del PR-AUC (prevalencia en test) = {prevalencia:.4f}")
res["test"] = {**cm, **m}
res["prevalencia_test"] = prevalencia

# 5) Guardar el PipelineModel COMPLETO + una ficha con lo que el modelo no guarda
ruta = f"{C.RUTA_MODELOS}/{C.NOMBRE_MODELO}_{VERSION}"
mejor.write().overwrite().save(ruta)
info = {
    "version": VERSION,
    "fecha_entrenamiento": datetime.datetime.now().isoformat(timespec="seconds"),
    "spark": spark.version,
    "dataset": "ventanas de 5 min por sensor, días 2026-01-12 a 2026-01-17 (Sitio 3)",
    "columnas_entrada": C.COLS_NUMERICAS + C.COLS_CATEGORICAS,
    "columnas_excluidas": EXCLUIR,
    "columna_objetivo": C.COL_OBJETIVO,
    "umbral": UMBRAL,
    "criterio_umbral": "máximo F1 de la clase FALLA en validación (15 % de train)",
    "mejores_hiperparametros": res["mejor"],
    "metricas_test": {k: round(v, 4) for k, v in m.items()},
    "matriz_confusion_test": cm,
    "prevalencia_test": round(prevalencia, 4),
}
with open(f"{ruta}/info_modelo.json", "w", encoding="utf-8") as f:
    json.dump(info, f, indent=2, ensure_ascii=False)
res["ruta_modelo"] = ruta
res["archivos_modelo"] = sum(len(fs) for _, _, fs in os.walk(ruta))
print(f"\nModelo guardado en {ruta} ({res['archivos_modelo']} archivos)")
C.guardar_resultado("03_tuning" if VERSION == "v1" else f"03_tuning_{VERSION}", res)
spark.stop()
