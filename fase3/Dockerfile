# Imagen única para master y workers (requisito R1 del runbook).
# Se mantiene Spark 4.0.1, la misma versión de la Fase 2: el runbook permite
# reutilizar el clúster sin cambiar de versión.
FROM apache/spark:4.0.1

USER root
# R2: MLlib necesita NumPy y la imagen oficial no lo trae.
# pandas, pyarrow y matplotlib solo se usan en 07_graficos.py (figuras del informe).
RUN pip install --no-cache-dir numpy==2.2.6 "pandas>=2.0,<3" "pyarrow>=14" "matplotlib>=3.7"

COPY spark-defaults.conf /opt/spark/conf/spark-defaults.conf

# /scripts en el PYTHONPATH: el driver y los executors importan comun.py igual.
ENV PYSPARK_PYTHON=python3 \
    PYTHONPATH=/scripts \
    MPLCONFIGDIR=/tmp/matplotlib

USER spark
