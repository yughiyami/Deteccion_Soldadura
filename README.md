# Sistema de Gestión de Calidad de Soldadura con IA

Este proyecto implementa un sistema integral para la detección y gestión de defectos en soldadura utilizando Inteligencia Artificial (YOLOv8). El sistema cubre desde la inspección de la superficie del material base hasta el análisis post-soldadura, generando reportes técnicos detallados.

## 🚀 Características Principales

*   **Consola de inspección en modo oscuro**: terminología técnica (ISO 6520-1 cuando existe equivalencia), indicadores geométricos (medidores angular y lineal) y criterios de aceptación tomados de la API.
*   **Flujo de Trabajo Guiado** en cuatro pasos: 1. Trazabilidad y pre-soldeo, 2. Inspección, 3. Evaluación, 4. Dictamen e informe.
*   **Asistente pre-soldeo** (Fase 2): recomienda consumible, parámetros eléctricos y precalentamiento a partir del material base, el espesor y el tipo de carga. Es orientativo y no sustituye un WPS calificado.
*   **Filtro de color de manchas** (Fase 2): clasifica cada mancha detectada como óxido, aceite o no concluyente a partir del color, y lo contrasta con la clase del modelo (CONSISTENTE, CONTRADICHO, RECLASIFICADO o NO VERIFICADO; el color nunca confirma aceite, porque la magnetita también es oscura). Anota la detección; nunca la modifica.
*   **Doble Inspección con IA**:
    1.  **Modelo de Superficie**: Detecta indicaciones sobre la superficie del material base (manchas de agua, aceite y seda, inclusiones, pliegues, etc.). **No detecta óxido** (ver la nota más abajo).
    2.  **Modelo de Soldadura**: Detecta indicaciones en el cordón (porosidad, grietas, socavado, etc.). Su salida son indicaciones, no un dictamen de aceptación.
*   **Generación de Fichas Técnicas**: Automáticamente genera fichas de Trazabilidad, Geometría, Defectología y Dimensionalidad.
*   **Despliegue Flexible**: Dockerizado y listo para desplegar en local o VPS.

## 🛠️ Tecnologías

*   **Python 3.11**
*   **Streamlit**: Interfaz de usuario web.
*   **Ultralytics YOLOv8**: Modelos de detección de objetos.
*   **OpenCV & Pillow**: Procesamiento de imágenes.
*   **Pandas**: Manejo de datos y reportes.

## 📊 Reporte Técnico de Modelos IA

A continuación se presentan las métricas de rendimiento de los modelos entrenados e integrados en el sistema.

### 1. Modelo de Defectos de Superficie (GC10-DET)
Este modelo analiza la chapa metálica antes de soldar y señala discontinuidades superficiales.

> **Corrección importante**: GC10-DET es un conjunto de imágenes en escala de grises y **no tiene clase de óxido**. Este modelo **no detecta óxido**, y un resultado sin detecciones no demuestra que la superficie esté limpia. La única evidencia de óxido proviene del filtro de color de manchas, que es una evidencia complementaria y no un detector entrenado. Sus umbrales **no están calibrados** con fotos reales y deben tratarse como provisionales. El fundamento está en [`docs/investigacion_fase2.md`](docs/investigacion_fase2.md).

*   **Dataset**: GC10-DET (Public Dataset)
*   **Clases Detectadas**:
    *   Punching (Perforación)
    *   Weld_line (Línea de soldadura)
    *   Crescent_gap (Hueco creciente)
    *   Water_spot (Mancha de agua)
    *   Oil_spot (Mancha de aceite)
    *   Silk_spot (Mancha de seda)
    *   Inclusion (Inclusión)
    *   Rolled_pit (Picadura laminada)
    *   Crease (Pliegue)
    *   Waist_folding (Plegado de cintura)

**Métricas de Entrenamiento (Última Época):**

