# Investigación técnica — Fase 2

*Fecha: 2026-12-11. Respalda el filtro colorimétrico, el asistente pre-soldeo y la terminología de la interfaz.*

## Cómo leer este documento

Cada dato lleva un nivel de confianza, que el asistente pre-soldeo también expone al usuario:

| Nivel | Significado |
|---|---|
| **Verificado** | Leído en el documento de la fuente (ficha de fabricante, norma reproducida, artículo). |
| **Secundario** | Tomado de un resumen, una guía de terceros o un extracto; no se abrió la fuente original. |
| **Práctica general** | Criterio de oficio sin fuente consultada. |

**Límites de esta investigación.** No se tuvo acceso al texto oficial de AWS D1.1, AWS D1.2, AWS A3.0, ASTM E1316 ni ISO 6520-1 (de pago). Las tablas de D1.1 provienen de un manual del Ejército de EE. UU. que reproduce una edición de aproximadamente 1996-2000. **Un ingeniero de soldadura debe contrastarlas con la edición contractual antes de usarlas en producción.**

## Hallazgos que condicionan el diseño

1. **El detector de superficie nunca aprendió color.** GC10-DET es un dataset en escala de grises según sus autores [1]. Medición propia: 285 de 285 imágenes muestreadas de `gc10_yolo_dataset` tienen diferencia cero entre canales.
2. **El detector no tiene clase "óxido".** Sus diez clases incluyen manchas de agua, aceite y seda, pero no corrosión [1]. El filtro colorimétrico es la única evidencia de óxido.
3. **No hay fotos reales en color para calibrar.** `surface_dataset` (Rust/Oil/Water/Dirt) contiene 15 imágenes sintéticas con cuadrados pintados. Los umbrales de color son un punto de partida, no una calibración.
4. **El óxido negro (magnetita) no se distingue del aceite por color.** Ambos son oscuros y casi neutros (práctica general).

## 1. Colorimetría: óxido y aceite

Escala OpenCV: H 0-179, S y V 0-255. Lab en unidades CIE.

| Dato | Valor | Confianza |
|---|---|---|
| Óxido en HSV [2] | H 0-11 y 175-179, S ≥ 50, V ≥ 50. Exactitud reportada 69 %, con 27 falsos positivos en 63 imágenes sin óxido | Verificado |
| Óxido en HSV, otro estudio [3] | H 0-15, S 140-255, V 80-180 (el artículo es inconsistente en la escala) | Verificado |
| Tono Munsell mediano [4] | Hematita 1.2YR, lepidocrocita 6.8YR, goethita 0.4Y | Verificado |
| Plano a\*b\* para óxido con luz no uniforme [5] | Exactitud superior al 90 % | Verificado |
| Tono inestable con baja saturación; usar estadística circular, V = 1 − R [6] | Cualitativo | Verificado |
| Valores CIELAB por fase de óxido | No encontrados | — |
| Métrica publicada de iridiscencia de aceite sobre acero | No encontrada | — |

El límite superior de tono se amplía de 11 a 25 para cubrir goethita y lepidocrocita; es una **inferencia** a partir de [4]. La comparación contra un anillo de acero alrededor de la detección y los umbrales de oscurecimiento, croma e iridiscencia son **criterio de ingeniería**.

## 2. Asistente pre-soldeo

### 2.1 Precalentamiento, aceros al carbono [7] — Verificado (edición ~1996-2000)

| Espesor de la parte más gruesa | Cat. A: SMAW sin bajo hidrógeno | Cat. B: SMAW bajo hidrógeno, GMAW, FCAW, SAW |
|---|---|---|
| 3 a 19 mm | 0 °C* | 0 °C* |
| > 19 a 38 mm | 66 °C | 10 °C |
| > 38 a 63.5 mm | 107 °C | 66 °C |
| > 63.5 mm | 150 °C | 107 °C |

\* Con metal base por debajo de 0 °C hay que calentarlo a 21 °C como mínimo y mantenerlo durante la soldadura.

- Categoría A: A36, A53 Gr. B. Categoría B: A36, A572 Gr. 50, A53 Gr. B.
- A572 Gr. 50 **no** figura en la categoría A: no corresponde E6010 ni E6013.
- A106 Gr. B no figura en la tabla consultada; una calculadora de terceros lo incluye (secundario).

### 2.2 Otros materiales

