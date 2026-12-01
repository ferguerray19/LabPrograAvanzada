# Informe final · Proyecto Transversal

**Terminal Puerto Coquimbo, Sitio 3 · Detección de fallas en equipos a partir de telemetría**
Programación Avanzada · Ingeniería en Computación · Universidad de La Serena
**Grupo Los Dockers** · Integrantes: Felipe Segura, Fernando Guerra, Benjamin Molina, Ignacio Araya, Gabriel Muñoz, Leandro González

Todas las cifras salen de las ejecuciones del 28-11-2026 (`logs\`, `data\resultados\*.json`) y de las evidencias de las Fases 1 y 2. Las figuras están en `data\figuras\`.

---

## 1. Arquitectura

```
 FASE 1 (Docker Compose)              FASE 2 (clúster Spark)            FASE 3 (mismo clúster, MLlib)
 simulador-puerto ──TCP──► ingestor-tcp ──► data/raw/*.jsonl ──► ETL PySpark ──► telemetria_limpia.parquet
 multiprocessing (4-8)     asyncio +         10.000.014 eventos     esquema, limpieza,     │
 procesos                  backpressure                             etiqueta (range join)  ▼
                                                               00 ventanas 5 min ─► 01 limpieza ─► 02/03 modelos
                                                                      │                           │  PipelineModel v1
                                                                      └─► 18-01 (nuevos) ─► 05 inferencia ─► alertas
                                                                                           06 PSI (drift)
 spark-master (:8090 UI, :7077) + spark-worker-1 + spark-worker-2 · 2 cores y 2 GB por worker · mem_limit 3 GB
```

### Decisiones técnicas

| Tema | Decisión | Evidencia propia |
|---|---|---|
| **GIL** | El simulador genera datos con **procesos**: el cálculo es CPU y el GIL deja un solo hilo ejecutando bytecode por proceso. | Con 2 M de eventos y sin disco: hilos se estancan en ~2,0x desde 2 hilos; procesos llegan a 7,5x con 4 y 11,2x con 8 (`bench/hilos_vs_procesos.csv`). La corrida completa (10 M) escala 6,25x con 8 procesos (eficiencia 78 %). |
| **asyncio y backpressure** | El receptor es un solo hilo con `asyncio`, porque recibir por red es espera de E/S. Escribe con `await writer.drain()` y confirma cada conexión solo después de `flush` + `fsync`. | Demo 28-11: 1.000.073 eventos de 4 procesos en 3,75 s, los 4 archivos cerrados "completo". |
| **cgroups** | Cada contenedor tiene `mem_limit`. Al superarlo, el OOM killer lo termina con código 137. | `OOMKilled=true ExitCode=137` provocado en el laboratorio Docker. El ingestor necesita ~46 MiB: con 32 MiB muere (347.344 eventos en disco) y con 48 MiB termina. En la Fase 3 los workers llegaron a ~1,46 GiB de 3 GiB durante el CrossValidator. |
| **DNS de Compose** | Los servicios se encuentran por nombre (`spark-master`, `ingestor-tcp`), nunca por IP; dentro de un contenedor `localhost` es el propio contenedor. | `spark://spark-master:7077`, `TCP_HOST=ingestor-tcp`. |
| **Py4J** | El código Python solo arma el plan y lo envía a la JVM por Py4J. Las UDF de Python obligan a serializar cada fila entre JVM y Python, así que se usan solo donde no hay alternativa (distancia al centroide con NumPy). | `04_no_supervisado.py`. |
| **DAG** | Las transformaciones son perezosas; cada acción lanza un job; los stages se cortan en cada shuffle. `cache()` evita recalcular lo que se usa varias veces (ventanas, train/test). | UI :4040 durante cada `spark-submit`. |
| **Versión** | Se reutiliza el clúster de la Fase 2 sin cambiarlo (el runbook lo permite): proyecto Compose `sitio3-fase2`, imagen `lab-spark:4.0.1` (Spark 4.0.1, NumPy 2.2.6) y el mismo `Dockerfile`, una sola imagen para master y workers. | `Dockerfile`, E1: 2 workers ALIVE, NumPy en todos. |

## 2. Ficha del dataset

**Origen.** Capa limpia de la Fase 2: 6.395.323 lecturas de 111 entidades y 21 variables entre el 12-01 y el 18-01 de 2026, con 9 fallas inyectadas cuya verdad de terreno se conoce.

**Unidad de observación.** Una lectura suelta no dice si hay falla, así que se usa **un sensor (`entidad_id` + `variable`) durante 5 minutos**, la ventana elegida en el Ejercicio 1 del Laboratorio 11. Resultado: 654.789 ventanas.

**Corrección de fuga temporal.** La línea base de cada sensor (promedio y desviación habituales) se calcula **solo con los días 12-01 a 17-01** (328 series). El 18-01 se separa como datos nuevos (92.448 ventanas, 72 con falla), alternativa que el runbook permite en E6.1. El Laboratorio 11 calculaba la línea base con todos los días y había dejado esa fuga anotada.

| Rol | Columnas |
|---|---|
| Objetivo | `etiqueta` (1 si alguna lectura de la ventana cae dentro de una falla) |
| Numéricas | `z_prom`, `desv_z`, `rango_z`, `delta_z`, `frac_confiable`, `n_lecturas`, `delta_faltante`, `hora_sin`, `hora_cos` |
| Categóricas | `variable`, `entidad_tipo`, `peor_calidad`, `alimentador_id` |
| Identificador | `entidad_id`, `ventana_inicio` |
| Prohibidas (fuga) | `en_falla`, `falla_id`, `tipo_falla`, `severidad`, `fecha`: solo existen porque conocemos la verdad de terreno |

**Limpieza (E2).** Entrenamiento: 562.341 ventanas y 0 eliminadas, porque la Fase 2 ya quitó los duplicados exactos y no hay etiquetas nulas. Las reglas quedan en `limpiar()` para los datos de mañana: `try_cast`, rangos físicos y duplicados por (sensor, ventana).

| Nulos | Cantidad | Causa | Tratamiento |
|---|---|---|---|
| `desv_z` con una sola lectura | — | semántica: no hay dispersión observable | 0 en `00_preparar_dataset.py` |
| `alimentador_id` | — | estructural: el equipo no tiene alimentador | categoría `"ninguno"` |
| `delta_z` | 3.194 (0,57 %) | primera ventana de cada serie | bandera `delta_faltante` + mediana del Imputer |
| `z_prom`, `rango_z` | 2.868 (0,51 %) | sensores con desviación habitual 0 (división por cero bajo ANSI) | mediana del Imputer **dentro del Pipeline** |

**Outliers (regla IQR, se reportan y no se borran).** Entre las ventanas con `frac_confiable` fuera de rango hay **17,1 % de fallas**, contra 0,68 % global. Con `n_lecturas` atípico la tasa es 8,8 %, y con `z_prom` atípico, 1,7 %. Borrar esos outliers habría eliminado justo los casos que el modelo debe detectar.

**Desbalance.** 3.839 fallas de 562.341 ventanas: **prevalencia 0,68 %**, que es la línea base del PR-AUC. Las fallas se concentran en reefers (2.382), fajas (1.425) y alimentadores (32).

## 3. Laboratorio 12 · Modelos supervisados (E3)

División 80/20 con `seed=42` (449.884 / 112.457). El preprocesado se ajusta solo con train. Métricas de la clase FALLA en test, umbral 0,5:

| Modelo | TP | FP | FN | Precisión | Recall | F1 | ROC-AUC | PR-AUC |
|---|---|---|---|---|---|---|---|---|
| Línea base (siempre NORMAL) | 0 | 0 | 771 | 0 | 0 | 0 | — | 0,0069 |
| Árbol (maxDepth 6) | 148 | 1 | 623 | 0,993 | 0,192 | 0,322 | 0,744 | 0,504 |
| Random Forest (30 · 8) | 108 | 1 | 663 | 0,991 | 0,140 | 0,246 | 0,936 | 0,453 |
| GBT (30 · 5) | 151 | 1 | 620 | 0,993 | 0,196 | 0,327 | 0,964 | 0,541 |

El modelo tonto tiene **99,31 % de exactitud y no detecta ninguna falla**: por eso se evalúa con PR-AUC y recall. Con umbral 0,5 los modelos casi no dan falsas alarmas, pero detectan solo 1 de cada 5 fallas.

**Sobreajuste (árbol, PR-AUC).** La brecha se abre en profundidad 15 y explota en 20:

| maxDepth | 2 | 4 | 6 | 10 | 15 | 20 |
|---|---|---|---|---|---|---|
| Train | 0,303 | 0,418 | 0,495 | 0,559 | 0,634 | 0,728 |
| Test | 0,314 | 0,441 | 0,504 | 0,579 | 0,597 | 0,542 |
| Brecha | −0,011 | −0,023 | −0,009 | −0,020 | +0,036 | **+0,186** |

**Importancias (Random Forest).** `z_prom` (0,203), `n_lecturas` (0,140), `entidad_tipo = faja` (0,083), `peor_calidad = deriva` (0,071) y `desv_z` (0,057). Tienen sentido físico: un sensor lejos de su nivel, un equipo que deja de reportar o un instrumento degradado. `alimentador_id = 2` también aparece (0,038), y eso se volvió importante en la sección 5.

## 4. Laboratorio 13 · Desbalance, tuning y umbral (E4)

- **Tres conjuntos.** Test (20 %) intacto hasta el final; del resto, 15 % para validación (elegir el umbral) y 85 % para el CrossValidator.
- **Pesos por clase con train:** w = N / (2·N_c) → FALLA **73,76**, NORMAL **0,503** (2.591 fallas de 382.201).
- **CrossValidator sobre el Pipeline completo** (Imputer, Scaler, Indexers y OneHot se ajustan en cada pliegue: sin fuga), 3 pliegues, optimizando PR-AUC. La malla usa maxDepth **[8, 12, 15]** en vez del [5, 8, 10] del runbook, porque la curva de la sección 3 muestra que el test mejora hasta 10-15. Tardó 328 s.

| maxDepth · árboles | 15 · 50 | 15 · 20 | 12 · 20 | 12 · 50 | 8 · 20 | 8 · 50 |
|---|---|---|---|---|---|---|
| PR-AUC medio CV | **0,373** | 0,368 | 0,359 | 0,356 | 0,310 | 0,293 |

**Umbral (en validación):**

| Umbral | 0,95 | 0,90 | 0,85 | **0,80** | 0,70 | 0,60 | 0,50 |
|---|---|---|---|---|---|---|---|
| Precisión | 0,379 | 0,372 | 0,440 | **0,396** | 0,345 | 0,254 | 0,138 |
| Recall | 0,300 | 0,380 | 0,526 | **0,698** | 0,763 | 0,811 | 0,885 |
| F1 | 0,335 | 0,376 | 0,479 | **0,505** | 0,475 | 0,387 | 0,239 |

Se eligió **0,8**, el máximo F1. Con pesos, las probabilidades se inflan y el óptimo queda sobre 0,5, como anticipa el runbook. Para la operación significa detectar ~7 de cada 10 fallas aceptando que ~6 de cada 10 alarmas sean falsas: en un reefer, revisar de más cuesta menos que perder la carga.

**Evaluación final en test (una sola vez), modelo v1:** TP 553 · FN 218 · FP 815 · TN 110.871. **Precisión 0,404 · recall 0,717 · F1 0,517 · ROC-AUC 0,985 · PR-AUC 0,412** (línea base 0,0069, es decir 60 veces la prevalencia). Los pesos y el umbral suben el recall de 0,14 a 0,72. El PR-AUC no mejora respecto del GBT sin pesos (0,541): los pesos cambian dónde corta el modelo, no cuánto separa las clases.

**Persistencia.** `models\pipeline_fallas_v1` (PipelineModel completo, 105 archivos) + `info_modelo.json`, con la versión, las columnas de entrada, el umbral y su criterio, los hiperparámetros y las métricas de test. El umbral se guarda aparte porque es una decisión de negocio, no un parámetro aprendido.

## 5. Laboratorio 14 · PCA, K-Means y anomalías (E5)

Sin mirar la etiqueta, con `z_prom`, `desv_z`, `rango_z`, `delta_z` y `frac_confiable` imputadas y escaladas (`withMean=True`, porque PCA no centra).

- **PCA:** PC1 42,5 %, PC2 27,8 %, PC3 20,0 % → **90,2 % con 3 componentes**. PC1 es "oscilación" (`desv_z` y `rango_z`, correlación 0,98), PC2 es "nivel y cambio" (`z_prom`, `delta_z`) y PC3 es la confiabilidad del sensor.
- **K-Means:** el codo de WCSS cae en K=6 (de 1,01 M a 0,36 M) y la Silhouette máxima está en **K=7 (0,742)**. Se eligió 7; ambos criterios coinciden en 6-7.

| Cluster | Ventanas | Régimen | Tipo dominante | Tasa de falla |
|---|---|---|---|---|
| 1 | 274.062 | reposo / señal estable | reefer | 0,69 % |
| 4 | 121.822 | operación normal con variación moderada | reefer | 0,67 % |
| 6 | 54.618 | descenso respecto de la ventana anterior | reefer | 0,21 % |
| 3 | 41.063 | oscilando, bajando | reefer | 0,14 % |
| 0 | 39.850 | salto hacia arriba (sobre su nivel habitual) | reefer | 1,43 % |
| 2 | 29.780 | oscilando, subiendo | reefer | 0,62 % |
| 5 | 1.146 | sensor degradado (lecturas no confiables) | báscula | **17,0 %** |

**Anomalías** (distancia al centroide sobre el percentil 99 de su cluster, calculada con una UDF NumPy): 5.666 ventanas anómalas con **9,65 % de fallas**, contra 0,59 % del resto, **16 veces más**. Sin usar la etiqueta, el método concentra fallas.

## 6. Laboratorio 15 · Inferencia, drift y versionado (E6)

**Inferencia batch.** Un proceso nuevo (`05_inferencia_batch.py`) carga el PipelineModel, verifica el contrato de entrada, aplica la misma `limpiar()` y el umbral de `info_modelo.json`, y escribe `prob_falla`, `alerta`, `version_modelo` y `fecha_inferencia` en `data\predictions\resultados.parquet`.

**Resultado con el 18-01 (datos que el modelo nunca vio):** 92.448 ventanas, **324 alertas, TP 0, FN 72: recall 0**.

**Drift (PSI por columna, bins por deciles de la referencia).** Todas las columnas quedan **estables** (máximo 0,019 en `n_lecturas`). Para demostrar que el monitor funciona, se simuló una deriva de calibración de +0,5 desviaciones en `z_prom`: **PSI 2,39, cambio significativo**.

**Diagnóstico (`analisis_falla_nueva.py`).** Las 72 ventanas con falla son F003 (desconexión de `reefer_36`, 69 ventanas) y la cola de F008 (3).
1. En F003 la temperatura de `reefer_36` queda **4 desviaciones sobre su nivel** (z_prom 4,0), pero el modelo le asigna solo 0,19. **La desconexión de equipo nunca ocurrió en los días de entrenamiento**: es una falla novedosa, un **cambio de concepto** que el PSI no ve, porque las distribuciones de entrada son las mismas. Esto ilustra la diferencia entre *data drift* (detectable sin etiquetas) y *concept drift* (requiere etiquetas o fallas nuevas).
2. Las 324 falsas alarmas caen en los reefers 50-74 con el compresor apagado, los del alimentador afectado por F004 (apertura del alimentador 2, 14-01). El modelo aprendió un **atajo de contexto** ("reefer de ese alimentador con el compresor apagado = falla") en vez de la física.

**Versionado.** Siguiendo el runbook, v1 no se sobrescribe. Se entrenó **v2 sin `alimentador_id`** con el mismo procedimiento y el mismo test:

| | v1 (oficial) | v2 (candidata) |
|---|---|---|
| Mejor combinación | 15 · 50 | 15 · 20 |
| Precisión / recall / F1 en test | 0,404 / 0,717 / 0,517 | 0,463 / 0,603 / 0,524 |
| PR-AUC en test | **0,412** | 0,404 |
| Alertas el 18-01 (todas falsas) | 324 | **44 (−86 %)** |
| Recall el 18-01 | 0 | 0 |

v2 reduce mucho las falsas alarmas, pero **no gana en PR-AUC de test**, la métrica optimizada, así que **v1 sigue como versión oficial** y v2 queda guardada en `models\pipeline_fallas_v2` como candidata. Ninguna de las dos detecta F003, porque el problema no es la versión sino que el entrenamiento no contiene ese tipo de falla.

## 7. Conclusiones

1. **La arquitectura completa funciona de punta a punta:** simulador multiproceso → receptor asyncio → ETL en Spark → MLlib → inferencia batch con versión y monitoreo, todo en Docker con límites de memoria respetados.
2. **Con desbalance de 0,68 %, la exactitud no sirve.** El modelo tonto tiene 99,3 %. Con PR-AUC, pesos y un umbral elegido en validación, el modelo v1 detecta 72 % de las fallas del test, con PR-AUC 60 veces la línea base.
3. **La validación aleatoria sobreestima.** Ventanas vecinas del mismo episodio de falla caen en train y en test, así que el test aleatorio mide reconocer fallas ya vistas. El día separado en el tiempo muestra la realidad: una falla de tipo nuevo no se detecta y un atajo de contexto produce falsas alarmas.
4. **El PSI no basta:** detecta data drift (2,39 en la simulación), pero no un cambio de concepto con entradas estables. Hacen falta etiquetas de retroalimentación.

**Próximos pasos.** (a) Validación cruzada **por día** en vez de aleatoria. (b) Incorporar fallas de desconexión al entrenamiento (el simulador puede inyectarlas). (c) Combinar el clasificador con el detector no supervisado de E5, que no depende de haber visto la falla: una ventana con temperatura z = 4 está lejos de su centroide aunque la falla sea nueva. (d) Quitar del modelo las columnas que permiten atajos de contexto, como hace la v2.

## 8. Reproducibilidad

`README.md`, sección 3. Semilla 42 en todas las divisiones y modelos. Imagen `lab-spark:4.0.1` de la Fase 2 (Spark 4.0.1, Python 3.10, NumPy 2.2.6), proyecto Compose `sitio3-fase2`. Se verificó que entrenar y predecir con esta imagen reproduce exactamente las mismas cifras. Tiempos medidos en Windows 11 + Docker Desktop (8 CPU, 15,5 GB para WSL), con 2 workers × 2 cores × 2 GB: 00 = 57 s, 01 = 71 s, 02 = 119 s, 03 = 382 s, 04 = 114 s, 05 = 63 s, 06 = 40 s.
