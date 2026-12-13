"""Source catalogue and confidence levels.

Every source id maps to a numbered reference of ``docs/investigacion_fase2.md``
(``[n]`` in the comments). Two pseudo-sources cover claims the document makes
without a numbered reference.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Dict, Iterable, Optional, Tuple


class Confidence(str, Enum):
    """How a datum was obtained (research document, "Cómo leer este documento")."""

    VERIFICADO = "verificado"  # read in the source document itself
    SECUNDARIO = "secundario"  # taken from a summary or third-party guide
    PRACTICA_GENERAL = "practica_general"  # trade criterion, no source consulted


_RANK = {
    Confidence.VERIFICADO: 3,
    Confidence.SECUNDARIO: 2,
    Confidence.PRACTICA_GENERAL: 1,
}


def weakest(*levels: Confidence) -> Confidence:
    """The least reliable of ``levels``: a datum is no stronger than its weakest link."""
    return min(levels, key=_RANK.__getitem__)


@dataclass(frozen=True)
class Source:
    id: str
    title: str
    url: Optional[str] = None


#: Claim made in the research document without a numbered reference.
SRC_DOC = "investigacion_fase2"
#: Trade practice with no source consulted.
SRC_PRACTICE = "practica_general"

_ALL: Tuple[Source, ...] = (
    Source(  # [7]
        "ufc_3_320_01a",
        "UFC 3-320-01A (tabla de precalentamiento AWS D1.1, edición ~1996-2000)",
        "https://buildingcriteria1.tpub.com/ufc_3_320_01a/ufc_3_320_01a0022.htm",
    ),
    Source(  # [8]
        "fabricator_a514",
        "The Fabricator: soldadura de ASTM A514",
        "https://www.thefabricator.com/article/arcwelding/welding-astm-a514-or-a514m-05-steelr",
    ),
    Source(  # [9]
        "kobelco_medium_carbon",
        "Kobelco: aceros de medio y alto carbono",
        "https://www.kobelco-welding.jp/education-center/medium/medium03.html",
    ),
    Source(  # [10]
        "fabricator_heat_treatable",
        "The Fabricator: soldadura de aceros tratables térmicamente",
        "https://www.thefabricator.com/thewelder/article/consumables/consumables-corner-welding-heat-treatable-steels",
    ),
    Source(  # [11]
        "twi_austenitic",
        "TWI: soldadura de aceros inoxidables austeníticos",
        "https://www.twi-global.com/technical-knowledge/job-knowledge/welding-of-austenitic-stainless-steel-103",
    ),
    Source(  # [12]
        "hobart_al_preheat",
        "Hobart: precalentamiento y temperatura entre pasadas del aluminio",
        "https://hobartbrothers.com/resources/technical-guides/aluminum-welding-guide/weld-preparation-treatments-preheating-and-interpass-temperatures",
    ),
    Source(  # [13]
        "twi_grey_cast_iron",
        "TWI: soldadura de fundición gris con MMA",
        "https://www.twi-global.com/technical-knowledge/faqs/faq-how-do-you-weld-grey-cast-iron-using-a-mma-smaw-process",
    ),
    Source(  # [14] no URL preserved
        "esab_ok_92_18",
        "ESAB OK 92.18 (ENi-CI), ficha técnica",
        None,
    ),
    Source(  # [15]
        "twi_hydrogen_cracking",
        "TWI: precauciones contra la fisuración por hidrógeno en aceros C-Mn",
        "https://www.twi-global.com/technical-knowledge/faqs/faq-what-precautions-do-i-need-to-take-to-avoid-hydrogen-cracking-when-welding-c-mn-steels",
    ),
    Source(  # [16]
        "esab_7018_1_prime",
        "ESAB 7018-1 Prime, ficha técnica",
        "https://cdn.shopify.com/s/files/1/0252/1176/4789/files/13901-en_US-FactSheet_Main-01.pdf",
    ),
    Source(  # [17]
        "lincoln_fleetweld_5p",
        "Lincoln Fleetweld 5P (E6010), manual SVM 113-A",
        "https://caraudio.manualsonline.com/manuals/mfg/lincoln_electric/svm_113a.html?p=24",
    ),
    Source(  # [18]
        "lincoln_omnia_46",
        "Lincoln Electric Europa: Omnia 46 (E6013)",
        "https://www.lincolnelectric.eu",
    ),
    Source(  # [19] path only, no scheme preserved
        "esab_ok_61_30",
        "ESAB OK 61.30 (E308L-17), ficha técnica (josefgases.com/product_ref//spec-sheets/6130162030.pdf)",
        None,
    ),
    Source(  # [20] path only, no scheme preserved
        "esab_ok_63_30",
        "ESAB OK 63.30 (E316L-17), ficha técnica (josefgases.com/product_ref//spec-sheets/6330323020.pdf)",
        None,
    ),
    Source(  # [21]
        "esab_ok_nife_ci",
        "ESAB OK NiFe-CI (ENiFe-CI), ficha técnica",
        "https://esab.com/lt/eur_en/products-solutions/product/filler-metals/other/repair-and-maintenance/ok-nife-ci",
    ),
    Source(  # [22]
        "ufgs_05090a",
        "UFGS 05090A, guía del Cuerpo de Ingenieros de EE. UU. (voltaje de arco SMAW)",
        "https://ufgscriteriadocreport.tpub.com/05090A/05090A0011.htm",
    ),
    Source(  # [23]
        "lincoln_superarc_l56",
        "Lincoln SuperArc L-56 (ER70S-6), ficha técnica",
        "https://images.homedepot-static.com/catalog/pdfImages/f9/f9a8ed4f-1ef8-47f9-829d-857a61791e1b.pdf",
    ),
    Source(  # [24]
        "hobart_maxal_4043",
        "Hobart Maxal 4043 (aluminio, valores típicos GMAW)",
        "https://cdn.shopify.com/s/files/1/0252/1176/4789/files/Hobart4043-specs.pdf",
    ),
    Source(  # [25]
        "cwi_clause7",
        "Guía de estudio CWI, AWS D1.1 cláusula 7: preparación del metal base",
        "https://open-exam-prep.com/study-guides/aws-cwi-endorsement-d1-1/fabrication-workmanship-clause7/base-metal-prep-fitup",
    ),
    Source(  # [26]
        "wac_296_24_71521",
        "WAC 296-24-71521 (solventes clorados y fosgeno)",
        "https://lawfilesext.leg.wa.gov/Law/WAC/WAC%20296%20%20TITLE/WAC%20296%20-%2024%20%20CHAPTER/WAC%20296%20-%2024%20-71521.htm",
    ),
    Source(  # [27]
        "lanl_d1_1_procedure",
        "LANL: procedimiento de soldadura D1.1 (solventes aprobados)",
        "https://engstandards.lanl.gov/esm/welding/vol2/WFP%202-04%20Procedure-R1.pdf",
    ),
    Source(  # [28]
        "lincoln_mc22_140",
        "Lincoln MC22-140: almacenamiento y reacondicionamiento de electrodos",
        "https://ch-delivery.lincolnelectric.com/api/public/content/c9885a12d37149b985327956ca3c9e97",
    ),
    Source(  # [29]
        "weldguru",
        "Weldguru: diámetros de electrodo",
        "https://weldguru.com/welding-rod-sizes/",
    ),
    Source(
        SRC_DOC,
        "Investigación técnica Fase 2, sección 2 (afirmación sin referencia numerada)",
        None,
    ),
    Source(
        SRC_PRACTICE,
        "Práctica general de oficio (sin fuente consultada)",
        None,
    ),
)

#: id -> Source, in citation order (used to order `Recommendation.sources`).
SOURCES: Dict[str, Source] = {source.id: source for source in _ALL}


def resolve(source_ids: Iterable[str]) -> Tuple[Source, ...]:
    """The distinct sources named in ``source_ids``, in catalogue order."""
    wanted = set(source_ids)
    unknown = wanted - set(SOURCES)
    if unknown:
        raise KeyError(f"unknown source ids: {sorted(unknown)}")
    return tuple(source for source in SOURCES.values() if source.id in wanted)


__all__ = [
    "SOURCES",
    "SRC_DOC",
    "SRC_PRACTICE",
    "Confidence",
    "Source",
    "resolve",
    "weakest",
]
