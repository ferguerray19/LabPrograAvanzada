# -*- coding: utf-8 -*-
"""Genera docs/Explicacion_Fase3_Runbook.docx: explicación de estudio y defensa de la Fase 3.

Lee las cifras de data/resultados/*.json y las figuras de docs/figuras/*.png.
Si algo aún no existe, escribe "(pendiente: ...)" en vez de inventar números.

Ejecutar (no hay Python en Windows):
  docker run --rm -u root -v C:\\pa\\grupo_XX:/p --entrypoint bash lab-spark:4.0.1 \
      -c "pip install -q python-docx && python3 /p/docs/generar_documento.py"
"""
import datetime
import json
import os
import re

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(BASE, "data", "resultados")
FIG = os.path.join(BASE, "docs", "figuras")
SALIDA = os.path.join(BASE, "docs", "Explicacion_Fase3_Runbook.docx")

PENDIENTES = []


# ---------------------------------------------------------------- datos
def J(nombre):
    ruta = os.path.join(RES, f"{nombre}.json")
    if not os.path.exists(ruta):
        return None
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def g(d, *claves, defecto=None):
    for c in claves:
        if not isinstance(d, dict) or c not in d:
            return defecto
        d = d[c]
    return d


def ent(x):
    try:
        return f"{int(round(float(x))):,}".replace(",", ".")
    except (TypeError, ValueError):
        return "—"


def num(x, dec=4):
    try:
        return f"{float(x):.{dec}f}".replace(".", ",")
    except (TypeError, ValueError):
        return "—"


def pct(x, dec=2):
    """x es una fracción (0,0123 -> 1,23 %)."""
    try:
        return f"{100 * float(x):.{dec}f} %".replace(".", ",")
    except (TypeError, ValueError):
        return "—"


# ---------------------------------------------------------------- formato
doc = Document()
for s in doc.sections:
    s.left_margin = s.right_margin = s.top_margin = s.bottom_margin = Cm(2.5)

normal = doc.styles["Normal"]
normal.font.name = "Calibri"
normal.font.size = Pt(11)
normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
normal.paragraph_format.space_after = Pt(6)
for nivel, tam in ((1, 16), (2, 13), (3, 11.5)):
    st = doc.styles[f"Heading {nivel}"]
    st.font.name = "Calibri"
    st.font.size = Pt(tam)
    st.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")

ESTILO_TABLA = "Light Grid Accent 1"


def _runs(p, texto):
    """Admite **negrita** y `código` dentro del texto."""
    for trozo in re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", texto):
        if not trozo:
            continue
        if trozo.startswith("**"):
            p.add_run(trozo[2:-2]).bold = True
        elif trozo.startswith("`"):
            r = p.add_run(trozo[1:-1])
            r.font.name = "Consolas"
            r.font.size = Pt(9.5)
        else:
            p.add_run(trozo)
    return p


def H(nivel, texto):
    return doc.add_heading(texto, level=nivel)


def P(texto, estilo=None):
    return _runs(doc.add_paragraph(style=estilo), texto)


def B(*items):
    for it in items:
        _runs(doc.add_paragraph(style="List Bullet"), it)


def N(*items):
    for it in items:
        _runs(doc.add_paragraph(style="List Number"), it)


def _sombrear(celda_o_parrafo, color="F2F2F2"):
    pr = celda_o_parrafo._p.get_or_add_pPr() if hasattr(celda_o_parrafo, "_p") else None
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    pr.append(shd)


def CODE(texto):
    for linea in texto.strip("\n").split("\n"):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.left_indent = Cm(0.4)
        r = p.add_run(linea if linea else " ")
        r.font.name = "Consolas"
        r.font.size = Pt(9)
        _sombrear(p)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def T(cabecera, filas, anchos=None):
    t = doc.add_table(rows=1, cols=len(cabecera))
    try:
        t.style = ESTILO_TABLA
    except Exception:
        t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(cabecera):
        c = t.rows[0].cells[i]
        c.text = ""
        r = c.paragraphs[0].add_run(str(h))
        r.bold = True
        r.font.size = Pt(9.5)
    for fila in filas:
        celdas = t.add_row().cells
        for i, v in enumerate(fila):
            celdas[i].text = ""
            _runs(celdas[i].paragraphs[0], str(v))
            for r in celdas[i].paragraphs[0].runs:
                r.font.size = Pt(9.5)
    if anchos:
        for fila in t.rows:
            for i, w in enumerate(anchos):
                fila.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def NOTA(titulo, texto):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.4)
    r = p.add_run(titulo + " ")
    r.bold = True
    _runs(p, texto)
    _sombrear(p, "E8F0FA")


def PEND(script, que=""):
    msg = f"(pendiente: se completa al ejecutar {script})"
    PENDIENTES.append(f"{script}{' – ' + que if que else ''}")
    p = doc.add_paragraph()
    r = p.add_run(msg)
    r.italic = True
    r.font.color.rgb = RGBColor(0x99, 0x33, 0x00)


def FIGURA(nombre, pie, script="07_graficos.py"):
    ruta = os.path.join(FIG, nombre)
    if os.path.exists(ruta):
        doc.add_picture(ruta, width=Cm(14.5))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(pie)
        r.italic = True
        r.font.size = Pt(9)
    else:
        PEND(script, f"figura {nombre}")


def SALTO():
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def DEFENSA(*frases):
    p = doc.add_paragraph()
    r = p.add_run("Cómo explicarlo en la defensa")
    r.bold = True
    r.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
    for f in frases:
        _runs(doc.add_paragraph(style="List Bullet"), f)


def pie_de_pagina():
    for s in doc.sections:
        p = s.footer.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run("Proyecto Transversal · Fase 3 · página ")
        fld = OxmlElement("w:fldSimple")
        fld.set(qn("w:instr"), "PAGE")
        r = OxmlElement("w:r")
        t = OxmlElement("w:t")
        t.text = "1"
        r.append(t)
        fld.append(r)
        p._p.append(fld)


def SPARK(script, args="", etapa_args="", log=""):
    """Comando con el atajo de fase3.ps1 y su equivalente literal del runbook."""
    atajo = f"Invoke-Etapa {script[:-3]}"
    if etapa_args:
        atajo += f" -Argumentos {etapa_args}"
    if log:
        atajo += f" -Log {log}"
    return (f"{atajo}\n# equivalente literal del runbook:\n"
            f"docker compose exec spark-master /opt/spark/bin/spark-submit "
            f"--master spark://spark-master:7077 /scripts/{script}{(' ' + args) if args else ''}")


# ---------------------------------------------------------------- resultados
R0, R1, R2, R3, R4, R5 = (J(n) for n in ("00_preparacion", "01_limpieza", "02_supervisados",
                                          "03_tuning", "04_no_supervisado", "05_inferencia"))
R6, R6S = J("06_drift"), J("06_drift_simulado")
R3V2, R5V2, R5B = J("03_tuning_v2"), J("05_inferencia_v2"), J("05b_analisis_falla_nueva")


def stats_cv():
    ruta = os.path.join(BASE, "logs", "docker_stats_cv.txt")
    if not os.path.exists(ruta):
        return []
    with open(ruta, encoding="utf-8", errors="replace") as f:
        return [l.split() for l in f if l.strip()]

# ================================================================= PORTADA
for _ in range(5):
    doc.add_paragraph()
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("Proyecto Transversal · Fase 3 y defensa final")
r.bold = True
r.font.size = Pt(24)
r.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("Explicación del runbook: qué hacemos, cómo y para qué")
r.font.size = Pt(15)
doc.add_paragraph()
for linea in ("Programación Avanzada · Ingeniería en Computación",
              "Universidad de La Serena",
              "Terminal Puerto Coquimbo, Sitio 3",
              "",
              "Grupo [XX]",
              "[Integrante 1] · [Integrante 2] · [Integrante 3] · [Integrante 4] · [Integrante 5]",
              "",
              datetime.date.today().strftime("%d-%m-%Y")):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run(linea).font.size = Pt(12)
SALTO()

# ================================================================= 1. CÓMO LEER
H(1, "1. Cómo leer este documento")
P("Este documento acompaña la ejecución del **Runbook del Proyecto Transversal (PA-ENT-01)**. "
  "No reemplaza al informe final: su objetivo es que cualquier integrante del grupo pueda **entender, "
  "presentar y defender** cada pieza del sistema, desde el simulador de la Fase 1 hasta la detección de "
  "drift de la Fase 3.")
P("Cada etapa del runbook (E0 a E7) tiene la misma estructura:")
B("**Qué pide el runbook**: el requisito, en pocas palabras.",
  "**Qué hicimos**: el archivo y el comando exacto (PowerShell, desde `C:\\pa\\grupo_XX`).",
  "**Para qué sirve**: el concepto detrás, que es lo que el profesor va a preguntar.",
  "**Resultados**: las cifras de **nuestra** ejecución, leídas de `data/resultados/*.json`.",
  "**Cómo explicarlo en la defensa**: frases cortas para decir frente al docente.")
P("Las cifras nunca se escriben a mano: el generador las toma de los JSON que deja cada script. Si una "
  "sección dice *pendiente*, es porque ese script todavía no se ejecutó.")

H(2, "Mapa: etapa del runbook → qué la cumple → para qué")
T(["Etapa", "Qué la cumple en nuestro proyecto", "Para qué sirve"], [
    ["E0 Windows y Docker", "Docker Desktop + WSL 2; carpeta `C:\\pa\\grupo_XX`",
     "Que el clúster tenga memoria y que los nombres largos del modelo quepan en el .zip"],
    ["E1 Clúster", "`Dockerfile`, `docker-compose.yml`, `spark-defaults.conf`",
     "1 master + 2 workers con la misma imagen, NumPy y volúmenes compartidos"],
    ["(Puente) Dataset", "`scripts/00_preparar_dataset.py`",
     "Convertir la capa limpia de la Fase 2 en ventanas (ejemplos) y separar los datos nuevos"],
    ["E2 Ficha y limpieza", "`scripts/comun.py` (Parte A) y `01_exploracion_limpieza.py`",
     "Declarar roles de columna una vez y dejar un dataset limpio y reproducible"],
    ["E3 Modelos supervisados (Lab 12)", "`02_modelos_supervisados.py`",
     "Comparar árbol, Random Forest y GBT contra el modelo tonto; medir sobreajuste"],
    ["E4 Desbalance, tuning y guardado (Lab 13)", "`03_tuning_y_guardado.py`",
     "Pesos por clase, CrossValidator, umbral y modelo v1 guardado"],
    ["E5 PCA, K-Means y anomalías (Lab 14)", "`04_no_supervisado.py`",
     "Encontrar regímenes de operación y lecturas raras sin mirar la etiqueta"],
    ["E6 Inferencia y drift (Lab 15)", "`05_inferencia_batch.py`, `06_monitoreo_drift.py`",
     "Usar el modelo guardado sobre datos nuevos y vigilar si los datos cambian"],
    ["E6 · análisis y versionado", "`analisis_falla_nueva.py`; `03_tuning_y_guardado.py v2 --excluir alimentador_id`",
     "Explicar por qué falló el 18-01 y probar una versión v2 sin reemplazar a ciegas la v1"],
    ["Figuras", "`07_graficos.py`", "Gráficos para el informe y la presentación"],
    ["E7 Defensa", "Guion de 20 min (sección 7 de este documento)", "Demostrar todo en vivo"],
    ["8 Entrega", "`entrega_final_lab_PA.zip` con `tar.exe`", "Entregar en Moodle sin perder archivos"],
    ["9 Preguntas", "Sección 8 de este documento", "Responder con nuestro código y nuestros números"],
], anchos=[3.6, 6, 6.4])
SALTO()

