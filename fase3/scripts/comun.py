"""comun.py: lo importan todos los scripts de la Fase 3.

PARTE A · Ficha del dataset -> la ÚNICA parte que se adapta a nuestro dataset.
PARTE B · Funciones comunes -> las del runbook (Listado A.3), más guardar_resultado().

Dataset: ventanas de 5 minutos por sensor (entidad_id + variable) del Terminal Puerto
Coquimbo, Sitio 3. Salen de la capa limpia de la Fase 2 con la lógica del Laboratorio 11
(ver 00_preparar_dataset.py). Una fila = un sensor durante 5 minutos.
"""
import json
import os

from pyspark.sql import SparkSession, functions as F
from pyspark.ml.feature import (Imputer, StringIndexer, OneHotEncoder,
                                VectorAssembler, StandardScaler)
from pyspark.ml.evaluation import BinaryClassificationEvaluator

# ================ PARTE A · FICHA DEL DATASET ================
RUTA_DATOS = "/data/processed/telemetria.parquet"     # ventanas 12-01 a 17-01 (00_preparar_dataset.py)
RUTA_NUEVOS = "/data/raw/nuevos_eventos.parquet"      # ventanas del 18-01: datos que el modelo nunca ve
COL_OBJETIVO = "etiqueta"        # 1 si alguna lectura de la ventana cayó dentro de una falla (en_falla)
VALOR_FALLA = 1
COLS_NUMERICAS = [               # disponibles en el momento de predecir, con el sensor transmitiendo
    "z_prom",          # cuánto se aleja el promedio de la ventana de lo habitual del sensor
    "desv_z",          # cuánto oscila dentro de la ventana, en unidades de su variación habitual
    "rango_z",         # máximo - mínimo de la ventana, en las mismas unidades
    "delta_z",         # cambio contra la ventana anterior del mismo sensor
    "frac_confiable",  # fracción de lecturas con sensor_confiable = true
    "n_lecturas",      # cuántas lecturas llegaron (un equipo desconectado deja de reportar)
    "delta_faltante",  # 1 si no había ventana anterior (bandera del lab 11)
    "hora_sin", "hora_cos",   # hora del día en un reloj: 23:00 y 00:00 quedan vecinas
]
COLS_CATEGORICAS = ["variable", "entidad_tipo", "peor_calidad", "alimentador_id"]
COLS_ID = ["entidad_id", "ventana_inicio"]                # identifican la fila; NO entran al modelo
COLS_DUPLICADO = ["entidad_id", "variable", "ventana_inicio"]   # la misma ventana del mismo sensor
RANGOS_VALIDOS = {               # límites físicos; fuera de rango -> nulo (lo rellena el Imputer)
    "frac_confiable": (0.0, 1.0),
    "hora_sin": (-1.0, 1.0),
    "hora_cos": (-1.0, 1.0),
    "n_lecturas": (1, 10_000),
}
# Para PCA y K-Means: solo lo que describe el comportamiento del sensor (sin hora ni banderas)
COLS_NO_SUPERVISADO = ["z_prom", "desv_z", "rango_z", "delta_z", "frac_confiable"]
# Columnas que JAMÁS pueden ser característica (verdad de terreno o identificadores)
COLS_PROHIBIDAS = ["etiqueta", "label", "en_falla", "falla_id", "tipo_falla", "severidad",
                   "entidad_id", "ventana_inicio", "fecha"]
SEMILLA = 42

RUTA_LIMPIO = "/data/processed/dataset_limpio.parquet"
RUTA_MODELOS = "/models"
NOMBRE_MODELO = "pipeline_fallas"
RUTA_RESULTADOS = "/data/resultados"


# ================ PARTE B · FUNCIONES COMUNES ================
def crear_spark(nombre_app):
    spark = (SparkSession.builder.appName(nombre_app)
             .config("spark.sql.shuffle.partitions", "16")
             .getOrCreate())
    spark.sparkContext.setLogLevel("WARN")
    return spark


def limpiar(df, con_objetivo=True):
    """Limpieza determinista: la MISMA en entrenamiento y en inferencia."""
    # 1) Tipos: a double. try_cast deja en nulo un texto inválido ("ERR") sin romper el job (ANSI de Spark 4).
    for c in COLS_NUMERICAS:
        df = df.withColumn(c, F.expr(f"try_cast(`{c}` AS DOUBLE)"))
    for c in COLS_CATEGORICAS:          # categorías como texto; un nulo pasa a categoría explícita
        df = df.withColumn(c, F.coalesce(F.col(c).cast("string"), F.lit("desconocido")))
    # 2) Valores físicamente imposibles -> nulo (después el Imputer los rellena)
    for c, (minimo, maximo) in RANGOS_VALIDOS.items():
        df = df.withColumn(c, F.when(F.col(c).between(minimo, maximo), F.col(c)))
    # 3) Ventanas duplicadas (p. ej., reenvíos del receptor TCP)
    df = df.dropDuplicates(COLS_DUPLICADO) if COLS_DUPLICADO else df.dropDuplicates()
    # 4) Etiqueta numérica: 1.0 = FALLA, 0.0 = NORMAL. Sin etiqueta no se puede entrenar.
    if con_objetivo:
        df = (df.filter(F.col(COL_OBJETIVO).isNotNull())
                .withColumn("label", F.when(F.col(COL_OBJETIVO) == VALOR_FALLA, 1.0)
                                      .otherwise(0.0)))
    return df