| Material | Precalentamiento | Entre pasadas | Confianza |
|---|---|---|---|
| A514 (templado y revenido) | 10 °C hasta 19 mm; 52 °C hasta 38 mm; 79 °C hasta 63.5 mm; sin dato por encima | máx. 200 °C | Secundario [8]. No precalificado en D1.1 |
| AISI 1045 | mín. 200 °C | sin dato | Verificado [9] |
| AISI 4140 | mín. 350 °C según Kobelco [9]; 204-316 °C según The Fabricator [10] | — | **Las fuentes discrepan**: exige WPS calificado |
| 304/304L, 316/316L | No requiere [11] | máx. 150 °C | Verificado / secundario |
| 6061-T6 y 5083 | No requiere; si se aplica, máx. 120 °C (250 °F) y no más de 15 min | máx. 120 °C | Secundario [12] |
| Fundición gris | Hasta 6 mm, temperatura ambiente; más gruesa, 300-330 °C [13]. ESAB admite soldadura en frío o unos 250 °C [14] | — | Verificado; **las fuentes discrepan** |

### 2.3 Material de aporte

| Material | Aporte | Confianza |
|---|---|---|
| Aceros al carbono | E7018 (bajo hidrógeno) para carga dinámica, estructural o espesores altos. E6013 solo estático y delgado | Verificado que el bajo hidrógeno es para trabajo crítico [15]; el corte de espesor es práctica general |
| Servicio a baja temperatura | E7018-1 (100 J a −45 °C) | Verificado [16] |
| A514 | E11018M hasta 63.5 mm; E10018M por encima | Secundario [8] |
| 1045 | E7018 para unión simple; E100XX de bajo hidrógeno para resistencia cercana al metal base | Secundario / verificado [9] |
| 4140 | E7018 para unión simple; E10018-D2 o E11018M para resistencia | Secundario [10] |
| 304/304L | E308L / ER308L | Secundario |
| 316/316L | E316L / ER316L | Secundario |
| 6061-T6 | ER5356 (más resistente y dúctil) o ER4043 (menos sensible a fisuración) | Secundario |
| 5083 | ER5183 o ER5356. No usar ER4043 | Secundario |
| Fundición gris | ENiFe-CI (más resistente) o ENi-CI (más mecanizable) | Verificado [14] |

### 2.4 Parámetros eléctricos, SMAW

| Electrodo | 2.4-2.5 mm | 3.2 mm | 4.0 mm | Corriente | Fuente |
|---|---|---|---|---|---|
| E6010 | 50-75 A | 75-125 A | sin dato | DC+ | Lincoln Fleetweld 5P [17] |
| E6013 | 70-90 A | 90-125 A | 140-190 A | AC / DC− | Lincoln Omnia 46 [18] |
| E7018 | 80-110 A | 110-140 A | 140-200 A | AC / DC+ | ESAB 7018-1 Prime [16] |
| E308L-17 | 50-90 A, 31 V | 70-130 A, 31 V | 90-180 A, 32 V | AC / DC+ | ESAB OK 61.30 [19] |
| E316L-17 | 45-90 A, 29 V | 60-125 A, 30 V | 70-190 A, 32 V | AC / DC+ | ESAB OK 63.30 [20] |
| ENi-CI | 55-110 A, 21 V | 80-140 A, 20 V | 100-190 A, 19 V | AC / DC± | ESAB OK 92.18 [14] |
| ENiFe-CI | 60-100 A, 22 V | 80-150 A, 23 V | 100-200 A, 23 V | AC / DC+ | ESAB OK NiFe-CI [21] |

Voltaje de arco de los aceros al carbono para 3.2 mm, con ±2 V en otros diámetros (guía UFGS del Cuerpo de Ingenieros de EE. UU. [22], verificado): E6010 28-32 V, E6013 22-26 V, E7018 25-28 V. ESAB publica para E7018 un valor nominal menor: 22.6 V (2.4 y 3.2 mm) y 23.2 V (4.0 mm) [16].

Los rangos varían entre fabricantes: Lincoln Conarc 49C da 80-130 A para E7018 de 3.2 mm. **Siempre prevalece la ficha del electrodo que se va a usar.**

### 2.5 Parámetros eléctricos, GMAW

ER70S-6, DC+, Lincoln SuperArc L-56 [23] (verificado):

