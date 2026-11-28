"""E3 · Laboratorio 12: árbol, Random Forest y GBT, matriz de confusión y sobreajuste (Listado A.5)."""
import numpy as np
from pyspark.sql import functions as F
from pyspark.ml import Pipeline
from pyspark.ml.classification import (DecisionTreeClassifier, RandomForestClassifier,
                                       GBTClassifier)
import comun as C

spark = C.crear_spark("02_modelos_supervisados")
df = spark.read.parquet(C.RUTA_LIMPIO)
train, test = df.randomSplit([0.8, 0.2], seed=C.SEMILLA)

# Preprocesado ajustado SOLO con train y aplicado a ambos conjuntos
prep = Pipeline(stages=C.construir_preprocesado()).fit(train)
train_f = prep.transform(train).select("features", "label").cache()
test_f = prep.transform(test).select("features", "label").cache()
n_train, n_test = train_f.count(), test_f.count()
print(f"Train: {n_train:,} filas | Test: {n_test:,} filas")
res = {"train": n_train, "test": n_test, "modelos": {}}

# Línea base: el modelo "tonto" que siempre dice NORMAL
base = test_f.withColumn("prediction", F.lit(0.0))
cm = C.matriz_confusion(base)
m = C.metricas(cm)
C.imprimir_matriz("Línea base: siempre NORMAL", cm, m)
res["linea_base"] = {**cm, **m}

modelos = {
    "Árbol de decisión": DecisionTreeClassifier(labelCol="label", featuresCol="features",
                                                maxDepth=6, seed=C.SEMILLA),
    "Random Forest": RandomForestClassifier(labelCol="label", featuresCol="features",
                                            numTrees=30, maxDepth=8, seed=C.SEMILLA),
    "GBT": GBTClassifier(labelCol="label", featuresCol="features",
                         maxIter=30, maxDepth=5, stepSize=0.1, seed=C.SEMILLA),
}
ajustados = {}
for nombre, clf in modelos.items():
    modelo = clf.fit(train_f)
    pred_test = modelo.transform(test_f)
    cm = C.matriz_confusion(pred_test)
    m = C.metricas(cm)
    m["roc_auc"] = C.auc(pred_test, "areaUnderROC")
    m["pr_auc"] = C.auc(pred_test, "areaUnderPR")
    m["pr_auc_TRAIN"] = C.auc(modelo.transform(train_f), "areaUnderPR")
    C.imprimir_matriz(nombre, cm, m)
    ajustados[nombre] = modelo
    res["modelos"][nombre] = {**cm, **m}

print("\n=== Importancia de variables (Random Forest) ===")
nombres = C.nombres_features(test_f)
importancias = ajustados["Random Forest"].featureImportances.toArray()
res["importancias"] = []
for i in np.argsort(importancias)[::-1][:12]:
    print(f"  {nombres[i]:<34} {importancias[i]:.4f}")
    res["importancias"].append({"feature": nombres[i], "importancia": float(importancias[i])})

print("\n=== Curva de sobreajuste: árbol con distinta profundidad ===")
print("  maxDepth | PR-AUC train | PR-AUC test | brecha")
res["curva"] = []
for prof in [2, 4, 6, 10, 15, 20]:
    arbol = DecisionTreeClassifier(labelCol="label", featuresCol="features",
                                   maxDepth=prof, seed=C.SEMILLA).fit(train_f)
    a_tr = C.auc(arbol.transform(train_f), "areaUnderPR")
    a_te = C.auc(arbol.transform(test_f), "areaUnderPR")
    print(f"  {prof:>8} | {a_tr:12.4f} | {a_te:11.4f} | {a_tr - a_te:+.4f}")
    res["curva"].append({"maxDepth": prof, "train": a_tr, "test": a_te, "brecha": a_tr - a_te})
C.guardar_resultado("02_supervisados", res)
spark.stop()
