"""07 · Figuras del informe y de la defensa, a partir de /data/resultados/*.json.

No usa Spark: los resultados ya son tablas chicas. Se ejecuta dentro del master:
  docker compose exec -T spark-master python3 /scripts/07_graficos.py
Salida: /data/figuras/*.png  (en Windows: data\figuras)
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

R, SAL = "/data/resultados", "/data/figuras"
os.makedirs(SAL, exist_ok=True)
AZUL, ROJO, GRIS, VERDE, NARANJO = "#2a6fdb", "#d64545", "#8a8f98", "#2e9e5b", "#e08a1e"
plt.rcParams.update({"figure.dpi": 130, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.alpha": 0.3, "font.size": 10})


def leer(nombre):
    ruta = f"{R}/{nombre}.json"
    return json.load(open(ruta, encoding="utf-8")) if os.path.exists(ruta) else None


def guardar(fig, nombre):
    fig.tight_layout()
    fig.savefig(f"{SAL}/{nombre}.png")
    plt.close(fig)
    print("figura:", f"{SAL}/{nombre}.png")


sup, tun, nos, inf, inf2, tun2 = (leer(n) for n in ("02_supervisados", "03_tuning", "04_no_supervisado",
                                                    "05_inferencia", "05_inferencia_v2", "03_tuning_v2"))
lim = leer("01_limpieza")

# 1) Matriz de confusión del modelo final (test)
if tun:
    t = tun["test"]
    m = np.array([[t["TP"], t["FN"]], [t["FP"], t["TN"]]])
    fig, ax = plt.subplots(figsize=(4.6, 3.8))
    ax.imshow(np.log10(m + 1), cmap="Blues")
    ax.grid(False)
    for (i, j), v in np.ndenumerate(m):
        ax.text(j, i, f"{['TP', 'FN', 'FP', 'TN'][i * 2 + j]}\n{v:,}".replace(",", "."), ha="center",
                va="center", fontsize=12, color="white" if (i, j) == (1, 1) else "black")
    ax.set_xticks([0, 1], ["Predijo FALLA", "Predijo NORMAL"])
    ax.set_yticks([0, 1], ["Real FALLA", "Real NORMAL"])
    ax.set_title(f"Modelo v1 en test (umbral {tun['umbral']})\nprecisión {t['precision']:.2f} · "
                 f"recall {t['recall']:.2f} · F1 {t['f1']:.2f}")
    guardar(fig, "matriz_confusion")

# 2) Comparación de modelos de E3 + línea base
if sup:
    nombres = ["Línea base"] + list(sup["modelos"])
    filas = [sup["linea_base"]] + list(sup["modelos"].values())
    metricas_ = ["precision", "recall", "f1", "pr_auc"]
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    x = np.arange(len(metricas_))
    w = 0.8 / len(nombres)
    for k, (n, f) in enumerate(zip(nombres, filas)):
        ax.bar(x + k * w, [f.get(mm, 0) for mm in metricas_], w, label=n,
               color=[GRIS, AZUL, VERDE, NARANJO][k % 4])
    ax.set_xticks(x + w * (len(nombres) - 1) / 2, ["Precisión", "Recall", "F1", "PR-AUC"])
    ax.set_ylim(0, 1.05)
    ax.set_title("Lab 12: modelos con umbral 0,5 (clase FALLA, test)")
    ax.legend(fontsize=8, ncol=4, loc="upper center")
    guardar(fig, "comparacion_modelos")

# 3) Curva de sobreajuste
if sup:
    c = sup["curva"]
    fig, ax = plt.subplots(figsize=(6, 3.6))
    p = [r["maxDepth"] for r in c]
    ax.plot(p, [r["train"] for r in c], "o-", color=AZUL, label="train")
    ax.plot(p, [r["test"] for r in c], "o-", color=ROJO, label="test")
    ax.fill_between(p, [r["test"] for r in c], [r["train"] for r in c], color=ROJO, alpha=0.08)
    ax.set_xlabel("maxDepth del árbol")
    ax.set_ylabel("PR-AUC")
    ax.set_title("Curva de sobreajuste: la brecha se abre desde profundidad 15")
    ax.legend()
    guardar(fig, "curva_sobreajuste")

# 4) Importancias
if sup:
    imp = sup["importancias"][::-1]
    fig, ax = plt.subplots(figsize=(6.5, 4))
    ax.barh([i["feature"] for i in imp], [i["importancia"] for i in imp], color=AZUL)
    ax.set_xlabel("importancia (Random Forest)")
    ax.set_title("Variables más importantes")
    guardar(fig, "importancias")

# 5) Umbral en validación
if tun:
    u = tun["umbrales"]
    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    xs = [r["umbral"] for r in u]
    for k, col in (("precision", AZUL), ("recall", ROJO), ("f1", VERDE)):
        ax.plot(xs, [r[k] for r in u], "o-", color=col, label=k.replace("precision", "precisión"))
    ax.axvline(tun["umbral"], color=GRIS, ls="--")
    ax.text(tun["umbral"], 1.02, f" umbral elegido {tun['umbral']}", color=GRIS)
    ax.set_xlabel("umbral sobre prob_falla")
    ax.set_ylim(0, 1.1)
    ax.set_title("Elección del umbral en VALIDACIÓN (nunca en test)")
    ax.legend(loc="lower left")
    guardar(fig, "umbral")

# 6) PCA
if nos:
    v, a = nos["varianza"], nos["acumulada"]
    fig, ax = plt.subplots(figsize=(5.5, 3.4))
    pcs = [f"PC{i}" for i in range(1, len(v) + 1)]
    ax.bar(pcs, v, color=AZUL, label="por componente")
    ax.plot(pcs, a, "o-", color=ROJO, label="acumulada")
    ax.axhline(0.7, color=GRIS, ls=":")
    ax.set_ylim(0, 1.05)
    ax.set_title(f"PCA: con 3 componentes se explica {a[2]:.0%}")
    ax.legend()
    guardar(fig, "varianza_pca")

# 7) Barrido de K
if nos:
    b = nos["barrido"]
    fig, ax1 = plt.subplots(figsize=(6.2, 3.6))
    ks = [r["k"] for r in b]
    ax1.plot(ks, [r["wcss"] for r in b], "o-", color=AZUL)
    ax1.set_xlabel("K")
    ax1.set_ylabel("WCSS (codo)", color=AZUL)
    ax2 = ax1.twinx()
    ax2.plot(ks, [r["silhouette"] for r in b], "s--", color=ROJO)
    ax2.set_ylabel("Silhouette", color=ROJO)
    ax2.grid(False)
    ax1.axvline(nos["k"], color=GRIS, ls="--")
    ax1.set_title(f"K-Means: K elegido = {nos['k']} (máxima Silhouette)")
    guardar(fig, "barrido_k")

# 8) PSI sin y con drift simulado
d0, d1 = leer("06_drift"), leer("06_drift_simulado")
if d0:
    cols = [f["sensor"] for f in d0["filas"]]
    fig, ax = plt.subplots(figsize=(7, 3.8))
    y = np.arange(len(cols))
    ax.barh(y - 0.2, [f["psi"] for f in d0["filas"]], 0.4, color=AZUL, label="18-01 real")
    if d1:
        ax.barh(y + 0.2, [f["psi"] for f in d1["filas"]], 0.4, color=ROJO, label="18-01 + drift simulado")
    ax.set_yticks(y, cols)
    ax.set_xscale("symlog", linthresh=0.01)
    for lim_, txt in ((0.10, "0,10"), (0.25, "0,25")):
        ax.axvline(lim_, color=GRIS, ls="--")
        ax.text(lim_, len(cols) - 0.4, f" {txt}", color=GRIS)
    ax.set_xlabel("PSI (escala log)")
    ax.set_title("Data drift por columna")
    ax.legend(loc="center right")
    guardar(fig, "psi")

# 9) v1 vs v2
if tun and tun2 and inf and inf2:
    etiquetas = ["F1 test", "PR-AUC test", "Falsas alarmas 18-01\n(÷1000)"]
    v1 = [tun["test"]["f1"], tun["test"]["pr_auc"], inf["cm"]["FP"] / 1000]
    v2 = [tun2["test"]["f1"], tun2["test"]["pr_auc"], inf2["cm"]["FP"] / 1000]
    fig, ax = plt.subplots(figsize=(6.2, 3.4))
    x = np.arange(3)
    ax.bar(x - 0.2, v1, 0.4, color=AZUL, label="v1 (con alimentador_id)")
    ax.bar(x + 0.2, v2, 0.4, color=VERDE, label="v2 (sin alimentador_id)")
    for xi, a_, b_ in zip(x, v1, v2):
        ax.text(xi - 0.2, a_, f"{a_:.3f}", ha="center", va="bottom", fontsize=8)
        ax.text(xi + 0.2, b_, f"{b_:.3f}", ha="center", va="bottom", fontsize=8)
    ax.set_xticks(x, etiquetas)
    ax.set_title("Versionado: v2 baja las falsas alarmas, no gana en PR-AUC")
    ax.legend(fontsize=8)
    guardar(fig, "versiones")

# 10) Balance de clases
if lim:
    cl = lim["clases"]
    fig, ax = plt.subplots(figsize=(5, 2.6))
    ax.barh(["NORMAL", "FALLA"], [cl.get("0", 0), cl.get("1", 0)], color=[GRIS, ROJO])
    for i, v in enumerate([cl.get("0", 0), cl.get("1", 0)]):
        ax.text(v, i, f" {v:,}".replace(",", "."), va="center")
    ax.set_xscale("log")
    ax.set_title(f"Desbalance: {lim['prevalencia']:.2%} de ventanas con falla")
    guardar(fig, "balance_clases")