| Alambre | Transferencia | Gas | Voltaje | Corriente |
|---|---|---|---|---|
| 0.8 mm | Cortocircuito | CO2 | 17-22 V | 35-130 A |
| 0.9 mm | Cortocircuito | CO2 | 18-22 V | 80-175 A |
| 0.9 mm | Spray | 90/10 Ar/CO2 | 23-30 V | 195-275 A |
| 1.2 mm (0.045") | Cortocircuito | CO2 | 19-21 V | 145-200 A |
| 1.2 mm (0.045") | Spray | 90/10 Ar/CO2 | 27-30 V | 285-340 A |

Aluminio, argón puro, DC+, valores típicos Hobart [24] (verificado):

| Alambre | Espesor | 4xxx | 5xxx |
|---|---|---|---|
| 0.9 mm | 1.6 mm | 90 A, 23 V | 100 A, 21 V |
| 0.9 mm | 3.2 mm | 130 A, 24 V | 140 A, 22 V |
| 0.9 mm | 6.4 mm | 170 A, 25 V | 180 A, 23 V |
| 1.2 mm | 2.4 mm | 110 A, 25 V | 120 A, 24 V |
| 1.2 mm | 3.2 mm | 150 A, 26 V | 160 A, 25 V |
| 1.2 mm | 6.4 mm | 190 A, 26 V | 220 A, 25 V |
| 1.2 mm | 9.5 mm | 220 A, 27 V | 230 A, 25 V |
| 1.6 mm | 6.4 mm | 200 A, 26 V | 210 A, 24 V |
| 1.6 mm | 9.5 mm | 230 A, 27 V | 240 A, 25 V |
| 1.6 mm | 12.7 mm | 260 A, 28 V | 270 A, 26 V |
| 1.6 mm | 19.1 mm | 280 A, 29 V | 290 A, 27 V |
| 1.6 mm | 25.4 mm | 300 A, 30 V | 310 A, 28 V |

**Sin dato verificado:** E11018M, E10018M, E10018-D2, E100XX, ER308L y ER316L en GMAW. El asistente lo declara y remite a la ficha del fabricante.

### 2.6 Preparación y manejo

- Limpiar al menos 50 mm a cada lado de la junta: óxido suelto, humedad, aceite y pintura (secundario [25]).
- No usar solventes clorados: la radiación del arco los descompone en fosgeno (secundario [26]). Alternativas aprobadas: acetona, alcoholes, MEK (verificado [27]).
- E7018 en horno a 120-150 °C una vez abierta la lata; reacondicionar a 340-400 °C durante 1 h (Lincoln [28], verificado). Hobart indica 302 °C: seguir al fabricante.
- E6010 y E6011 no se reacondicionan (verificado [28]).
- El galvanizado genera humos de óxido de zinc: retirarlo de la zona y usar extracción localizada (secundario).
- Diámetro de electrodo: 2.4 mm bajo 3.2 mm de espesor; 3.2 mm entre 3.2 y 6.4 mm; 4.0 mm por encima (secundario [29]).
- Cepillo exclusivo de inoxidable para inoxidable y aluminio; retirar la capa de óxido del aluminio (práctica general).

## 3. Terminología de ensayos no destructivos

- **Indicación**: respuesta o evidencia de un ensayo. **Discontinuidad**: interrupción de la estructura del material. **Defecto**: discontinuidad que incumple un criterio de aceptación [30]. Por eso la salida directa del modelo se presenta como indicación o discontinuidad, nunca como defecto.
- **"Discontinuidad Morfológica"** no aparece como término normalizado en las fuentes consultadas. Se adopta por requerimiento del proyecto para la clase `Bad Welding`.

Referencias numéricas leídas en ISO 5817:2023, que usa la numeración de ISO 6520-1 [31]. Los términos en español son de uso general:

| Clase del modelo | Término en pantalla | ISO 6520-1 |
|---|---|---|
| Bad Welding | Discontinuidad morfológica | sin código |
| Crack | Fisura | 100 |
| Excess Reinforcement | Exceso de metal de soldadura | 502 |
| Good Welding | Cordón localizado | no aplica |
| Porosity | Porosidad | 2011 / 2012 |
| Spatters | Salpicaduras | 602 |
| Undercut | Mordedura | 5011 / 5012 |

`Good Welding` solo localiza el cordón: no es evidencia de aceptación y no alimenta ningún veredicto ni resumen. La ausencia de defectos se deduce de la ausencia de detecciones de defecto, y la decisión final es del inspector.

Las clases de GC10-DET son defectos de chapa laminada y no tienen código ISO 6520-1.

## 4. Interfaz

- Base gris apagada y color saturado reservado a estados anormales (criterio HMI de alto desempeño, ISA-101; secundario).
- Contraste mínimo 4.5:1 en texto [32] y estado nunca comunicado solo por color [33] (verificado).

## Fuentes

1. [GC10-DET, Sensors 2020](https://www.mdpi.com/1424-8220/20/6/1562/htm)
2. [Corrosion detection: computer vision vs. deep learning](https://www.slideshare.net/slideshow/corrosion-detection-using-ai-a-comparison-of-standard-computer-vision-techniques-and-deep-learning-model-89069376/89069376)
3. [Buoy rust detection](https://pmc.ncbi.nlm.nih.gov/articles/PMC10648957/)
4. [Scheinost y Schwertmann 1999](https://literature.wolkersdorfer.info/literature/Color%20Identification%20of%20Iron%20Oxides%20and%20Hydroxysulfates%20Use%20and%20Limitation.pdf)
5. [Chen, Yang y Chang](https://koreascience.kr/article/CFKO200924849375739.pdf)
6. [Kampel, Hanbury et al.](https://elcvia.cvc.uab.cat/article/download/v6-n3-kampel-hanbury-blauensteiner-et-al/141/210)
7. [UFC 3-320-01A](https://buildingcriteria1.tpub.com/ufc_3_320_01a/ufc_3_320_01a0022.htm)
8. [The Fabricator: A514](https://www.thefabricator.com/article/arcwelding/welding-astm-a514-or-a514m-05-steelr)
9. [Kobelco: aceros de medio y alto carbono](https://www.kobelco-welding.jp/education-center/medium/medium03.html)
10. [The Fabricator: aceros tratables térmicamente](https://www.thefabricator.com/thewelder/article/consumables/consumables-corner-welding-heat-treatable-steels)
11. [TWI: inoxidables austeníticos](https://www.twi-global.com/technical-knowledge/job-knowledge/welding-of-austenitic-stainless-steel-103)
12. [Hobart: precalentamiento de aluminio](https://hobartbrothers.com/resources/technical-guides/aluminum-welding-guide/weld-preparation-treatments-preheating-and-interpass-temperatures)
13. [TWI: fundición gris con MMA](https://www.twi-global.com/technical-knowledge/faqs/faq-how-do-you-weld-grey-cast-iron-using-a-mma-smaw-process)
14. ESAB OK 92.18, ficha técnica (sin URL conservada)
15. [TWI: fisuración por hidrógeno](https://www.twi-global.com/technical-knowledge/faqs/faq-what-precautions-do-i-need-to-take-to-avoid-hydrogen-cracking-when-welding-c-mn-steels)
16. [ESAB 7018-1 Prime](https://cdn.shopify.com/s/files/1/0252/1176/4789/files/13901-en_US-FactSheet_Main-01.pdf)
17. [Lincoln SVM 113-A](https://caraudio.manualsonline.com/manuals/mfg/lincoln_electric/svm_113a.html?p=24)
18. [Lincoln Electric Europa, Omnia 46](https://www.lincolnelectric.eu)
19. ESAB OK 61.30, `josefgases.com/product_ref//spec-sheets/6130162030.pdf`
20. ESAB OK 63.30, `josefgases.com/product_ref//spec-sheets/6330323020.pdf`
21. [ESAB OK NiFe-CI](https://esab.com/lt/eur_en/products-solutions/product/filler-metals/other/repair-and-maintenance/ok-nife-ci)
22. [UFGS 05090A, p. 11](https://ufgscriteriadocreport.tpub.com/05090A/05090A0011.htm)
23. [Lincoln SuperArc L-56](https://images.homedepot-static.com/catalog/pdfImages/f9/f9a8ed4f-1ef8-47f9-829d-857a61791e1b.pdf)
24. [Hobart Maxal 4043](https://cdn.shopify.com/s/files/1/0252/1176/4789/files/Hobart4043-specs.pdf)
25. [Guía de estudio CWI, cláusula 7](https://open-exam-prep.com/study-guides/aws-cwi-endorsement-d1-1/fabrication-workmanship-clause7/base-metal-prep-fitup)
26. [WAC 296-24-71521](https://lawfilesext.leg.wa.gov/Law/WAC/WAC%20296%20%20TITLE/WAC%20296%20-%2024%20%20CHAPTER/WAC%20296%20-%2024%20-71521.htm)
27. [LANL, procedimiento D1.1](https://engstandards.lanl.gov/esm/welding/vol2/WFP%202-04%20Procedure-R1.pdf)
28. [Lincoln MC22-140](https://ch-delivery.lincolnelectric.com/api/public/content/c9885a12d37149b985327956ca3c9e97)
29. [Weldguru](https://weldguru.com/welding-rod-sizes/)
30. [INA Costa Rica, Defectología](https://www.inavirtual.ed.cr/pluginfile.php/2859444/mod_resource/content/1/RD20%20-%20Defectolog%C3%ADa%20de%20la%20soldadura%20%28v_asec2%29.pdf)
31. [ISO 5817:2023](https://weldcalc.ssab.com/sisStandards/ISO%205817_Ed_4_2023.pdf)
32. [WCAG 2.2, contraste](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)
33. [WCAG 2.2, uso del color](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html)