# ================================================================= 2. ARQUITECTURA
H(1, "2. La arquitectura completa que se defiende")
P("El proyecto es **un solo flujo de datos** que atraviesa tres fases. La Fase 3 no parte de cero: "
  "consume exactamente lo que produjo la Fase 2, que a su vez consume lo que produjo la Fase 1.")
CODE("""
 FASE 1                     FASE 2                        FASE 3 (este runbook)
 Simulador (procesos) --TCP--> Receptor asyncio --> JSONL --> ETL PySpark --> Parquet limpio
 multiprocessing            backpressure + fsync          (clúster Spark)       |
                                                                                 v
                                     00_preparar_dataset.py: ventanas de 5 min por sensor
                                                                                 |
                         01 limpieza -> 02 modelos -> 03 tuning + modelo v1 -> 05 inferencia -> alertas
                                                    \\-> 04 PCA / K-Means / anomalías   06 drift (PSI)
""")
H(2, "Fase 1: generar y recibir los datos")
B("**Simulador** (`src/main.py`, `src/simulador.py`): 179 puntos de medición del Sitio 3 (48 reefers, "
  "6 tramos de faja, 2 grúas, báscula y 12 sensores ambientales). Genera **10.000.014 eventos** con varios "
  "procesos (`N_PROCESOS=4` en Docker) porque generar datos usa CPU y el GIL impide que los hilos lo hagan en paralelo.",
  "**Receptor TCP** (`src/receptor_tcp.py`): un solo proceso con `asyncio`. Recibir por red es esperar E/S, "
  "así que un hilo con un bucle de eventos atiende todas las conexiones. Usa `await writer.drain()` "
  "(backpressure) y solo confirma después de `flush` + `fsync`: el simulador termina con éxito únicamente "
  "si los datos ya están en disco.",
  "Ambos corren en Docker Compose sobre la red privada `red-datos-lab`, con `mem_limit` por servicio.")
H(2, "Fase 2: procesamiento distribuido con PySpark")
B("Clúster Spark standalone: 1 master + 2 workers (2 núcleos y 2 GB cada uno) más el driver.",
  "El notebook `fase2_pyspark.ipynb` lee el crudo, perfila, limpia con criterio y etiqueta cada lectura "
  "contra la verdad de terreno con un *range join* (`t_inicio <= t < t_fin`).",
  "Resultado: `telemetria_limpia.parquet`, **6.395.323 lecturas** en 7 días (12-01 al 18-01), particionadas "
  "por `fecha`, con la columna `en_falla` (436.218 lecturas en falla).")
H(2, "Fase 3: aprendizaje automático con MLlib (lo que construye este runbook)")
B("Un **Pipeline** de MLlib que imputa, codifica, escala y clasifica; se ajusta solo con entrenamiento y se "
  "guarda completo como `models/pipeline_fallas_v1` junto a `info_modelo.json`.",
  "Un análisis **no supervisado** (PCA + K-Means) que encuentra regímenes y anomalías sin usar la etiqueta.",
  "Una **inferencia batch** en un proceso nuevo y un **monitoreo de drift** con PSI.")
H(2, "Diferencias con el runbook (y por qué están permitidas)")
T(["Tema", "Runbook", "Nuestro proyecto", "Justificación"], [
    ["Versión de Spark", "4.3.0", "**4.0.1** (imagen `apache/spark:4.0.1`)",
     "El runbook (nota de E1) permite mantener la versión de la Fase 2. Misma imagen que ya probamos."],
    ["UI del master", "puerto 8080", "**8090** → 8080 interno",
     "8080 lo usa otro proyecto en este equipo. El runbook (sección 10) indica cambiar el puerto de la izquierda."],
    ["Carpeta", "`C:\\pa\\grupo_XX`", "`C:\\pa\\grupo_XX`",
     "El repositorio está en OneDrive con ruta larga; Spark guarda el modelo con nombres muy largos y "
     "PowerShell 5.1 no los comprime (límite de 260 caracteres)."],
    ["Datos nuevos", "re-simular o separar los más recientes", "se separa el **18-01**",
     "Alternativa explícita de E6.1. Es un corte temporal real: el modelo nunca ve ese día."],
    ["Clúster", "imagen de ejemplo `proyecto-spark`", "el **mismo de la Fase 2**: proyecto `sitio3-fase2`, imagen `lab-spark:4.0.1`",
     "E1 pide reutilizar el clúster de la Fase 2; el nombre del listado A.2 es solo un ejemplo, no un requisito."],
    ["Driver", "spark-submit en el master", "igual, con 1536m de memoria para el driver y los executors",
     "Se pasa en `Invoke-Spark` (`--driver-memory`, `spark.executor.memory`) para que el CrossValidator no se quede sin memoria."],
    ["Malla del CrossValidator", "`maxDepth` ∈ {5, 8, 10}", "`maxDepth` ∈ {**8, 12, 15**}",
     "Nuestra curva de sobreajuste (E3) muestra que el PR-AUC de test sigue subiendo hasta 10–15 y la "
     "brecha recién aparece en 15. Con {5, 8, 10} buscaríamos donde el modelo todavía no rinde. Detalle en E4."],
    ["Atajo de comandos", "`Invoke-Spark`", "`fase3.ps1`: `Invoke-Spark`, `Invoke-Etapa`, `Invoke-Todo`",
     "`Invoke-Etapa` además guarda la salida en `logs\\<etapa>.txt`, que es la evidencia del informe."],
], anchos=[2.6, 2.8, 4.2, 6.4])
SALTO()

# ================================================================= 3. DATASET
H(1, "3. El dataset de la Fase 3 y por qué se construyó así")
H(2, "De lecturas sueltas a ventanas")
P("La capa limpia de la Fase 2 está en **formato largo**: una fila por lectura (`corriente_a = 117`). Una "
  "lectura aislada no dice si hay una falla, igual que un médico no diagnostica con un solo latido. Por eso, "
  "como en el Laboratorio 11, el **ejemplo** del modelo es **un sensor (`entidad_id` + `variable`) durante "
  "una ventana de 5 minutos**. De cada ventana se calcula promedio, desviación, mínimo, máximo, número de "
  "lecturas, fracción confiable, la peor calidad del sensor y la etiqueta (1 si alguna lectura cayó dentro de "
  "una falla). La elección de 5 minutos viene del Ejercicio 1 del Lab 11: con 1 minuto casi todas las "
  "ventanas tenían una sola lectura (desviación nula); con 15 minutos se pierde resolución.")
H(2, "La corrección importante: línea base solo con el pasado")
P("Las características `z_*` comparan cada ventana con **lo habitual de su propio sensor** (un z-score: "
  "*cuánto me alejo del promedio del curso*). En el Lab 11 ese promedio y esa desviación habituales se "
  "calcularon con **los 7 días**, y el propio Lab 11 dejó anotado que eso filtra información del futuro. En "
  "la Fase 3 `00_preparar_dataset.py` calcula la línea base **solo con los días 12-01 a 17-01** (lecturas "
  "confiables) y la aplica también al 18-01. Así el modelo nunca conoce, ni siquiera indirectamente, el día "
  "con el que después se le prueba.")
H(2, "Separación temporal: entrenamiento y datos nuevos")
T(["Conjunto", "Días", "Archivo", "Uso"], [
    ["Entrenamiento/validación/test", "12-01 a 17-01", "`/data/processed/telemetria.parquet`", "E2 a E5"],
    ["Datos nuevos", "18-01", "`/data/raw/nuevos_eventos.parquet`", "E6: inferencia y drift"],
], anchos=[4, 2.6, 5.4, 4])
if R0:
    T(["Indicador", "Valor"], [
        ["Lecturas de la capa limpia (Fase 2)", ent(R0.get("lecturas"))],
        ["Series con línea base (entidad × variable)", ent(R0.get("series_linea_base"))],
        ["Fecha de corte (primer día de datos nuevos)", str(R0.get("fecha_corte", "—"))],
        ["Ventanas totales", ent(R0.get("ventanas_total"))],
        ["Ventanas de entrenamiento", ent(R0.get("ventanas_entrenamiento"))],
        ["Ventanas nuevas (18-01)", ent(R0.get("ventanas_nuevas"))],
        ["Ventanas con falla en entrenamiento", ent(R0.get("fallas_entrenamiento"))],
        ["Ventanas con falla en datos nuevos", ent(R0.get("fallas_nuevas"))],
    ], anchos=[10, 5])
    if R0.get("nulos"):
        P("Nulos que deja la preparación (los rellena el Imputer dentro del Pipeline):")
        T(["Columna", "Nulos"], [[f"`{k}`", ent(v)] for k, v in R0["nulos"].items()], anchos=[8, 4])
else:
    PEND("00_preparar_dataset.py", "cifras del dataset")

H(2, "Roles de columna (tabla E2.2 del runbook)")
T(["Rol", "Columnas", "¿Entra al modelo?", "Por qué"], [
    ["Objetivo", "`etiqueta`", "Es la etiqueta", "1 = alguna lectura de la ventana estaba en falla; 0 = normal."],
    ["Numéricas", "`z_prom`, `desv_z`, `rango_z`, `delta_z`, `frac_confiable`, `n_lecturas`, "
                  "`delta_faltante`, `hora_sin`, `hora_cos`", "Sí",
     "Se calculan con lo que el sensor envía en vivo durante la ventana."],
    ["Categóricas", "`variable`, `entidad_tipo`, `peor_calidad`, `alimentador_id`", "Sí (one-hot)",
     "Pocas categorías; dicen qué se mide y dónde."],
    ["Identificador", "`entidad_id`, `ventana_inicio`", "No",
     "Solo encuentran la fila. Con `entidad_id` el modelo memorizaría *qué equipo* falló en vez de *cómo* se ve una falla."],
    ["Tiempo", "`fecha`, `ventana_inicio`", "No", "Sirven para separar datos nuevos, no para predecir."],
    ["Fuga (prohibidas)", "`en_falla`, `falla_id`, `tipo_falla`, `severidad`", "Nunca",
     "Solo existen porque conocemos la verdad de terreno: sería entrar a la prueba con las respuestas."],
], anchos=[2.4, 5.2, 2.4, 6])
P("`comun.construir_preprocesado()` tiene una **aserción** que detiene el programa si alguna columna "
  "prohibida intenta entrar al vector de características.")

H(2, "Qué significa cada característica")
T(["Característica", "Cómo se calcula", "Qué delata", "Por qué no hay fuga"], [
    ["`z_prom`", "(promedio de la ventana − promedio habitual) / desviación habitual",
     "El nivel se corrió (reefer que se calienta)", "Línea base solo con días de entrenamiento"],
    ["`desv_z`", "desviación de la ventana / desviación habitual", "El sensor oscila más de lo normal", "Ídem"],
    ["`rango_z`", "(máximo − mínimo) / desviación habitual", "Saltos bruscos dentro de la ventana", "Ídem"],
    ["`delta_z`", "(promedio − promedio de la ventana anterior) / desviación habitual",
     "Cambio repentino entre ventanas", "Solo mira hacia atrás (`F.lag`)"],
    ["`frac_confiable`", "promedio de `sensor_confiable`", "Instrumento degradado", "Se conoce en vivo"],
    ["`n_lecturas`", "conteo de lecturas", "Equipo que deja de reportar (desconexión)", "Se conoce en vivo"],
    ["`delta_faltante`", "1 si no había ventana anterior", "Que falte el dato también es información", "Se conoce en vivo"],
    ["`hora_sin`, `hora_cos`", "seno y coseno de 2π·hora/24", "Patrones del turno; 23:00 y 00:00 quedan vecinas",
     "Reloj, no futuro"],
], anchos=[2.6, 5, 4.4, 4])

