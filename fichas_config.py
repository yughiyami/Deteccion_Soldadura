
# Definición de campos para las Fichas Técnicas

# Ficha de Trazabilidad
TRAZABILIDAD_FIELDS = {
    "manual": [
        {"label": "Soldador (Nombre/Código)", "key": "soldador", "type": "text"},
        {"label": "Máquina de Soldar (Modelo/Potencia)", "key": "maquina", "type": "text"},
        {"label": "Proceso", "key": "proceso", "type": "text"},
        {"label": "WPS Aplicado", "key": "wps", "type": "text"},
        {"label": "Material Base (Norma/Lote/Espesor)", "key": "material_base", "type": "text"},
        {"label": "Consumible (Tipo/Lote/Fabricante)", "key": "consumible", "type": "text"},
        {"label": "Voltaje (V)", "key": "voltaje", "type": "number", "step": 0.1},
        {"label": "Corriente (A)", "key": "amperaje", "type": "number", "step": 1.0},
        {"label": "Velocidad de Avance (cm/min)", "key": "velocidad", "type": "number", "step": 0.1},
        {"label": "Caudal de Gas (L/min)", "key": "gas", "type": "number", "step": 0.5},
        {"label": "Temperatura Ambiente (°C)", "key": "temp_amb", "type": "number", "step": 0.5},
    ],
    "automatic": [
        {"label": "Código Único de Cordón", "key": "id_cordon"},
        {"label": "Imagen del Cordón", "key": "img_cordon"},
        {"label": "Mapa de Defectos", "key": "mapa_defectos"},
        {"label": "Perfil Geométrico", "key": "perfil_geom"},
        {"label": "Reporte Exportado", "key": "reporte_pdf"},
        {"label": "Aprobación Final", "key": "aprobacion_final"},
    ]
}

# Ficha de Geometría de Cordón
GEOMETRIA_FIELDS = {
    "manual": [
        {"label": "Distancia Cámara-Pieza (mm)", "key": "distancia_camara", "type": "number", "step": 1.0},
        {"label": "Tipo de Junta", "key": "tipo_junta", "type": "text"},
    ],
    "automatic": [
        {"label": "Ancho Promedio (W) [mm]", "key": "ancho_promedio"},
        {"label": "Altura del Refuerzo (H) [mm]", "key": "altura_refuerzo"},
        {"label": "Radio de Curvatura [mm]", "key": "radio_curvatura"},
        {"label": "Simetría del Cordón [%]", "key": "simetria"},
        {"label": "Ángulo de Mojado L [°]", "key": "angulo_mojado_l"},
        {"label": "Ángulo de Mojado R [°]", "key": "angulo_mojado_r"},
        {"label": "Rugosidad Aparente [Índice]", "key": "rugosidad"},
        {"label": "Secciones Críticas [mm pos]", "key": "secciones_criticas"},
    ]
}

# Ficha de Defectología
DEFECTOLOGIA_FIELDS = {
    "manual": [
        # "No especificada" first: nothing is recorded as the criterion until the inspector picks one.
        {"label": "Norma de Referencia", "key": "norma", "type": "selectbox", "options": ["No especificada", "ISO 5817", "AWS D1.1", "API 1104", "ASME IX"]},
        # Soldador y Material se heredan de Trazabilidad, pero se pueden mostrar como read-only o re-ingresar si cambia
    ],
    "automatic": [
        {"label": "Poros (Cant/Diám)", "key": "def_poros"},
        {"label": "Porosidad Lineal (Long)", "key": "def_porosidad_lineal"},
        {"label": "Socavado (Prof/Long)", "key": "def_socavado"},
        {"label": "Grietas Superficiales (Long)", "key": "def_grietas"},
        {"label": "Falta de Fusión (% Área)", "key": "def_falta_fusion"},
        {"label": "Exceso de Refuerzo (Alt)", "key": "def_exceso_refuerzo"},
        {"label": "Mordeduras (Cant/Long)", "key": "def_mordeduras"},
        {"label": "Spatter Excesivo (% Sup)", "key": "def_spatter"},
        {"label": "Cordón Irregular (Índice)", "key": "def_irregular"},
    ]
}

# Ficha de Dimensionalidad
DIMENSIONALIDAD_FIELDS = {
    "manual": [
        {"label": "Componente/Spool/Pipe", "key": "componente", "type": "text"},
        {"label": "Número de Junta", "key": "num_junta", "type": "text"},
        {"label": "Proyecto / OT", "key": "proyecto_ot", "type": "text"},
        {"label": "Preparación de la Junta", "key": "prep_junta", "type": "text"},
        {"label": "Longitud Total a Soldar (mm)", "key": "longitud_total", "type": "number", "step": 1.0},
    ],
    "automatic": [
        {"label": "Ancho del Cordón (W) [mm]", "key": "dim_ancho"},
        {"label": "Altura del Refuerzo (H) [mm]", "key": "dim_altura"},
        {"label": "Ángulo Mojado Izq [°]", "key": "dim_angulo_l"},
        {"label": "Ángulo Mojado Der [°]", "key": "dim_angulo_r"},
        {"label": "Uniformidad (% Desv)", "key": "dim_uniformidad"},
        {"label": "Rectitud (mm Desv)", "key": "dim_rectitud"},
        {"label": "Penetración Visible [mm]", "key": "dim_penetracion"},
    ]
}

# Registro de ensayo visual (contenido mínimo de ISO 17637, apartado 7).
# Todos los campos son opcionales: lo que no se registre figura como "No registrado" en la ficha PDF.
# Los campos c), d), e), g) y h) reutilizan datos de Trazabilidad, Dimensionalidad y Defectología.
ISO17637_FIELDS = {
    "manual": [
        {"label": "Fabricante del componente", "key": "fabricante_componente", "type": "text"},
        {"label": "Organismo de ensayo (si es distinto del fabricante)", "key": "organismo_ensayo", "type": "text"},
        {"label": "Espesor del material (mm)", "key": "espesor_mm", "type": "optional_number", "step": 0.5, "min": 0.1, "max": 1000.0},
        {"label": "Nivel de calidad (ISO 5817)", "key": "nivel_calidad", "type": "selectbox", "options": ["No especificado", "B", "C", "D"]},
        {"label": "Ubicación de las imperfecciones", "key": "ubicacion_imperfecciones", "type": "text"},
        {"label": "Alcance del ensayo (referencia a planos)", "key": "alcance_ensayo", "type": "text"},
        {"label": "Equipos o dispositivos de ensayo (cámara, galga, lupa)", "key": "equipos_ensayo", "type": "text"},
        {"label": "Nombre del inspector", "key": "inspector_nombre", "type": "text"},
        {"label": "Fecha del ensayo", "key": "fecha_ensayo", "type": "date"},
    ],
}

# Condiciones de observación (ISO 17637, apartado 4). Opcionales; solo generan una precaución.
OBSERVACION_FIELDS = {
    "manual": [
        {"label": "Iluminancia en la superficie (lx)", "key": "iluminancia_lx", "type": "optional_number", "step": 10.0, "min": 0.0, "max": 100000.0},
        {"label": "Distancia de observación (mm)", "key": "distancia_observacion_mm", "type": "optional_number", "step": 10.0, "min": 0.0, "max": 100000.0},
        {"label": "Ángulo de observación (°)", "key": "angulo_observacion_deg", "type": "optional_number", "step": 5.0, "min": 0.0, "max": 180.0},
    ],
}