| Métrica | Valor | Descripción |
| :--- | :--- | :--- |
| **Precisión (Precision)** | **0.715** | % de detecciones correctas sobre el total de detecciones. |
| **Exhaustividad (Recall)** | **0.604** | % de defectos reales que fueron detectados. |
| **mAP@50** | **0.639** | Precisión media con umbral de IoU del 50%. |
| **mAP@50-95** | **0.330** | Precisión media promediada sobre varios umbrales (más estricto). |

---

### 2. Modelo de Defectos de Soldadura (Welding Defect)
Este modelo analiza el cordón de soldadura final para identificar fallos críticos.

*   **Dataset**: Welding Defect Detection (Roboflow)
*   **Clases Detectadas**:
    *   Bad Welding (Soldadura Defectuosa / Irregular)
    *   Crack (Grieta)
    *   Excess Reinforcement (Exceso de Refuerzo)
    *   Good Welding (Soldadura Correcta)
    *   Porosity (Porosidad)
    *   Spatters (Salpicaduras)
    *   Undercut (Socavado)

**Métricas de Entrenamiento (Última Época):**

| Métrica | Valor | Descripción |
| :--- | :--- | :--- |
| **Precisión (Precision)** | **0.694** | % de detecciones correctas sobre el total de detecciones. |
| **Exhaustividad (Recall)** | **0.620** | % de defectos reales que fueron detectados. |
| **mAP@50** | **0.665** | Precisión media con umbral de IoU del 50%. |
| **mAP@50-95** | **0.389** | Precisión media promediada sobre varios umbrales. |

> **Nota sobre Detección**: El modelo puede clasificar áreas con múltiples poros pequeños como "Bad Welding" en lugar de "Porosity" individual. El sistema mapea automáticamente "Bad Welding" a "Cordón Irregular" en el reporte.

## 📦 Instalación y Despliegue

### Requisitos Previos
*   Docker y Docker Compose instalados.

### Pasos para Ejecutar

1.  **Clonar el repositorio**:
    ```bash
    git clone https://github.com/yughiyami/Deteccion_Soldadura.git
    cd Deteccion_Soldadura
    ```

2.  **Construir y Levantar Contenedor**:
    ```bash
    docker-compose up --build
    ```

3.  **Acceder a la Aplicación**:
    Abrir navegador en `http://localhost:8501`.

### Estructura del Proyecto

*   `app.py`: Punto de entrada de la consola (Streamlit); solo enruta los cuatro pasos.
*   `ui/`: Cliente delgado de la API. Nunca importa OpenCV, la API ni los módulos de medición.
    *   `ui/theme.py`: Única fuente de los colores del tema (con prueba de contraste WCAG).
    *   `ui/views/`: Una vista por paso. `ui/components/`: Paneles reutilizables.
    *   `ui/gauges.py`, `ui/markup.py`, `ui/terminology.py`: Medidores SVG, marcado HTML escapado y terminología técnica.
*   `.streamlit/config.toml`: Tema oscuro de la consola (generado desde `ui/theme.py`).
*   `api/`: API FastAPI (Módulos A y B, inferencia, asistente pre-soldeo, `GET /acceptance-criteria`).
*   `modules/`: Lógica de dominio: `contaminant`, `vgroove`, `preweld_advisor` y `stain_color`.
*   `docs/investigacion_fase2.md`: Investigación y fuentes de la Fase 2.
*   `docs/investigacion_proyectos_similares.md`: Investigación de sistemas similares, normas y brechas.
*   `docs/model_card.md`: Ficha de los modelos YOLO (métricas medidas, uso previsto, límites). `scripts/evaluate_models.py` las reproduce.
*   `fichas_config.py`: Configuración de campos para los reportes.
*   `train_surface_model.py`: Script para entrenar el modelo de superficie.
*   `train_model.py`: Script para entrenar el modelo de soldadura.
*   `models/`: Carpeta que contiene los pesos entrenados (`.pt`).
*   `Dockerfile` & `docker-compose.yml`: Configuración de contenedores.

## 🤝 Contribución
Proyecto desarrollado para la mejora del aseguramiento de calidad en procesos de soldadura mediante visión artificial.