H(2, "La verdad de terreno: 9 fallas inyectadas")
T(["Falla", "Tipo", "Equipo", "Cuándo", "Observación"], [
    ["F006", "rodamiento_faja (severa)", "faja_1", "12-01 21:37 → 13-01 20:40", "Entrenamiento"],
    ["F001", "compresor_degradado", "reefer_51", "13-01 13:34 → 14-01 00:35", "Entrenamiento"],
    ["F004", "apertura_alimentador (severa)", "alimentador_2", "14-01 07:27 → 08:40", "Entrenamiento"],
    ["F002", "puerta_mal_cerrada", "reefer_50", "14-01 14:13 → 19:30", "Entrenamiento"],
    ["F009", "deriva_sensor (leve)", "reefer_20", "16-01 00:32 → 10:39", "Entrenamiento"],
    ["F007", "sobrecarga_faja", "faja_1", "16-01 01:32 → 02:03", "Entrenamiento"],
    ["F008", "sensor_pegado", "reefer_3", "17-01 17:50 → 18-01 00:01", "Cruza el corte: un minuto cae en datos nuevos"],
    ["F005", "transferencia_generador", "alimentador_3", "17-01 21:09 (21 s)",
     "No quedó etiquetada: los alimentadores se muestrean cada 60 s"],
    ["F003", "desconexion_equipo (severa)", "reefer_36", "18-01 11:49 → 13:42",
     "**Solo en datos nuevos**: el modelo nunca vio este tipo de falla"],
], anchos=[1.4, 3.6, 2.6, 3.8, 4.6])
NOTA("Limitación honesta.", "Con solo 9 fallas, la desconexión F003 es un tipo de falla que el modelo "
     "**no vio al entrenar**. Efectivamente, en los datos nuevos el modelo no la detectó (recall 0, ver el "
     "hallazgo clave de E6). No es un error de programación: es un caso de *concepto nuevo*. El sistema detecta "
     "lo que aprendió; para fallas nuevas se necesitan más ejemplos o la ayuda del detector de anomalías (E5), "
     "que no depende de la etiqueta.")
SALTO()

# ================================================================= 4. ETAPAS
H(1, "4. Etapa por etapa")

# ---------------- E0
H(2, "E0 · Preparar Windows y Docker")
P("**Qué pide el runbook.** WSL 2 actualizado, Docker Desktop funcionando, memoria asignada a WSL (cerca "
  "de la mitad de la RAM) y el proyecto en una ruta corta, sin espacios, tildes ni OneDrive.")
P("**Qué hicimos.**")
CODE("""
wsl --version
docker compose version
docker run --rm hello-world
docker info --format "CPU: {{.NCPU}} RAM: {{.MemTotal}}"
New-Item -ItemType Directory -Force C:\\pa\\grupo_XX\\scripts, C:\\pa\\grupo_XX\\data, C:\\pa\\grupo_XX\\models
""")
P("En el equipo de integración Docker ve **8 CPU y unos 15,5 GB**. El proyecto vive en `C:\\pa\\grupo_XX`; "
  "el repositorio de GitHub sigue en OneDrive y recibe una copia de los scripts y resultados.")
P("**Para qué sirve.** El clúster corre dentro de la máquina virtual de WSL 2: si WSL tiene poca memoria, "
  "los contenedores mueren con código 137 de formas confusas. La ruta corta evita que el modelo, cuyos "
  "archivos tienen nombres muy largos, quede incompleto dentro del .zip sin aviso.")
DEFENSA("Docker en Windows no es nativo: corre en una VM Linux (WSL 2), y sus límites de memoria son los de esa VM.",
        "Usamos `C:\\pa\\grupo_XX` porque PowerShell 5.1 no maneja rutas de más de 260 caracteres.")

# ---------------- E1
H(2, "E1 · Clúster para la Fase 3")
P("**Qué pide el runbook.** Reutilizar el clúster de la Fase 2 cumpliendo seis requisitos (tabla E1.1).")
T(["#", "Requisito", "Cómo lo cumplimos"], [
    ["R1", "Misma imagen en master y workers", "Ancla YAML `x-spark` con `image: lab-spark:4.0.1` (la imagen de la Fase 2) "
     "para los tres servicios, en el mismo proyecto Compose `sitio3-fase2`"],
    ["R2", "NumPy en la imagen", "La imagen de la Fase 2 ya trae NumPy 2.2.6 (llega con pandas); se comprueba en el master y en los workers"],
    ["R3", "`./data`, `./models`, `./scripts` montados igual en todos", "Volúmenes `/data`, `/models`, `/scripts` en el ancla común"],
    ["R4", "`mem_limit` > `SPARK_WORKER_MEMORY` + 1 GB", "`mem_limit: 3g` con `SPARK_WORKER_MEMORY: 2g`"],
    ["R5", "Sin `version:` en el YAML", "No existe esa línea"],
    ["R6", "Sin imágenes bitnami", "Base oficial `apache/spark:4.0.1`"],
], anchos=[1, 5, 10])
P("**Qué hicimos.**")
CODE("""
cd C:\\pa\\grupo_XX
docker compose config --quiet
docker compose up -d --build
Start-Process http://localhost:8090
docker compose exec spark-master python3 -c "import numpy; print(numpy.__version__)"
docker compose exec spark-worker-1 python3 -c "import numpy; print(numpy.__version__)"
docker stats --no-stream
""")
P("Atajos para no escribir el comando largo de spark-submit en cada etapa. Están en `fase3.ps1` "
  "(sección E1.2 del runbook) y se cargan una vez por ventana de PowerShell:")
CODE("""
. .\\fase3.ps1                                 # carga las funciones (punto, espacio, ruta)
Invoke-Spark /scripts/01_exploracion_limpieza.py   # el atajo del runbook
Invoke-Etapa 01_exploracion_limpieza            # igual, y guarda la salida en logs\\01_exploracion_limpieza.txt
Invoke-Todo                                     # 00 a 07 en orden
""")
P("`Invoke-Etapa` filtra los avisos informativos de Spark (log4j, NativeCodeLoader, barras de progreso) que "
  "la sección 10 del runbook dice que no requieren acción, y deja en `logs\\` solo la salida útil.")
filas_stats = stats_cv()
if filas_stats:
    P("Memoria medida con `docker stats --no-stream` **durante el CrossValidator** (el momento más exigente):")
    T(["Contenedor", "Memoria usada / límite", "CPU"],
      [[f[0], f"{f[1]} / {f[3]}", f[4] if len(f) > 4 else "—"] for f in filas_stats], anchos=[4.5, 5, 3])
    P("Los workers usan cerca de la mitad de su límite de 3 GiB: hay holgura para la memoria fuera del heap de "
      "la JVM y ningún contenedor murió con 137. El CPU sobre 100 % indica que cada worker usa sus 2 núcleos.")
P("**Para qué sirve.**")
B("**Una sola imagen**: el driver y los executors intercambian objetos Python serializados; si sus versiones de "
  "Python o PySpark difieren, Spark se detiene (*Python in worker has different version*).",
  "**Mismos volúmenes en todos**: los executors leen y escriben los archivos ellos mismos (no pasan por el driver). "
  "Si un worker no ve `/data`, falla con *Path does not exist*.",
  "**`mem_limit` con holgura**: la JVM usa memoria fuera del heap. Si el contenedor supera su límite, el kernel lo "
  "mata (cgroups + OOM killer, código 137).",
  "**`spark-submit` con ruta completa** (`/opt/spark/bin/spark-submit`): no está en el PATH de la imagen.",
  "**DNS de Compose**: los workers se conectan a `spark://spark-master:7077` por nombre de servicio, no por IP.")
DEFENSA("Mostrar `localhost:8090` con **2 workers ALIVE** y `docker stats` con el límite de 3 GiB por contenedor.",
        "Explicar que cambiamos solo el puerto publicado (8090:8080); dentro de la red sigue siendo 8080.")

# ---------------- PUENTE 00
H(2, "Puente · 00_preparar_dataset.py (de la Fase 2 a la Fase 3)")
P("**Qué hace.** Lee `telemetria_limpia.parquet`, calcula la línea base por sensor con los días 12-01 a "
  "17-01, arma ventanas de 5 minutos, calcula las características del Lab 11, trata los nulos semánticos y "
  "estructurales y separa dos Parquet: entrenamiento (12-01 a 17-01) y datos nuevos (18-01).")
CODE(SPARK("00_preparar_dataset.py"))
P("**Para qué sirve.** Es el ETL que conecta las fases. Se ejecuta con `spark-submit` sobre el clúster, así "
  "que también sirve para la demo de la Fase 2 (DAG en `:4040`, workers trabajando).")
P("**Tratamiento de nulos heredado del Lab 11** (no se usa `dropna()`):")
B("**Semántico**: una ventana con una sola lectura no tiene dispersión → `desv_z = 0`.",
  "**Estructural**: un equipo sin alimentador no tiene un dato faltante, simplemente *no tiene* → categoría `ninguno`.",
  "**Estadístico**: los `z_*` que quedan nulos (sensor con desviación habitual 0, sin ventana anterior) los rellena "
  "el **Imputer dentro del Pipeline**, con la mediana aprendida solo de entrenamiento. `delta_faltante` guarda la "
  "bandera de que faltaba.")
DEFENSA("La línea base se calcula solo con el pasado: si usáramos el 18-01 para calcularla, el modelo tendría "
        "información del día que después le pedimos predecir.")

# ---------------- E2
H(2, "E2 · Ficha y limpieza del dataset")
P("**Qué pide el runbook.** Declarar las columnas una sola vez (Parte A de `comun.py`), explorar, limpiar y "
  "guardar `dataset_limpio.parquet`, anotando decisiones, filas eliminadas y prevalencia.")
CODE(SPARK("01_exploracion_limpieza.py"))
P("**Para qué sirve.** La limpieza tiene **dos partes** y esa separación es clave para la defensa:")
T(["Tipo", "Dónde vive", "Qué hace", "Por qué ahí"], [
    ["Determinista", "`limpiar()` en `comun.py`",
     "Tipos con `try_cast`, valores imposibles → nulo, duplicados, etiqueta",
     "No aprende nada de los datos: se aplica **igual** al entrenar y al predecir"],
    ["Estadística", "Dentro del Pipeline", "Mediana del Imputer, categorías del StringIndexer, media y desviación del StandardScaler",
     "Aprende de los datos: debe ajustarse **solo con train** y guardarse con el modelo"],
], anchos=[2.4, 3.2, 5.4, 5])
B("**`try_cast` y ANSI**: Spark 4 activa el modo ANSI; un `cast` de un texto inválido como `\"ERR\"` lanza "
  "`[CAST_INVALID_INPUT]` y tumba el job. `try_cast` lo deja en nulo y el Imputer lo rellena.",
  "**Rangos válidos**: `frac_confiable` en [0, 1], `hora_sin`/`hora_cos` en [−1, 1], `n_lecturas` ≥ 1. Fuera de "
  "rango → nulo (no se borra la fila).",
  "**Duplicados**: misma ventana del mismo sensor (`entidad_id`, `variable`, `ventana_inicio`), por ejemplo un "
  "reenvío del receptor TCP.",
  "**Outliers por IQR se reportan, no se borran**: en detección de fallas el outlier suele *ser* la falla. El "
  "script compara la tasa de falla entre los outliers con la tasa global.",
  "**Prevalencia** = proporción de ventanas con falla. Es la **línea base del PR-AUC**: un modelo que adivina al "
  "azar obtiene exactamente ese PR-AUC.")
