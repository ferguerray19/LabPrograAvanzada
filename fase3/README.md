# Proyecto Transversal · Terminal Puerto Coquimbo, Sitio 3

**Programación Avanzada · Ingeniería en Computación · Universidad de La Serena**
**Grupo Los Dockers** · Integrantes: Felipe Segura, Fernando Guerra, Benjamin Molina, Ignacio Araya, Gabriel Muñoz, Leandro González

Sistema completo para detectar fallas en los equipos del Sitio 3 a partir de su telemetría:

| Fase | Qué hace | Tecnología | Carpeta |
|---|---|---|---|
| 1 | Simulador multiproceso de 179 sensores que envía por TCP a un receptor asíncrono | `multiprocessing`, `asyncio` con backpressure, Docker | `fase1\` |
| 2 | ETL distribuido: JSON crudo → Parquet limpio, tipado y etiquetado contra la verdad de terreno | PySpark en clúster standalone | `fase2\` |
| 3 | Ventanas de 5 min, modelos supervisados, tuning, PCA/K-Means, inferencia batch y drift | Spark MLlib | `scripts\`, `models\` |

El informe con la arquitectura, las métricas y las decisiones está en `informe_final.md`.

---

## 1. Requisitos

- Windows 11 con **Docker Desktop** sobre **WSL 2** (`wsl --version` ≥ 2.1.5).
- Al menos **8 GB de RAM** para WSL (`docker info --format "RAM: {{.MemTotal}}"`). El clúster pide 3 contenedores × 3 GB de límite.
- Proyecto en una **ruta corta sin OneDrive**, por ejemplo `C:\pa\grupo_XX`: Spark guarda los modelos con nombres de archivo muy largos.
- No se necesita Python en Windows: todo corre dentro de los contenedores.

## 2. Estructura

```
C:\pa\grupo_XX\
├── docker-compose.yml · Dockerfile · spark-defaults.conf   clúster Spark 4.0.1 (1 master + 2 workers):
│                              el mismo de la Fase 2, proyecto "sitio3-fase2" e imagen lab-spark:4.0.1
├── fase3.ps1                  atajos de PowerShell: Invoke-Spark, Invoke-Etapa, Invoke-Todo
├── scripts\                   montado en /scripts
│   ├── comun.py               ficha del dataset (Parte A) y funciones comunes (Parte B)
│   ├── 00_preparar_dataset.py Fase 2 -> ventanas de 5 min; separa el 18-01 como datos nuevos
│   ├── 01_exploracion_limpieza.py   E2
│   ├── 02_modelos_supervisados.py   E3 (Lab 12)
│   ├── 03_tuning_y_guardado.py      E4 (Labs 13 y 15)
│   ├── 04_no_supervisado.py         E5 (Lab 14)
│   ├── 05_inferencia_batch.py       E6 (Lab 15)
│   ├── 06_monitoreo_drift.py        E6 (Lab 15)
│   ├── 07_graficos.py               figuras del informe
│   └── analisis_falla_nueva.py      diagnóstico de los errores en datos nuevos
├── data\                      montado en /data
│   ├── fase2\telemetria_limpia.parquet   salida de la Fase 2 (6.395.323 lecturas)
│   ├── processed\             ventanas de entrenamiento y dataset limpio
│   ├── raw\nuevos_eventos.parquet        ventanas del 18-01 (datos nuevos)
│   ├── muestra\               muestra chica de datos nuevos para probar la inferencia
│   ├── predictions\           resultados.parquet, anomalias.parquet
│   ├── resultados\            cifras de cada etapa en JSON
│   └── figuras\               figuras PNG
├── models\                    montado en /models
│   ├── pipeline_fallas_v1\    modelo oficial + info_modelo.json
│   └── pipeline_fallas_v2\    candidato sin alimentador_id (no reemplazó a v1)
├── fase1\                     simulador + receptor TCP (Docker Compose propio)
├── fase2\                     notebooks y clúster de la Fase 2
├── logs\                      salida de cada etapa
└── docs\                      documento explicativo (Word) y figuras
```

## 3. Despliegue paso a paso

Todos los comandos son de PowerShell y se ejecutan desde `C:\pa\grupo_XX`.

### 3.1 Construir y levantar el clúster

```powershell
docker compose config --quiet            # sin salida = YAML válido
docker compose up -d --build             # la primera vez construye lab-spark:4.0.1 (la imagen de la Fase 2)
docker compose ls                        # el stack aparece como sitio3-fase2, igual que en la Fase 2
docker compose ps                        # spark-master, spark-worker-1 y spark-worker-2 en Up
Start-Process http://localhost:8090      # UI del master: 2 workers ALIVE
docker compose exec spark-master python3 -c "import numpy; print(numpy.__version__)"
docker compose exec spark-worker-1 python3 -c "import numpy; print(numpy.__version__)"
```

> La UI del master se publica en **8090** porque en el equipo de desarrollo el 8080 lo usa otro proyecto. Se cambia con `PUERTO_MASTER_UI` (por ejemplo `$env:PUERTO_MASTER_UI=8080`). La UI de la aplicación en ejecución está en http://localhost:4040.

### 3.2 Ejecutar la Fase 3

```powershell
. .\fase3.ps1                            # carga Invoke-Spark, Invoke-Etapa e Invoke-Todo
Invoke-Etapa 00_preparar_dataset         # ~1 min
Invoke-Etapa 01_exploracion_limpieza     # ~1 min
Invoke-Etapa 02_modelos_supervisados     # ~2 min
Invoke-Etapa 03_tuning_y_guardado        # ~6 min (CrossValidator) -> models\pipeline_fallas_v1
Invoke-Etapa 04_no_supervisado           # ~2 min
Invoke-Etapa 05_inferencia_batch         # ~1 min -> data\predictions\resultados.parquet
Invoke-Etapa 06_monitoreo_drift          # PSI de los datos nuevos
Invoke-Etapa 06_monitoreo_drift -Argumentos '--simular' -Log 06_monitoreo_drift_simulado
docker compose exec -T spark-master python3 /scripts/07_graficos.py
```

`Invoke-Todo` corre todo en ese orden. Sin el atajo, cada etapa es:

```powershell
docker compose exec spark-master /opt/spark/bin/spark-submit --master spark://spark-master:7077 /scripts/01_exploracion_limpieza.py
```

Versión candidata v2 (sin `alimentador_id`) y su inferencia:

```powershell
Invoke-Etapa 03_tuning_y_guardado -Argumentos 'v2','--excluir','alimentador_id' -Log 03_tuning_y_guardado_v2
Invoke-Etapa 05_inferencia_batch -Argumentos '/data/raw/nuevos_eventos.parquet','v2' -Log 05_inferencia_batch_v2
```

### 3.3 Apagar

```powershell
docker compose down                      # los datos y modelos quedan en data\ y models\
```

## 4. Usar el modelo con datos nuevos

El modelo es un `PipelineModel` completo: imputa, codifica y escala por sí mismo. Los datos nuevos deben venir **sin preprocesar**, en Parquet, con una fila por sensor y ventana de 5 minutos.

**Columnas que espera** (`info_modelo.json` → `columnas_entrada`):

| Columna | Tipo | Significado |
|---|---|---|
| `z_prom`, `desv_z`, `rango_z`, `delta_z` | double | promedio, oscilación, rango y cambio de la ventana, en desviaciones habituales del sensor |
| `frac_confiable` | double | fracción de lecturas con `sensor_confiable = true` |
| `n_lecturas` | double | lecturas recibidas en la ventana |
| `delta_faltante` | double | 1 si no hubo ventana anterior |
| `hora_sin`, `hora_cos` | double | hora del día como punto en un reloj |
| `variable`, `entidad_tipo`, `peor_calidad`, `alimentador_id` | texto | categorías |

Además deben venir `entidad_id` y `ventana_inicio`, que identifican la fila. Si traen `etiqueta`, el script mide precisión y recall.

**Dónde dejarlos:** en `data\raw\` y pasar la ruta del contenedor:

```powershell
Invoke-Etapa 05_inferencia_batch -Argumentos '/data/raw/mis_datos.parquet'
Invoke-Etapa 05_inferencia_batch -Argumentos '/data/muestra/nuevos_eventos_muestra.parquet'   # muestra incluida
```

Si falta una columna, el script se detiene con `Los datos nuevos no traen las columnas: {...}` (contrato de entrada). Las predicciones quedan en `data\predictions\resultados.parquet` con `prob_falla`, `alerta`, `version_modelo` y `fecha_inferencia`.

Para generar ventanas desde una capa limpia nueva de la Fase 2, se deja en `data\fase2\telemetria_limpia.parquet` y se ejecuta `00_preparar_dataset.py`.

## 5. Fases 1 y 2 (demo de la defensa)

**Fase 1**, desde `fase1\` (su propio Compose, independiente del clúster):

```powershell
cd fase1
# .env ya viene con TOTAL_EVENTOS=1000000 (demo: ~4 s, 4 procesos). .env.example trae los 10.000.000 de la entrega.
docker compose up -d --build             # primero el receptor (healthcheck) y después el simulador
docker compose top simulador-puerto      # varios procesos python en paralelo
docker compose logs -f ingestor-tcp      # progreso del receptor asyncio
docker compose down
```

**Fase 2:** el ETL completo está en `fase2\fase2_pyspark.ipynb` (Jupyter en :8889 con `fase2\docker-compose.yml`). En la defensa, el ETL que se ejecuta con `spark-submit` sobre este clúster es `00_preparar_dataset.py`, que lee la capa limpia de la Fase 2 y construye las ventanas.

## 6. Problemas conocidos

| Síntoma | Causa y solución |
|---|---|
| `port is already allocated` en 8080/8090/4040 | Otro programa usa el puerto. Cambiar `PUERTO_MASTER_UI` o cerrar el otro contenedor (`docker ps`). |
| `Conflict. The container name "/spark-master" is already in use` | Quedó encendido el clúster con la configuración de la Fase 2 (Jupyter incluido). Ambos usan el proyecto `sitio3-fase2` y los mismos nombres: `cd fase2; docker compose down` y volver a levantar aquí. |
| `Found orphan containers ([jupyter ...])` | Aviso normal: la Fase 2 y la Fase 3 comparten el proyecto `sitio3-fase2`, pero la Fase 3 no usa Jupyter. No requiere acción. |
| Contenedor `Exited (137)` | Superó `mem_limit`. `docker inspect spark-worker-1 --format "{{.State.OOMKilled}}"`. |
| Traza `Block broadcast_N does not exist` en el log | Aviso de la limpieza asíncrona de Spark. El job continúa; no requiere acción. |
| `path ... already exists` al guardar un modelo | Esa versión ya existe; el script usa `overwrite()`. Para una versión nueva, pasar `v2`. |
| Modelo incompleto en el .zip | Rutas largas: trabajar en `C:\pa\grupo_XX` y comprimir con `tar.exe`. |
| Avisos `WARN`, `NativeCodeLoader`, `incubator modules` | Informativos. `Invoke-Etapa` los filtra del log. |

## 7. Entrega

```powershell
tar.exe -a -c -f ..\grupo_los_dockers_entregafinal.zip --exclude=__pycache__ .dockerignore README.md informe_final.pdf informe_final.md docker-compose.yml Dockerfile spark-defaults.conf fase3.ps1 fase1 fase2 scripts models data/muestra data/figuras data/resultados docs logs
tar.exe -tf ..\grupo_los_dockers_entregafinal.zip
```

Los integrantes agregan su nombre en la cabecera de este README, en `informe_final.md` y en la portada del Word (`docs\generar_documento.py`, variable de integrantes) y vuelven a generar el .zip con el comando anterior.

## 8. En GitHub

Este proyecto está en `LabPrograAvanzada/fase3/`. Allí no se repiten `fase1\` ni `fase2\`: en el repositorio son la raíz (`src/`, `lab/`, `bench/`) y `lab_fs2/`. Tampoco se versionan los datos regenerables (`data\fase2`, `data\processed`, `data\raw`, `data\predictions`): se obtienen copiando `lab_fs2/salida_fase2/telemetria_limpia.parquet` a `data\fase2\` y ejecutando `Invoke-Todo`. El .zip de entrega está en `LabPrograAvanzada/entregas/grupo_los_dockers_entregafinal.zip`.
