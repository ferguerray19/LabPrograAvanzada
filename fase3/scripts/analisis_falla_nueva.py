"""Análisis complementario de E6: ¿por qué el modelo v1 no detecta las fallas del 18-01?

Cruza las predicciones con la verdad de las ventanas nuevas y describe las ventanas con falla.
Se ejecuta con Python simple dentro del master (las tablas son chicas):
  docker compose exec -T spark-master python3 /scripts/analisis_falla_nueva.py
"""
import json
import pandas as pd

pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 30)
pred = pd.read_parquet("/data/predictions/resultados.parquet")
nuevos = pd.read_parquet("/data/raw/nuevos_eventos.parquet")
clave = ["entidad_id", "ventana_inicio", "variable"]
df = pred.merge(nuevos[clave + ["etiqueta"]], on=clave)

fallas = df[df.etiqueta == 1]
print("Ventanas con falla el 18-01 por sensor:")
resumen = (fallas.groupby(["entidad_id", "variable"])
           .agg(ventanas=("etiqueta", "size"), desde=("ventana_inicio", "min"), hasta=("ventana_inicio", "max"),
                z_prom=("z_prom", "mean"), desv_z=("desv_z", "mean"), n_lecturas=("n_lecturas", "mean"),
                prob_max=("prob_falla", "max"), prob_media=("prob_falla", "mean"))
           .reset_index())
print(resumen.to_string(index=False))
print("\nProbabilidad de falla: ventanas con falla vs normales")
print(df.groupby("etiqueta")["prob_falla"].describe().to_string())
fp = df[(df.alerta == 1) & (df.etiqueta == 0)]
print("\nFalsas alarmas por sensor:")
print(fp.groupby(["entidad_id", "variable"]).agg(ventanas=("alerta", "size"),
      z_prom=("z_prom", "mean"), prob=("prob_falla", "mean")).reset_index().to_string(index=False))
with open("/data/resultados/05b_analisis_falla_nueva.json", "w", encoding="utf-8") as f:
    json.dump({"fallas_por_sensor": json.loads(resumen.to_json(orient="records", date_format="iso")),
               "falsas_alarmas": json.loads(fp.groupby(["entidad_id", "variable"]).size()
                                            .reset_index(name="ventanas").to_json(orient="records"))},
              f, indent=2, ensure_ascii=False)