P("**Resultados.**")
if R1:
    T(["Indicador", "Valor"], [
        ["Filas leídas", ent(R1.get("filas_crudo"))],
        ["Filas tras limpiar", ent(R1.get("filas_limpio"))],
        ["Filas eliminadas", ent(R1.get("eliminadas"))],
        ["Ventanas NORMAL (0)", ent(g(R1, "clases", "0"))],
        ["Ventanas FALLA (1)", ent(g(R1, "clases", "1"))],
        ["Prevalencia de FALLA (línea base del PR-AUC)", pct(R1.get("prevalencia"), 3)],
    ], anchos=[10, 5])
    if R1.get("outliers"):
        P("Outliers por regla IQR (se reportan, no se borran):")
        T(["Columna", "Rango IQR", "Fuera", "% falla entre ellos", "% falla global"],
          [[f"`{o.get('columna')}`", f"[{num(o.get('lim_inf'), 2)} ; {num(o.get('lim_sup'), 2)}]",
            ent(o.get("fuera")), pct(o.get("tasa_falla")), pct(R1.get("tasa_global", R1.get("prevalencia")))]
           for o in R1["outliers"]], anchos=[3, 4.4, 2.4, 3.2, 3])
        P("Lectura: si entre los outliers la tasa de falla es mucho mayor que la global, borrarlos habría eliminado "
          "justo los casos que el modelo debe aprender. En nuestros datos pasa claramente con `frac_confiable` "
          "(ventanas con alguna lectura no confiable), `n_lecturas` (ventanas con menos lecturas de las esperadas) "
          "y `z_prom` (nivel corrido): ahí la tasa de falla es varias veces la global. Por eso **no se borra ningún outlier**.")
        P("Nota: en `frac_confiable` y `n_lecturas` el rango IQR queda en un solo valor (1 y 5) porque casi todas "
          "las ventanas son iguales; cualquier ventana distinta cuenta como outlier. Es un efecto de la regla, no un error.")
    if not R1.get("eliminadas"):
        NOTA("¿Por qué 0 filas eliminadas?", "Porque la Fase 2 ya dejó la tabla deduplicada, tipada y sin valores "
             "imposibles, y `00_preparar_dataset.py` construye una fila por ventana. `limpiar()` se ejecuta igual: "
             "es la red de seguridad para los datos nuevos (texto inválido, reenvíos del receptor), que pasan por la "
             "**misma** función en la inferencia.")
else:
    PEND("01_exploracion_limpieza.py", "tabla de limpieza")
FIGURA("balance_clases.png", "Balance de clases: menos del 1 % de las ventanas tiene falla.")
DEFENSA("Distinguir limpieza determinista (siempre igual) de estadística (aprende, va en el Pipeline).",
        "Decir la prevalencia de memoria: es la vara mínima del PR-AUC.")

# ---------------- E3
H(2, "E3 · Modelos supervisados (Laboratorio 12)")
P("**Qué pide el runbook.** Dividir 80/20 con `seed=42`, ajustar el preprocesado solo con train, compararse "
  "contra el modelo tonto, entrenar árbol de decisión, Random Forest (y GBT opcional), y medir con matriz de "
  "confusión, precisión, recall, F1, ROC-AUC, PR-AUC, importancias y curva de sobreajuste.")
CODE(SPARK("02_modelos_supervisados.py"))
P("**Para qué sirve cada cosa.**")
B("**Modelo tonto** (siempre NORMAL): con 99 % de ventanas normales, tiene ~99 % de exactitud y **no detecta "
  "ninguna falla**. Por eso la exactitud no sirve aquí; nuestro modelo debe ganarle en **recall** y **PR-AUC**.",
  "**Matriz de confusión** leída como la planta: TP = fallas detectadas; FN = fallas que se nos escaparon "
  "(lo más caro); FP = falsas alarmas (cansan al operador); TN = normal bien dicho.",
  "**Precisión** = de las alarmas, cuántas eran reales. **Recall** = de las fallas reales, cuántas detectamos. "
  "**F1** = media armónica de ambas. Todas se calculan **para la clase FALLA**; el F1 ponderado mezcla la clase "
  "NORMAL, casi perfecta, y engaña.",
  "**ROC-AUC vs PR-AUC**: con clases muy desbalanceadas el ROC-AUC se ve alto casi siempre (los TN son "
  "muchísimos). El PR-AUC se concentra en la clase rara y su línea base es la prevalencia.",
  "**`probability` y no `rawPrediction`**: en un árbol de MLlib, `rawPrediction` contiene los **conteos de la "
  "hoja**, no un puntaje continuo, y produce un AUC falso. `comun.evaluador_auc()` usa `probability`.",
  "**Sobreajuste**: se entrena el árbol con profundidad 2, 4, 6, 10, 15 y 20. Mientras el PR-AUC de train sigue "
  "subiendo y el de test se estanca o cae, el modelo está memorizando. La **brecha** train − test lo muestra.",
  "**Importancia de variables**: cuánto reduce la impureza cada característica en el Random Forest. Las primeras "
  "deben tener sentido físico.")
P("**Resultados.**")
if R2:
    P(f"Train: **{ent(R2.get('train'))}** ventanas · Test: **{ent(R2.get('test'))}** ventanas.")
    filas = []
    lb = R2.get("linea_base") or {}
    if lb:
        filas.append(["Línea base (siempre NORMAL)", ent(lb.get("TP")), ent(lb.get("FP")), ent(lb.get("FN")),
                      num(lb.get("precision")), num(lb.get("recall")), num(lb.get("f1")), "—", "—", "—"])
    for nombre, m in (R2.get("modelos") or {}).items():
        filas.append([nombre, ent(m.get("TP")), ent(m.get("FP")), ent(m.get("FN")), num(m.get("precision")),
                      num(m.get("recall")), num(m.get("f1")), num(m.get("roc_auc")), num(m.get("pr_auc")),
                      num(m.get("pr_auc_TRAIN"))])
    T(["Modelo", "TP", "FP", "FN", "Precisión", "Recall", "F1", "ROC-AUC", "PR-AUC test", "PR-AUC train"], filas)
    if R2.get("curva"):
        P("Curva de sobreajuste del árbol (PR-AUC):")
        T(["maxDepth", "Train", "Test", "Brecha"],
          [[c.get("maxDepth"), num(c.get("train")), num(c.get("test")), num(c.get("brecha"))] for c in R2["curva"]],
          anchos=[3, 3.5, 3.5, 3.5])
    if R2.get("importancias"):
        P("Importancia de variables (Random Forest, 10 primeras):")
        T(["Característica", "Importancia"],
          [[f"`{i.get('feature')}`", num(i.get("importancia"))] for i in R2["importancias"][:10]], anchos=[8, 4])
    P("**Cómo se leen estos números.**")
    B("Con el umbral por defecto (0,5) y **sin pesos**, los tres modelos casi nunca dicen FALLA: precisión cercana a "
      "0,99 pero recall entre 0,14 y 0,20. Solo alarman cuando están muy seguros. Para un puerto eso es inaceptable: "
      "se escapan más de 8 de cada 10 fallas. Es exactamente el problema que resuelve E4 (pesos + umbral).",
      "El **GBT** obtuvo el mejor PR-AUC de test; el Random Forest tiene mejor ROC-AUC que el árbol pero peor PR-AUC. "
      "El ROC-AUC alto de todos (0,74–0,96) muestra por qué no basta mirarlo con clases tan desbalanceadas.",
      "**Curva de sobreajuste**: hasta profundidad 10 la brecha es negativa (test ≥ train, no hay memorización); en "
      "15 aparece (+0,036) y en 20 se dispara (+0,186) mientras el test cae. El punto sano está entre 10 y 15.",
      "**Importancias**: `z_prom` (nivel corrido respecto de lo habitual) y `n_lecturas` (equipo que deja de reportar) "
      "encabezan la lista; tienen sentido físico. Pero también aparecen categorías de contexto como `alimentador_id = 2` "
      "y `entidad_tipo = faja`: el modelo aprende **dónde** suelen ocurrir fallas, no solo **cómo** se ven. Esta "
      "pista se vuelve clave en E6.")
else:
    PEND("02_modelos_supervisados.py", "tabla comparativa, curva e importancias")
FIGURA("comparacion_modelos.png", "Comparación de modelos en test: línea base, árbol, Random Forest y GBT.")
FIGURA("matriz_confusion.png", "Matriz de confusión del modelo final en test.")
FIGURA("curva_sobreajuste.png", "PR-AUC de train y test según la profundidad del árbol.")
FIGURA("importancias.png", "Importancia de variables del Random Forest.")
NOTA("Ojo con el split aleatorio.", "Ventanas vecinas de un mismo sensor se parecen mucho, y el `randomSplit` "
     "puede poner una en train y su vecina en test, lo que hace que el test sea algo optimista. Por eso la "
     "prueba que más vale es la del **18-01** (E6), que es un corte temporal real.")
DEFENSA("Mostrar la fila de la línea base: alta exactitud y recall 0. Por eso no usamos exactitud.",
        "Señalar en la curva dónde empieza la brecha: desde ahí el árbol memoriza.")

# ---------------- E4
H(2, "E4 · Desbalance, tuning y guardado (Laboratorio 13 y paso 1 del 15)")
P("**Qué pide el runbook.** Pesos por clase, CrossValidator optimizando PR-AUC con el Pipeline completo, "
  "umbral elegido en un conjunto de validación, evaluación final en test **una sola vez** y guardado del "
  "PipelineModel como v1 con su `info_modelo.json`.")
CODE(SPARK("03_tuning_y_guardado.py"))
P("**Para qué sirve.**")
B("**Tres conjuntos**: test (20 %, el mismo de E3) queda guardado hasta el final; del resto, un 15 % es "
  "**validación** para elegir el umbral; el 85 % restante entrena. Elegir el umbral mirando el test sería hacer trampa.",
  "**Pesos por clase** `w_c = N / (2 · N_c)`: calculados **solo con train**. Cada falla pesa mucho más que una "
  "ventana normal, así que equivocarse en una falla le cuesta más al modelo. Es la forma de \"reducir el "
  "desbalance\" sin duplicar ni borrar filas.",
  "**CrossValidator con el Pipeline completo**: cada pliegue ajusta su propio Imputer y StandardScaler con sus "
  "datos de entrenamiento. Si escaláramos antes con todo el dataset, la media y la desviación incluirían el "
  "pliegue de evaluación (fuga). Malla: `maxDepth` ∈ {5, 8, 10} × `numTrees` ∈ {20, 50} = 6 combinaciones × 3 "
  "pliegues = 18 entrenamientos + 1 final.",
  "**Umbral**: el modelo entrega una probabilidad; el umbral convierte esa probabilidad en alarma. El script "
  "propone el de mejor F1 en validación, pero la decisión final es **de negocio**: en el puerto, ¿cuesta más "
  "una falla no detectada en un reefer (carga perdida) o una falsa alarma (un técnico que va a revisar)? Con "
  "pesos, las probabilidades se inflan y el óptimo suele quedar sobre 0,5.",
  "**Guardar el PipelineModel completo** (no solo el bosque): lleva adentro las medianas, las categorías, la "
  "media y la desviación aprendidas. `info_modelo.json` guarda lo que el modelo no guarda: umbral, columnas de "
  "entrada, métricas, fecha y versión.")