def construir_preprocesado(con_categoricas=True, columnas=None):
    """Etapas que APRENDEN de los datos (medianas, categorías, medias, desviaciones).
    Van dentro del Pipeline: se ajustan solo con train y viajan junto al modelo."""
    columnas = columnas or COLS_NUMERICAS
    assert not set(columnas + COLS_CATEGORICAS) & set(COLS_PROHIBIDAS), "¡Columna prohibida en el modelo!"
    num_imp = [f"{c}_imp" for c in columnas]
    etapas = [
        Imputer(inputCols=columnas, outputCols=num_imp, strategy="median"),
        VectorAssembler(inputCols=num_imp, outputCol="num_vec"),
        StandardScaler(inputCol="num_vec", outputCol="num_esc", withMean=True, withStd=True),
    ]
    entradas = ["num_esc"]
    if con_categoricas:
        for c in COLS_CATEGORICAS:
            etapas += [
                StringIndexer(inputCol=c, outputCol=f"{c}_idx", handleInvalid="keep"),
                OneHotEncoder(inputCols=[f"{c}_idx"], outputCols=[f"{c}_ohe"], handleInvalid="keep"),
            ]
            entradas.append(f"{c}_ohe")
    etapas.append(VectorAssembler(inputCols=entradas, outputCol="features"))
    return etapas


def matriz_confusion(pred, col_pred="prediction"):
    """TP, TN, FP, FN en UNA sola pasada distribuida (solo 4 números viajan al driver)."""
    real, dijo_falla = F.col("label") == 1.0, F.col(col_pred) == 1.0
    fila = pred.agg(
        F.sum((real & dijo_falla).cast("int")).alias("TP"),
        F.sum((~real & ~dijo_falla).cast("int")).alias("TN"),
        F.sum((~real & dijo_falla).cast("int")).alias("FP"),
        F.sum((real & ~dijo_falla).cast("int")).alias("FN"),
    ).first()
    return {k: int(fila[k] or 0) for k in ("TP", "TN", "FP", "FN")}


def metricas(cm):
    """Métricas de la clase FALLA (no el promedio ponderado, que engaña)."""
    TP, TN, FP, FN = cm["TP"], cm["TN"], cm["FP"], cm["FN"]
    precision = TP / (TP + FP) if TP + FP else 0.0
    recall = TP / (TP + FN) if TP + FN else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"exactitud": (TP + TN) / (TP + TN + FP + FN),
            "precision": precision, "recall": recall, "f1": f1}


def evaluador_auc(metrica):
    """metrica = 'areaUnderROC' o 'areaUnderPR'.
    Se usa la columna 'probability': en un árbol de decisión, 'rawPrediction' son
    CONTEOS de la hoja y producen un AUC engañoso."""
    return BinaryClassificationEvaluator(labelCol="label", rawPredictionCol="probability",
                                         metricName=metrica)


def auc(pred, metrica):
    return evaluador_auc(metrica).evaluate(pred)


def nombres_features(df_transformado, col="features", columnas=None):
    """Nombre legible de cada posición del vector 'features' (para importancias)."""
    columnas = columnas or COLS_NUMERICAS
    attrs = df_transformado.schema[col].metadata["ml_attr"]["attrs"]
    nombres = [n for _, n in sorted((a["idx"], a["name"]) for g in attrs.values() for a in g)]
    # StandardScaler no conserva los nombres: num_esc_0 -> primera columna numérica, etc.
    return [columnas[int(n.rsplit("_", 1)[1])] if n.startswith("num_esc_") else n
            for n in nombres]


def imprimir_matriz(titulo, cm, m):
    print(f"\n-- {titulo} --")
    print(f"                 Predijo FALLA   Predijo NORMAL")
    print(f"  Real FALLA     TP = {cm['TP']:>8,}   FN = {cm['FN']:>8,}")
    print(f"  Real NORMAL    FP = {cm['FP']:>8,}   TN = {cm['TN']:>8,}")
    print("  " + " | ".join(f"{k} = {v:.4f}" for k, v in m.items()))


def guardar_resultado(nombre, datos):
    """Deja las cifras de cada etapa en /data/resultados/<nombre>.json.
    Las leen 07_graficos.py, el informe final y el documento explicativo."""
    os.makedirs(RUTA_RESULTADOS, exist_ok=True)
    ruta = f"{RUTA_RESULTADOS}/{nombre}.json"
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(datos, f, indent=2, ensure_ascii=False, default=float)
    print(f"[resultados] {ruta}")
