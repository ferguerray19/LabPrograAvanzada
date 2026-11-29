# Atajo de PowerShell para la Fase 3 (sección E1.2 del runbook).
# Uso, desde C:\pa\grupo_XX:
#   . .\fase3.ps1                                  # carga las funciones en la ventana
#   Invoke-Spark /scripts/01_exploracion_limpieza.py
#   Invoke-Etapa 01_exploracion_limpieza           # igual, pero guarda el log en logs\
#   Invoke-Todo                                    # 00 a 07 en orden

function Invoke-Spark {
    # Memoria: cada worker ofrece 2 GB y su contenedor tiene 3 GB (R4); el driver corre en el master.
    # --py-files reparte comun.py a los executors (la imagen de la Fase 2 no tiene /scripts en el PYTHONPATH).
    docker compose exec -T spark-master /opt/spark/bin/spark-submit --master spark://spark-master:7077 `
        --driver-memory 1536m --conf spark.executor.memory=1536m --py-files /scripts/comun.py @args
}

function Invoke-Etapa {
    param([Parameter(Mandatory)][string]$Nombre, [string[]]$Argumentos = @(), [string]$Log = $Nombre)
    $inicio = Get-Date
    # Se filtran los avisos informativos de Spark (sección 10: "no requieren acción")
    Invoke-Spark "/scripts/$Nombre.py" @Argumentos 2>&1 |
        ForEach-Object { "$_" } |
        Where-Object { $_ -notmatch '^\s*$|^\S+ \S+ (WARN|INFO) |^\[Stage|NativeCodeLoader|log4j|setLogLevel|incubator modules|^Using Spark' } |
        Tee-Object -FilePath "logs\$Log.txt"
    $s = ((Get-Date) - $inicio).TotalSeconds
    "== $Nombre terminado en {0:N0} s ==" -f $s | Tee-Object -FilePath "logs\$Log.txt" -Append
}

function Invoke-Todo {
    Invoke-Etapa 00_preparar_dataset
    Invoke-Etapa 01_exploracion_limpieza
    Invoke-Etapa 02_modelos_supervisados
    Invoke-Etapa 03_tuning_y_guardado
    Invoke-Etapa 04_no_supervisado
    Invoke-Etapa 05_inferencia_batch
    Invoke-Etapa 06_monitoreo_drift
    Invoke-Etapa 06_monitoreo_drift -Argumentos '--simular' -Log 06_monitoreo_drift_simulado
    docker compose exec -T spark-master python3 /scripts/07_graficos.py
}