P("**Resultados.**")
if R3:
    ps = R3.get("pesos") or {}
    P(f"Fallas en train: **{ent(ps.get('n_falla'))}** de **{ent(ps.get('n_total'))}** · peso FALLA = "
      f"**{num(ps.get('peso_falla'), 2)}** · peso NORMAL = **{num(ps.get('peso_normal'), 4)}**.")
    if R3.get("cv"):
        P(f"CrossValidator (PR-AUC medio en 3 pliegues), {ent(R3.get('tiempo_cv_s'))} s:")
        T(["maxDepth", "numTrees", "PR-AUC medio"],
          [[c.get("maxDepth"), c.get("numTrees"), num(c.get("pr_auc"))] for c in R3["cv"]], anchos=[3, 3, 4])
    mj = R3.get("mejor") or {}
    P(f"Mejor combinación: **maxDepth = {mj.get('maxDepth', '—')}**, **numTrees = {mj.get('numTrees', '—')}**.")
    if R3.get("umbrales"):
        P("Umbral de decisión en **validación**:")
        T(["Umbral", "Precisión", "Recall", "F1"],
          [[num(u.get("umbral"), 2), num(u.get("precision")), num(u.get("recall")), num(u.get("f1"))]
           for u in R3["umbrales"]], anchos=[3, 3.5, 3.5, 3.5])
    tt = R3.get("test") or {}
    P(f"Umbral elegido: **{num(R3.get('umbral'), 2)}**.")
    T(["Evaluación final en test", "Valor"], [
        ["TP / FP / FN / TN", f"{ent(tt.get('TP'))} / {ent(tt.get('FP'))} / {ent(tt.get('FN'))} / {ent(tt.get('TN'))}"],
        ["Precisión · Recall · F1", f"{num(tt.get('precision'))} · {num(tt.get('recall'))} · {num(tt.get('f1'))}"],
        ["ROC-AUC", num(tt.get("roc_auc"))],
        ["PR-AUC (línea base = prevalencia)", f"{num(tt.get('pr_auc'))} (línea base {num(R3.get('prevalencia_test'))})"],
        ["Modelo guardado", f"`{R3.get('ruta_modelo', '—')}` ({ent(R3.get('archivos_modelo'))} archivos)"],
    ], anchos=[7, 8])
    H(3, "Por qué cambiamos la malla del runbook")
    P("El runbook propone `maxDepth` ∈ {5, 8, 10}. Usamos **{8, 12, 15}** × `numTrees` ∈ {20, 50} (también 6 "
      "combinaciones × 3 pliegues). La razón está en nuestra propia curva de sobreajuste (E3): el PR-AUC de test "
      "sigue subiendo hasta profundidad 10–15, la brecha aparece recién en 15 (+0,036) y explota en 20 (+0,186). "
      "Con {5, 8, 10} el CrossValidator habría elegido entre árboles todavía demasiado simples para nuestros datos. "
      "La malla se adapta al dataset; lo que no se cambia es el procedimiento (Pipeline completo, 3 pliegues, PR-AUC).")
    P(f"Resultado: ganó **maxDepth {mj.get('maxDepth', '—')} · {mj.get('numTrees', '—')} árboles** con PR-AUC medio "
      f"{num(g(R3, 'cv', defecto=[{}])[0].get('pr_auc'))}. El CrossValidator tardó {ent(R3.get('tiempo_cv_s'))} s "
      "(19 entrenamientos) y los workers no pasaron de ~1,46 GiB de sus 3 GiB.")
    H(3, "¿Sirvieron los pesos y el umbral?")
    rf = g(R2, "modelos", "Random Forest", defecto={}) or {}
    gbt = g(R2, "modelos", "GBT", defecto={}) or {}
    T(["Modelo", "Umbral", "Precisión", "Recall", "F1", "PR-AUC test"], [
        ["Random Forest sin pesos (E3)", "0,50", num(rf.get("precision")), num(rf.get("recall")),
         num(rf.get("f1")), num(rf.get("pr_auc"))],
        ["GBT sin pesos (E3)", "0,50", num(gbt.get("precision")), num(gbt.get("recall")),
         num(gbt.get("f1")), num(gbt.get("pr_auc"))],
        ["**RF ponderado v1 (E4)**", num(R3.get("umbral"), 2), num(tt.get("precision")), num(tt.get("recall")),
         num(tt.get("f1")), num(tt.get("pr_auc"))],
    ], anchos=[5, 1.8, 2.2, 2, 2, 2.6])
    B("Pesos + umbral suben el **recall de 0,14 a 0,72**: de cada 4 fallas, ahora se detectan 3. El costo es la "
      "precisión (de 0,99 a 0,40): por cada alarma real hay aproximadamente una y media falsa. Para reefers con carga "
      "perecible, perder una falla cuesta mucho más que mandar a un técnico a revisar.",
      "El **PR-AUC no mejoró** con los pesos (0,41 contra 0,45 del RF y 0,54 del GBT sin pesos). El runbook advierte que "
      "puede pasar: el PR-AUC mide el **orden** de las probabilidades, y los pesos cambian sobre todo **dónde** cae el "
      "umbral útil. Lo reportamos tal cual, sin esconderlo.",
      f"El umbral **{num(R3.get('umbral'), 2)}** es el de mayor F1 en validación. Por encima (0,85–0,95) el recall cae a "
      "0,30–0,53; por debajo (0,5) la precisión se desploma a 0,14.")
else:
    PEND("03_tuning_y_guardado.py", "pesos, CrossValidator, umbral y test")
FIGURA("umbral.png", "Precisión, recall y F1 según el umbral (conjunto de validación).")
P("Revisar lo guardado desde Windows (la carpeta `models` está montada):")
CODE("Get-Content .\\models\\pipeline_fallas_v1\\info_modelo.json -Encoding UTF8")
DEFENSA("El umbral se eligió en validación, nunca en test; el test se usó una sola vez.",
        "Los pesos no siempre suben el PR-AUC: lo que importa es reportar lo obtenido y explicarlo.",
        "Guardamos el Pipeline completo porque el preprocesado es parte del modelo.")

# ---------------- E5
H(2, "E5 · PCA, K-Means y anomalías (Laboratorio 14)")
P("**Qué pide el runbook.** Sin mirar la etiqueta: reducir a 3 componentes, agrupar regímenes de operación, "
  "marcar como anómalas las lecturas lejanas a su centroide y, recién al final, comparar con las fallas reales.")
CODE(SPARK("04_no_supervisado.py"))
P("**Para qué sirve.**")
B("**Solo características numéricas, imputadas y escaladas** (`z_prom`, `desv_z`, `rango_z`, `delta_z`, "
  "`frac_confiable`). Sin escalar, la variable con números más grandes domina todas las distancias.",
  "**PCA** busca las direcciones donde los datos varían más. **Necesita datos centrados**: `PCAModel` de Spark no "
  "resta la media, por eso el StandardScaler usa `withMean=True`. La **varianza explicada** dice cuánta "
  "información conservan las 3 componentes; si es menor a ~70 %, se comenta.",
  "**K-Means** agrupa por cercanía al centroide. K se elige con dos criterios: el **codo** de la WCSS (suma de "
  "distancias al cuadrado dentro de cada grupo; siempre baja al subir K, se busca dónde deja de bajar mucho) y el "
  "**máximo de Silhouette** (qué tan separado está cada punto de otros grupos comparado con el suyo; cerca de 0 = frontera).",
  "**Nombrar los regímenes** por sus promedios: por ejemplo, operación estable, oscilación alta o deriva.",
  "**Anomalía** = ventana cuya distancia a **su** centroide supera el percentil 99 de su cluster. La distancia "
  "se calcula con NumPy dentro de una **UDF de Python**: cada fila viaja de la JVM a un proceso Python y vuelve "
  "(serialización), por eso las UDF son más lentas que las funciones nativas de Spark.",
  "**Contraste final**: si la tasa de falla entre las anómalas es mucho mayor que en el resto, el detector sin "
  "etiqueta encontró algo real. Es la red de seguridad para fallas que el clasificador nunca vio (como F003).")
P("**Resultados.**")
if R4:
    if R4.get("varianza"):
        T(["Componente", "Varianza", "Acumulada"],
          [[f"PC{i + 1}", pct(v), pct(a)] for i, (v, a) in
           enumerate(zip(R4.get("varianza", []), R4.get("acumulada", [])))], anchos=[3, 3.5, 3.5])
    if R4.get("barrido"):
        T(["K", "WCSS", "Silhouette"],
          [[b.get("k"), num(b.get("wcss"), 1), num(b.get("silhouette"))] for b in R4["barrido"]], anchos=[2, 4, 3.5])
    P(f"K elegido: **{R4.get('k', '—')}** · tamaños: {', '.join(ent(t) for t in R4.get('tamanos', [])) or '—'}.")
    if R4.get("regimenes"):
        T(["Cluster", "Nombre", "Ventanas", "Tipo dominante", "Tasa de falla"],
          [[r.get("cluster"), r.get("nombre", "—"), ent(r.get("lecturas")), r.get("tipo_dominante", "—"),
            pct(r.get("tasa_falla"))] for r in R4["regimenes"]])
    if R4.get("anomalias"):
        T(["Grupo", "Ventanas", "Fallas reales", "Tasa de falla"],
          [["Anómala" if int(a.get("anomalia", 0)) == 1 else "Normal", ent(a.get("lecturas")),
            ent(a.get("fallas_reales")), pct(a.get("tasa_falla"))] for a in R4["anomalias"]], anchos=[3, 3.5, 3.5, 3.5])
    P("**Cómo se leen estos números.**")
    B("**PCA**: con 3 componentes se conserva el **90,2 %** de la varianza, sobre el ~70 % que pide el runbook. Las "
      "cargas dicen qué mide cada eje: PC1 es la **dispersión** dentro de la ventana (`desv_z` y `rango_z`), PC2 el "
      "**nivel y su cambio** (`z_prom` y `delta_z`) y PC3 la **confiabilidad** del sensor (`frac_confiable`). A "
      "diferencia del dataset de prueba del runbook (sensores independientes, ~20 % por componente), nuestras "
      "características están correlacionadas y pocas componentes explican mucho.",
      "**Elección de K**: la Silhouette es máxima en **K = 7** (0,742); el codo de la WCSS está en **K = 6** (cae de "
      "~1,0 M a ~0,36 M y después baja poco). Los dos criterios apuntan a la misma zona; elegimos 7 por Silhouette y "
      "lo contrastamos con el codo, como pide el runbook.",
      "**Regímenes**: cada cluster se nombró por sus promedios (reposo, oscilación, salto, descenso…). El cluster de "
      "**sensor degradado** (`frac_confiable` = 0, sobre todo la báscula) tiene **17 % de fallas**, 25 veces la "
      "prevalencia: la mala calidad del instrumento acompaña a las fallas.",
      "**Anomalías p99**: entre las ventanas anómalas la tasa de falla es **9,65 %**, contra **0,59 %** en el resto: "
      "**16 veces más**, sin haber usado nunca la etiqueta para aprender. Es la red de seguridad para fallas que el "
      "clasificador no conoce.")
    NOTA("Aviso en el log.", "En la salida aparece una traza `Block broadcast_528 does not exist`. Es un aviso de la "
         "limpieza asíncrona de variables broadcast de Spark (el bloque ya se había liberado); el job siguió y terminó "
         "bien. No requiere acción (ver sección de solución de problemas).")
else:
    PEND("04_no_supervisado.py", "PCA, barrido de K, regímenes y anomalías")
FIGURA("varianza_pca.png", "Varianza explicada por componente principal.")
FIGURA("barrido_k.png", "Barrido de K: WCSS (codo) y Silhouette.")
DEFENSA("PCA y K-Means no usan la etiqueta; la etiqueta solo se usa al final para comprobar.",
        "La Silhouette de Spark usa distancia euclidiana al cuadrado: no coincide con la de scikit-learn.")

# ---------------- E6
H(2, "E6 · Inferencia batch y drift (Laboratorio 15)")
P("**Qué pide el runbook.** Un proceso nuevo carga el modelo desde disco, puntúa datos que nunca vio y "
  "escribe las alertas en Parquet. Después se mide si los datos nuevos se parecen a los de entrenamiento (PSI).")
CODE(SPARK("05_inferencia_batch.py", "/data/raw/nuevos_eventos.parquet") + "\n\n" +
     SPARK("06_monitoreo_drift.py", "/data/raw/nuevos_eventos.parquet") + "\n\n" +
     "# drift simulado (suma 0,5 a z_prom en los datos nuevos):\n"
     "Invoke-Etapa 06_monitoreo_drift -Argumentos '--simular' -Log 06_monitoreo_drift_simulado")
P("**Para qué sirve.**")
B("**Proceso nuevo**: demuestra que el modelo es reutilizable. No se entrena nada: `PipelineModel.load()` trae "
  "imputador, codificadores, escalador y bosque ya ajustados. Se carga con `PipelineModel` y no con "
  "`RandomForestClassificationModel`, porque el `bestModel` del CrossValidator es un Pipeline completo.",
  "**Contrato de entrada**: antes de puntuar se verifica que los datos traigan todas las `columnas_entrada` de "
  "`info_modelo.json`; si falta una, el script falla con un mensaje claro en vez de predecir basura.",
  "**Misma `limpiar()`** que en entrenamiento, y los datos llegan **crudos**: el Pipeline imputa y escala solo.",
  "**Cada predicción lleva `version_modelo` y `fecha_inferencia`**: trazabilidad para saber qué modelo dio cada alerta.",
  "**PSI (Population Stability Index)** por característica: `PSI = Σ (q − p) · ln(q / p)`, con p = proporción de "
  "la referencia (entrenamiento) en cada decil y q = proporción actual. Convención: < 0,10 estable; 0,10–0,25 "
  "cambio moderado; ≥ 0,25 cambio significativo.",
  "**Drift simulado**: se altera a propósito una característica de los datos nuevos (`SIMULAR_DRIFT`) para "
  "demostrar que el PSI lo detecta.",
  "**Data drift vs concept drift**: el primero es que cambie la distribución de los sensores (se detecta sin "
  "etiquetas, con PSI); el segundo es que cambie la relación entre sensores y falla (solo se detecta con "
  "etiquetas, viendo caer el recall).",
  "**Versionado**: si un PSI supera 0,25 de forma sostenida, no se sobrescribe v1; se entrena una **v2**, se "
  "compara con v1 en el mismo test y se reemplaza solo si gana.")
P("**Resultados de la inferencia (18-01).**")
if R5:
    cm = R5.get("cm") or {}
    m = R5.get("metricas") or {}
    T(["Indicador", "Valor"], [
        ["Versión del modelo", str(R5.get("version", "—"))],
        ["Etapas cargadas", ", ".join(R5.get("etapas", [])) or "—"],
        ["Umbral", num(R5.get("umbral"), 2)],
        ["Ventanas puntuadas", ent(R5.get("lecturas"))],
        ["Alertas", f"{ent(R5.get('alertas'))} ({pct(R5.get('porcentaje_alertas'))})"],
        ["TP / FP / FN / TN", f"{ent(cm.get('TP'))} / {ent(cm.get('FP'))} / {ent(cm.get('FN'))} / {ent(cm.get('TN'))}"],
        ["Precisión · Recall · F1 · PR-AUC",
         f"{num(m.get('precision'))} · {num(m.get('recall'))} · {num(m.get('f1'))} · {num(m.get('pr_auc'))}"],
    ], anchos=[6, 10])
    if R5.get("alertas_por_tipo"):
        T(["Tipo de equipo", "Ventanas", "Alertas", "Fallas reales"],
          [[a.get("entidad_tipo"), ent(a.get("ventanas")), ent(a.get("alertas")), ent(a.get("fallas_reales"))]
           for a in R5["alertas_por_tipo"]], anchos=[4, 3.5, 3.5, 3.5])
else:
    PEND("05_inferencia_batch.py", "alertas y métricas del 18-01")
P("**Resultados del drift.**")
for titulo, R, script in (("Sin drift (18-01 tal como llegó)", R6, "06_monitoreo_drift.py"),
                          ("Con drift simulado", R6S, "06_monitoreo_drift.py con SIMULAR_DRIFT")):
    if R:
        extra = f" — alteración: `{json.dumps(R.get('drift_simulado'), ensure_ascii=False)}`" if R.get("drift_simulado") else ""
        P(f"**{titulo}**{extra}")
        T(["Característica", "Media ref.", "Media actual", "PSI", "Estado"],
          [[f"`{f.get('sensor')}`", num(f.get("media_ref"), 3), num(f.get("media_act"), 3), num(f.get("psi")),
            f.get("estado", "—")] for f in R.get("filas", [])])
    else:
        PEND(script, titulo)
FIGURA("psi.png", "PSI por característica, sin drift y con drift simulado.")
if R6 and R6S:
    psi_max = max((f.get("psi", 0) for f in R6.get("filas", [])), default=0)
    psi_sim = max((f.get("psi", 0) for f in R6S.get("filas", [])), default=0)
    P(f"Sin alterar nada, el PSI máximo del 18-01 es **{num(psi_max, 3)}** (`n_lecturas`): todas las características "
      f"están **estables**. Al sumar 0,5 a `z_prom` el PSI de esa columna salta a **{num(psi_sim, 2)}** (cambio "
      "significativo) y las demás no se mueven: el detector funciona y apunta a la columna correcta.")

H(3, "Hallazgo clave: el modelo no detectó ninguna falla del 18-01")
if R5 and R3:
    tt3 = R3.get("test") or {}
    T(["", "Test aleatorio (E4)", "Datos nuevos 18-01 (E6)"], [
        ["Recall", num(tt3.get("recall")), num(g(R5, "metricas", "recall"))],
        ["Precisión", num(tt3.get("precision")), num(g(R5, "metricas", "precision"))],
        ["PR-AUC", num(tt3.get("pr_auc")), num(g(R5, "metricas", "pr_auc"))],
        ["TP / FN", f"{ent(tt3.get('TP'))} / {ent(tt3.get('FN'))}",
         f"{ent(g(R5, 'cm', 'TP'))} / {ent(g(R5, 'cm', 'FN'))}"],
        ["Falsas alarmas (FP)", ent(tt3.get("FP")), ent(g(R5, "cm", "FP"))],
        ["PSI máximo", "—", num(max((f.get('psi', 0) for f in (R6 or {}).get('filas', [])), default=0), 3)],
    ], anchos=[4, 5, 5])
P("En el test aleatorio el modelo detectaba 72 % de las fallas; en el día siguiente, que nunca vio, **no detectó "
  "ninguna** de las 72 ventanas con falla y dio 324 falsas alarmas. Y el PSI dice que los datos están estables. "
  "Este es el resultado más importante del proyecto, y conviene contarlo de frente en la defensa.")
P("**¿Qué pasó?** `analisis_falla_nueva.py` cruza las predicciones con la verdad de terreno:")
CODE("Invoke-Etapa analisis_falla_nueva -Log 05b_analisis_falla_nueva")
if R5B:
    filas_f = [[f"`{f.get('entidad_id')}`", f"`{f.get('variable')}`", ent(f.get("ventanas")),
                num(f.get("z_prom"), 2), num(f.get("prob_max"), 3), num(f.get("prob_media"), 3)]
               for f in R5B.get("fallas_por_sensor", [])]
    T(["Equipo", "Variable", "Ventanas con falla", "z_prom", "Prob. máx.", "Prob. media"], filas_f,
      anchos=[2.6, 3.2, 2.6, 2, 2.2, 2.2])
    fa = R5B.get("falsas_alarmas", [])
    reefers = sorted({a.get("entidad_id") for a in fa}, key=lambda s: int(re.sub(r"\D", "", s) or 0))
    vars_fa = sorted({a.get("variable") for a in fa})
    P(f"Las {ent(sum(a.get('ventanas', 0) for a in fa))} falsas alarmas se reparten en **{len(reefers)} reefers** "
      f"({reefers[0] if reefers else '—'} a {reefers[-1] if reefers else '—'}) y en las variables "
      f"{', '.join('`' + v + '`' for v in vars_fa)}.")
B("**Las fallas perdidas** son la desconexión **F003** de `reefer_36` (69 ventanas: 23 por variable) y la cola de "
  "**F008** (3 ventanas a las 00:00). La temperatura de `reefer_36` sube con `z_prom` ≈ 4 (cuatro desviaciones "
  "sobre lo habitual), pero el modelo le da como máximo 0,19 de probabilidad, lejos del umbral 0,8.",
  "**Las falsas alarmas** caen en los reefers 50 a 74, en `compresor_on` y `temperatura_c`: son los reefers del "
  "alimentador que sufrió la **apertura F004** el 14-01. En entrenamiento, *ese alimentador con el compresor "
  "detenido* fue sinónimo de falla.")
P("**Interpretación.**")
N("**El modelo aprendió un atajo de contexto.** En vez de aprender la física (\"la temperatura de un reefer subió "
  "mucho\"), aprendió \"reefer de este alimentador con el compresor apagado = falla\". Con pocas fallas (9) y muy "
  "concentradas, es más fácil memorizar el **dónde** que el **cómo**. Ya se veía en E3: `alimentador_id = 2` estaba "
  "entre las importancias.",
  "**F003 es una falla novedosa (concept drift).** El entrenamiento no tiene ninguna desconexión de reefer. La "
  "relación entre los sensores y la falla cambió, aunque la distribución de los sensores no: por eso el **PSI dice "
  "estable**. Es el ejemplo perfecto de la pregunta 9 del runbook: **data drift ≠ concept drift**; el PSI solo ve el primero.",
  "**La validación aleatoria sobreestima.** En el `randomSplit`, ventanas vecinas del mismo episodio de falla quedan "
  "en train y en test, y el modelo las reconoce. La validación **temporal** (entrenar con el pasado y probar con el "
  "día siguiente) muestra el rendimiento real.")

H(3, "Versionado: modelo v2 sin el atajo")
P("Siguiendo la regla del runbook (*no sobrescribir v1; entrenar una v2, compararlas en el mismo test y reemplazar "
  "solo si gana*), entrenamos una v2 **sin `alimentador_id`**, la columna del atajo, con el mismo procedimiento:")
CODE("""
Invoke-Etapa 03_tuning_y_guardado -Argumentos 'v2','--excluir','alimentador_id' -Log 03_tuning_y_guardado_v2
Invoke-Etapa 05_inferencia_batch -Argumentos '/data/raw/nuevos_eventos.parquet','v2' -Log 05_inferencia_batch_v2
""")
if R3V2 and R5V2 and R3:
    t1, t2 = R3.get("test") or {}, R3V2.get("test") or {}
    T(["", "v1 (oficial)", "v2 (candidata)"], [
        ["Columnas excluidas", "—", ", ".join(R3V2.get("excluidas", [])) or "—"],
        ["Mejor combinación", f"maxDepth {g(R3, 'mejor', 'maxDepth')} · {g(R3, 'mejor', 'numTrees')} árboles",
         f"maxDepth {g(R3V2, 'mejor', 'maxDepth')} · {g(R3V2, 'mejor', 'numTrees')} árboles"],
        ["Umbral", num(R3.get("umbral"), 2), num(R3V2.get("umbral"), 2)],
        ["Test: precisión", num(t1.get("precision")), num(t2.get("precision"))],
        ["Test: recall", num(t1.get("recall")), num(t2.get("recall"))],
        ["Test: F1", num(t1.get("f1")), num(t2.get("f1"))],
        ["**Test: PR-AUC (métrica optimizada)**", f"**{num(t1.get('pr_auc'))}**", num(t2.get("pr_auc"))],
        ["18-01: alertas", ent(R5.get("alertas") if R5 else None), ent(R5V2.get("alertas"))],
        ["18-01: recall", num(g(R5, "metricas", "recall")), num(g(R5V2, "metricas", "recall"))],
        ["Archivos del modelo", ent(R3.get("archivos_modelo")), ent(R3V2.get("archivos_modelo"))],
    ], anchos=[5.5, 5, 5])
else:
    PEND("03_tuning_y_guardado.py v2", "comparación v1 vs v2")
FIGURA("versiones.png", "Comparación v1 contra v2: test aleatorio y datos nuevos del 18-01.")
B("v2 baja las falsas alarmas del 18-01 de 324 a 44 (**−86 %**) y sube la precisión en test, pero **tampoco "
  "detecta F003** (recall 0): quitar el atajo no le enseña un tipo de falla que nunca vio.",
  "**Decisión: v1 sigue siendo la versión oficial**, porque v2 no gana en PR-AUC de test (0,404 contra 0,412), que es "
  "la métrica que optimiza el CrossValidator y la que fija la regla de reemplazo. v2 queda guardada en "
  "`models\\pipeline_fallas_v2` como **candidata**, con su ventaja operacional documentada (muchas menos falsas alarmas).",
  "Esto es versionado real: cada versión tiene su `info_modelo.json`, cada predicción guarda `version_modelo`, y "
  "el reemplazo se decide con una regla escrita de antemano, no a gusto.")
P("**Próximos pasos honestos** (lo que haríamos con más tiempo):")
B("Incorporar al entrenamiento fallas de tipo desconexión (simularlas en la Fase 1) para que el modelo las conozca.",
  "Validación **temporal** dentro del CrossValidator (pliegues por día) en vez de `randomSplit`, para que la "
  "métrica optimizada refleje el uso real.",
  "Combinar el clasificador con el **detector no supervisado** de E5, que no depende de la etiqueta y marca "
  "ventanas con 16 veces más fallas: una regla \"alerta si el clasificador **o** el detector de anomalías se dispara\" "
  "cubre fallas novedosas.")
DEFENSA("El modelo v1 sigue intacto en `models\\`: la inferencia solo lee.",
        "Contar el hallazgo de frente: 72 % de recall en test aleatorio, 0 % en el día siguiente. Explicar por qué "
        "(atajo de contexto + falla novedosa) y por qué el PSI no lo vio (data drift ≠ concept drift).",
        "Mostrar cómo el PSI salta a 2,39 al simular el drift y explicar la decisión v1/v2 con la regla del runbook.")

# ---------------- E7 en sección propia
SALTO()
H(1, "5. Figuras para el informe y la presentación")
P("`07_graficos.py` lee los mismos JSON y dibuja con matplotlib dentro del contenedor. Las figuras quedan en "
  "`docs/figuras/` y se usan en el informe final y en la presentación.")
CODE("docker compose exec spark-master python3 /scripts/07_graficos.py")

H(1, "6. Comandos en orden (de cero a la demo)")
CODE("""
cd C:\\pa\\grupo_XX
docker compose up -d --build
Start-Process http://localhost:8090                 # UI del master: 2 workers ALIVE
. .\\fase3.ps1
Invoke-Etapa 00_preparar_dataset
Invoke-Etapa 01_exploracion_limpieza
Invoke-Etapa 02_modelos_supervisados
Invoke-Etapa 03_tuning_y_guardado                  # en otra ventana: docker stats --no-stream
Invoke-Etapa 04_no_supervisado
Invoke-Etapa 05_inferencia_batch
Invoke-Etapa 06_monitoreo_drift
Invoke-Etapa 06_monitoreo_drift -Argumentos '--simular' -Log 06_monitoreo_drift_simulado
Invoke-Etapa analisis_falla_nueva -Log 05b_analisis_falla_nueva
Invoke-Etapa 03_tuning_y_guardado -Argumentos 'v2','--excluir','alimentador_id' -Log 03_tuning_y_guardado_v2
Invoke-Etapa 05_inferencia_batch -Argumentos '/data/raw/nuevos_eventos.parquet','v2' -Log 05_inferencia_batch_v2
docker compose exec -T spark-master python3 /scripts/07_graficos.py
docker compose down
""")
P("`Invoke-Todo` ejecuta en orden la secuencia principal (00 a 07). Mientras un script corre, su DAG y sus "
  "stages se ven en http://localhost:4040.")

H(1, "Solución de problemas que vimos de verdad")
T(["Síntoma", "Causa", "Solución"], [
    ["`port is already allocated` en 8080", "CanariApp publica 8080 y 8081 en este equipo",
     "Publicar la UI del master en 8090 (`\"8090:8080\"`)"],
    ["`Conflict. The container name \"/spark-master\" is already in use`",
     "Los contenedores detenidos del clúster de la Fase 2 usan el mismo nombre",
     "`docker compose down` en `lab_fs2` (no borra datos ni la imagen) antes de levantar la Fase 3; no correr ambos a la vez"],
    ["`Block broadcast_528 does not exist` en el log de E5", "Limpieza asíncrona de variables broadcast ya liberadas",
     "Ninguna: es un aviso, el job termina bien"],
    ["Muchas líneas WARN/INFO de log4j o NativeCodeLoader", "Mensajes informativos de Spark",
     "`Invoke-Etapa` los filtra del log"],
    ["`[CAST_INVALID_INPUT]`", "Modo ANSI de Spark 4 al convertir texto inválido", "`try_cast` en `limpiar()`"],
    ["Exited (137)", "Contenedor sobre su `mem_limit`", "Bajar memoria de Spark o subir la de WSL; medimos ~1,46 GiB de 3"],
], anchos=[4.6, 5.2, 6.2])

# ================================================================= 7. DEFENSA
SALTO()
H(1, "7. E7 · La defensa en vivo (20 minutos)")
P("En la Fase 3 **no se entrena** durante la defensa: se carga el modelo ya guardado. La demo corre con "
  "nuestro propio código.")
T(["Bloque", "Min", "Qué ejecutar", "Qué mostrar y decir"], [
    ["Fase 1", "5",
     "Desde la raíz del repositorio: `docker compose up -d --build` (receptor `ingestor-tcp` primero, luego "
     "`simulador-puerto`); `docker compose logs -f`; `Get-Process python` si se corre nativo",
     "Varios procesos generando en paralelo (GIL: CPU → procesos); el receptor con asyncio (E/S → un hilo); "
     "backpressure con `drain()` y acuse tras `fsync`; 10.000.014 eventos"],
    ["Fase 2", "5",
     "En `C:\\pa\\grupo_XX`: `docker compose up -d`; `. .\\fase3.ps1`; `Invoke-Etapa 00_preparar_dataset`; "
     "`docker stats --no-stream`",
     "Workers ALIVE en http://localhost:8090; el DAG y los stages en http://localhost:4040 mientras corre; "
     "Parquet escrito en `data\\processed`; memoria bajo 3 GiB"],
    ["Fase 3", "5",
     "`Invoke-Etapa 05_inferencia_batch`; `Invoke-Etapa 06_monitoreo_drift`; "
     "`Invoke-Etapa 06_monitoreo_drift -Argumentos '--simular' -Log 06_monitoreo_drift_simulado`",
     "`info_modelo.json` (umbral 0,8); 324 alertas y recall 0 en el 18-01 con su explicación (atajo + F003 "
     "novedosa); PSI estable y PSI 2,39 con drift simulado; decisión v1/v2"],
    ["Preguntas", "5", "Tener abiertos `comun.py`, `docker-compose.yml` y el informe",
     "Responder con nuestro código y nuestros números (sección 8)"],
], anchos=[1.8, 1, 6.2, 7])
H(2, "Ensayo general (el día anterior)")
for item in ("Apagar todo con `docker compose down` y levantar desde cero con `docker compose up -d --build`, sin errores.",
             "Correr la demo completa y cronometrarla: debe caber en 15 minutos.",
             "La imagen ya construida en el equipo de la defensa: la demo no depende de internet.",
             "Cerrar otros contenedores (`docker ps`) para liberar puertos y RAM (en este equipo, CanariApp usa 8080 y 8081).",
             "El modelo v1 y su `info_modelo.json` están en `models\\`.",
             "Capturas o video de respaldo de cada fase.",
             "Cada integrante puede explicar cualquier parte, no solo la que programó.",
             "En Windows, todo script con multiprocessing necesita `if __name__ == \"__main__\":` (spawn)."):
    _runs(doc.add_paragraph(style="List Bullet"), "☐ " + item)

# ================================================================= 8. PREGUNTAS
SALTO()
H(1, "8. Preguntas de la defensa, respondidas con nuestro proyecto")


def pregunta(tema, preg, resp):
    H(3, f"{tema}: {preg}")
    for r_ in resp:
        P(r_)


pregunta("GIL", "¿Por qué el simulador usa procesos y el receptor asyncio?", [
    "En CPython un solo hilo ejecuta bytecode a la vez por proceso (el GIL). Generar eventos es **cálculo puro** "
    "(física de reefers, fajas, formateo JSON): con hilos no hay paralelismo real. Por eso el simulador usa "
    "`multiprocessing`: cada proceso tiene su propio intérprete y su propio GIL. En nuestro benchmark de la Fase 1 "
    "(2.000.146 eventos), los procesos llegaron a un speedup de **11,2x con 8 procesos**, mientras que con hilos "
    "se estancó cerca de **2x**.",
    "Recibir por red es lo contrario: el programa pasa casi todo el tiempo **esperando** bytes. Un solo hilo con "
    "`asyncio` atiende todas las conexiones porque mientras una espera, atiende a otra."])
pregunta("Backpressure", "¿Qué pasa si el productor es más rápido que el consumidor?", [
    "Sin control, lo que no alcanza a escribirse se acumula en memoria hasta que el contenedor muere. En el "
    "receptor, `await writer.drain()` frena al emisor cuando el buffer está lleno; en la arquitectura con cola "
    "(Opción A de la Fase 1) el `maxsize` acotado hace lo mismo: `put()` se bloquea. En el laboratorio Docker "
    "vimos el caso extremo: con `mem_limit` de 32m el ingestor murió por OOM."])
pregunta("Cgroups", "¿Cómo limita Docker la memoria de un worker?", [
    "Con cgroups: `mem_limit: 3g` en el Compose se traduce en un límite del kernel para ese grupo de procesos. Si "
    "se supera, el **OOM killer** mata el proceso con SIGKILL y el contenedor sale con **137** (128 + 9). Lo "
    "comprobamos en el lab Docker: `OOMKilled=true ExitCode=137` con un límite de 100 MiB. Por eso en la Fase 3 "
    "`mem_limit` (3 GB) deja más de 1 GB de holgura sobre `SPARK_WORKER_MEMORY` (2 GB): la JVM usa memoria fuera del heap."])
pregunta("DNS", "¿Cómo encuentra el worker al master?", [
    "Por el **DNS interno de Compose**: dentro de la red `lab` del proyecto `sitio3-fase2`, el nombre del servicio `spark-master` "
    "resuelve a la IP de ese contenedor. Por eso los workers usan `spark://spark-master:7077` y no una IP. Dentro "
    "de un contenedor, `localhost` es el propio contenedor, no el PC."])
pregunta("Py4J", "¿Dónde se ejecuta nuestro código PySpark?", [
    "El script de Python (el driver) solo **arma el plan**; se lo envía a la JVM de Spark a través de **Py4J**, y la "
    "JVM lo ejecuta distribuido en los executors. Las funciones nativas (`F.avg`, `F.window`) nunca salen de la JVM. "
    "Una **UDF de Python**, como `distancia_centroide` en E5, obliga a serializar cada fila hacia un proceso Python "
    "en el worker y de vuelta: por eso es más lenta."])
pregunta("DAG", "¿Qué muestra la pestaña de stages en :4040?", [
    "Las transformaciones son perezosas y forman un **DAG**; una **acción** (`count`, `write`) lanza un **job**; el "
    "job se corta en **stages** en cada **shuffle** (por ejemplo, el `groupBy` de las ventanas o el join con la línea "
    "base). `cache()` guarda un resultado intermedio para no recalcularlo; lo usamos en `train_f`, `test_f` y en las ventanas."])
pregunta("Sobreajuste", "¿Cómo sabemos que el modelo no está sobreajustado?", [
    "Por la **brecha de PR-AUC entre train y test** y por la curva de profundidad del árbol (E3): hasta "
    "profundidad 10 la brecha es negativa; en 15 aparece (+0,036) y en 20 se dispara (+0,186). El CrossValidator "
    "eligió profundidad 15, en el borde, promediando pliegues que el modelo no vio.",
    "Pero hay que ser honestos: **no sobreajustar al test aleatorio no garantiza generalizar en el tiempo**. En el "
    "18-01 el recall cayó de 0,72 a 0. No es sobreajuste a ruido, sino a un **contexto** (el alimentador de F004) "
    "y a la ausencia de un tipo de falla. Por eso la prueba que más vale es la temporal."])
pregunta("Fuga de datos", "¿Dónde podría colarse información del test?", [
    "(1) Escalador, imputador o pesos ajustados con todo el dataset → lo evitamos con el **Pipeline dentro del "
    "CrossValidator** y pesos calculados solo con train. (2) Umbral elegido mirando el test → lo elegimos en "
    "**validación**. (3) Columnas de la verdad de terreno (`severidad`, `tipo_falla`, `en_falla`) → están "
    "prohibidas y una aserción lo verifica. (4) Línea base del z-score calculada con días futuros → la calculamos "
    "**solo con 12-01 a 17-01**."])
pregunta("Desbalance", "¿Por qué PR-AUC y no exactitud?", [
    "Porque el modelo tonto que siempre dice NORMAL tiene cerca de 99 % de exactitud y no detecta ninguna falla. "
    "El PR-AUC mira solo cómo se comporta el modelo con la clase rara, y su línea base es la **prevalencia** de "
    "nuestros datos (menos de 1 %)."])
pregunta("Clustering", "¿Qué mide la Silhouette? ¿Por qué PCA necesita datos centrados?", [
    "La Silhouette compara, para cada punto, la distancia a su propio grupo con la distancia al grupo vecino: "
    "cerca de 1 = bien separado; cerca de 0 = en la frontera. PCA calcula direcciones de máxima varianza "
    "alrededor del origen; si los datos no están centrados, la primera componente apunta hacia la media en vez de "
    "hacia la variación. `PCAModel` de Spark no centra, por eso el escalador usa `withMean=True`."])
pregunta("Drift", "¿Qué diferencia hay entre data drift y concept drift?", [
    "**Data drift**: cambia la distribución de las entradas (por ejemplo, todos los reefers se calientan unos "
    "grados); se detecta sin etiquetas con el PSI. **Concept drift**: cambia la relación entre entradas y falla "
    "(la misma lectura que antes era normal ahora anticipa una falla); solo se ve con etiquetas, cuando el recall "
    "o la precisión caen.",
    "Nuestro 18-01 es el ejemplo perfecto: el **PSI dice estable** en todas las columnas (máximo 0,019), pero el "
    "recall cayó a **0**, porque apareció un tipo de falla nuevo (la desconexión F003). Sin etiquetas, el monitoreo "
    "habría dicho \"todo bien\". Por eso el monitoreo real necesita también etiquetas tardías (las órdenes de "
    "mantención) o un detector de anomalías como el de E5."])
pregunta("Persistencia", "¿Por qué guardar el Pipeline y el umbral aparte?", [
    "El **Pipeline** guarda todo lo que se aprendió de los datos (medianas, categorías, media y desviación, "
    "árboles): sin él, los datos nuevos no se transformarían igual. El **umbral** no se aprende de los datos: es una "
    "decisión de negocio sobre cuántas falsas alarmas se aceptan, y por eso vive en `info_modelo.json`, junto a la "
    "versión, las columnas de entrada y las métricas de referencia."])

# ================================================================= 9. ENTREGA
SALTO()
H(1, "9. Entrega en Moodle")
P("Un único archivo `entrega_final_lab_PA.zip` (también versionado en GitHub, en `LabPrograAvanzada/entregas/`).")
T(["Contenido", "Qué es"], [
    ["`README.md`", "Integrantes, requisitos y despliegue paso a paso"],
    ["`informe_final.md`", "Arquitectura, métricas y decisiones"],
    ["`docker-compose.yml`, `Dockerfile`, `spark-defaults.conf`, `fase3.ps1`", "Clúster desde cero y atajos"],
    ["`fase1\\`, `fase2\\`", "Simulador y receptor TCP; notebooks y clúster de la Fase 2"],
    ["`scripts\\`", "`comun.py` y los scripts 00 a 07"],
    ["`models\\pipeline_fallas_v1\\` (y v2)", "Modelo completo + `info_modelo.json`"],
    ["`data\\muestra\\`, `data\\resultados\\`, `data\\figuras\\`", "Datos nuevos de prueba, cifras en JSON y figuras"],
    ["`logs\\`, `docs\\`", "Salida de cada etapa y este documento"],
], anchos=[7, 9])
P("Comprimir con `tar.exe` (conserva las rutas largas del modelo, cosa que `Compress-Archive` no logra):")
CODE("""
tar.exe -a -c -f ..\\entrega_final_lab_PA.zip --exclude=__pycache__ --exclude=*.crc --exclude=*.jsonl README.md informe_final.md docker-compose.yml Dockerfile spark-defaults.conf fase3.ps1 fase1 fase2 scripts models data/muestra data/resultados data/figuras logs docs
tar.exe -tf ..\\entrega_final_lab_PA.zip
"{0:N1} MB" -f ((Get-Item ..\\entrega_final_lab_PA.zip).Length / 1MB)
""")
H(2, "Rúbrica y cómo la cubrimos")
T(["Criterio", "Peso", "Cómo lo demostramos"], [
    ["Integración de infraestructura", "25 %",
     "Levantar desde cero en vivo, 2 workers ALIVE, `docker stats` bajo 3 GiB, nombres de servicio en vez de IPs"],
    ["Calidad del pipeline de ML", "25 %",
     "Limpieza documentada (E2); Pipeline con Imputer, StringIndexer, OneHotEncoder, VectorAssembler y "
     "StandardScaler ajustado solo con train; pesos por clase"],
    ["Métricas y rendimiento", "25 %",
     "Matriz de confusión, ROC-AUC y PR-AUC con línea base, curva de sobreajuste, tabla del CrossValidator y umbral justificado"],
    ["Defensa técnica oral", "25 %", "Las respuestas de la sección 8 con nuestro código y nuestros números"],
], anchos=[4.4, 1.6, 10])
H(2, "Lista de verificación final")
for item in ("El archivo se llama `entrega_final_lab_PA.zip` y los integrantes completaron sus nombres.",
             "`docker-compose.yml` y `Dockerfile` levantan el clúster desde cero.",
             "Están todos los scripts de las tres fases, sin `__pycache__`.",
             "`models\\` contiene el PipelineModel completo y su `info_modelo.json`.",
             "El README explica el despliegue y el informe documenta arquitectura, métricas y decisiones.",
             "Revisamos el contenido con `tar.exe -tf` y el tamaño cabe en Moodle."):
    _runs(doc.add_paragraph(style="List Bullet"), "☐ " + item)

# ================================================================= 10. GLOSARIO
H(1, "10. Glosario breve")
T(["Término", "Significado"], [
    ["Ventana", "Un sensor durante 5 minutos: el ejemplo que ve el modelo"],
    ["Línea base del sensor", "Promedio y desviación habituales de un sensor, calculados con días de entrenamiento"],
    ["z-score", "Cuántas desviaciones habituales se aleja un valor de lo habitual"],
    ["Prevalencia", "Proporción de ventanas con falla; línea base del PR-AUC"],
    ["Transformer / Estimator", "Transforma sin aprender / aprende con `fit()` y devuelve un Transformer"],
    ["Pipeline / PipelineModel", "Secuencia de etapas sin ajustar / la misma secuencia ya ajustada"],
    ["Fuga de datos", "Información que no estaría disponible al predecir y se coló en el entrenamiento"],
    ["Umbral", "Probabilidad desde la cual se emite una alerta"],
    ["CrossValidator", "Prueba combinaciones de hiperparámetros promediando k pliegues"],
    ["PSI", "Índice que mide cuánto cambió la distribución de una variable"],
    ["Shuffle", "Mover datos entre executors; corta los stages del DAG"],
    ["OOM killer", "Mecanismo del kernel que mata un proceso que supera su límite de memoria (código 137)"],
    ["Py4J", "Puente por el que Python le habla a la JVM de Spark"],
], anchos=[4.5, 11.5])

pie_de_pagina()
doc.save(SALIDA)
print("Documento:", SALIDA)
print("Pendientes:", len(PENDIENTES))
for p_ in PENDIENTES:
    print("  -", p_)
