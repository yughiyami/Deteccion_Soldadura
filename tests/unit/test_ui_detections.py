"""Detection presentation: rows, KPIs, locations, boxes drawn with Pillow."""

from __future__ import annotations

import io

import pytest
from PIL import Image

from ui import detections as d

pytestmark = pytest.mark.unit


def det(name, conf=0.9, bbox=(10.0, 10.0, 60.0, 40.0), analysis=None):
    item = {"class_id": 0, "class_name": name, "confidence": conf, "bbox": list(bbox)}
    if analysis is not None:
        item["color_analysis"] = analysis
    return item


def payload(*detections, backend="onnx", width=200, height=100):
    return {
        "model": "weld", "backend": backend, "image_width": width,
        "image_height": height, "detections": list(detections),
    }


# --- summary ---------------------------------------------------------------------


def test_summary_counts_indications_and_excludes_a_clean_bead():
    summary = d.summarize(payload(det("Crack", 0.8), det("Good Welding", 0.95)))

    assert summary.indications == 1
    assert summary.detections == 2
    assert summary.max_confidence == pytest.approx(0.8)  # the clean bead is not an indication
    assert summary.engine == "ONNX Runtime"


def test_summary_of_a_located_bead_has_no_indications_and_no_maximum():
    summary = d.summarize(payload(det("Good Welding", 0.95)))

    assert summary.indications == 0
    assert summary.max_confidence is None
    assert summary.weld_located is True


def test_a_weld_localisation_never_counts_as_a_defect_or_as_evidence_of_acceptance():
    summary = d.summarize(payload(det("Good Welding", 0.99), det("Crack", 0.4)))

    assert summary.weld_located is True
    assert summary.indications == 1
    assert summary.max_confidence == pytest.approx(0.4)


def test_summary_without_a_weld_localisation():
    assert d.summarize(payload(det("Crack", 0.8))).weld_located is False
    assert d.summarize(payload()).weld_located is False


def test_the_weld_localisation_box_is_never_drawn_in_the_ok_colour():
    from ui import theme

    assert d.box_colour("Good Welding") != theme.OK
    assert d.box_colour("Good Weld") != theme.OK
    assert d.box_colour("Crack") != theme.OK


def test_summary_of_an_empty_result():
    summary = d.summarize(payload())

    assert (summary.indications, summary.detections, summary.max_confidence) == (0, 0, None)


def test_unknown_classes_count_as_indications():
    assert d.summarize(payload(det("Brand_New", 0.4))).indications == 1


# --- rows -------------------------------------------------------------------------


def test_rows_expose_term_class_iso_confidence_and_location():
    rows = d.build_rows(payload(det("Porosity", 0.876, (10, 10, 50, 30)), width=200, height=100))

    assert rows == [
        {
            "#": 1,
            "Indicación": "Porosidad",
            "Clase del modelo": "Porosity",
            "Ref. ISO 6520-1": "2011 / 2012",
            "Confianza (%)": pytest.approx(87.6),
            "Ubicación": "Superior izquierda · x 10–50, y 10–30 px",
            "Color": "—",
        }
    ]


def test_location_label_uses_a_three_by_three_grid():
    assert d.location_label((0, 0, 20, 20), 300, 300).startswith("Superior izquierda")
    assert d.location_label((140, 140, 160, 160), 300, 300).startswith("Centro")
    assert d.location_label((280, 280, 299, 299), 300, 300).startswith("Inferior derecha")
    assert d.location_label((140, 0, 160, 20), 300, 300).startswith("Superior centro")


def test_location_label_survives_a_zero_sized_image():
    assert "x 1–2" in d.location_label((1, 1, 2, 2), 0, 0)


def test_rows_carry_the_colour_agreement_for_stain_detections():
    analysis = {"verdict": "OXIDO", "agreement": "CONTRADICHO", "cause": None,
                "caveat": "c", "metrics": {}}
    rows = d.build_rows(payload(det("Oil_spot", 0.7, analysis=analysis)))

    assert rows[0]["Color"] == "Óxido · CONTRADICHO"
    assert rows[0]["Clase del modelo"] == "Oil_spot"  # the YOLO class stays visible


# --- colour analysis cards ---------------------------------------------------------


def test_color_cards_expose_verdict_agreement_cause_and_caveat_verbatim():
    analysis = {
        "verdict": "NO CONCLUYENTE", "agreement": "NO VERIFICADO",
        "cause": "La imagen no contiene información de color (escala de grises).",
        "caveat": "Evidencia de color únicamente.", "pattern": None,
        "metrics": {"rust_fraction": 0.12, "delta_l": -3.4, "valid_pixels": 800,
                    "reference_available": False, "delta_chroma": None},
    }
    cards = d.color_cards(payload(det("Water_spot", 0.5, analysis=analysis)))

    assert len(cards) == 1
    card = cards[0]
    assert card.verdict == "No concluyente"
    assert card.agreement == "NO VERIFICADO"
    assert card.cause == analysis["cause"] and card.caveat == analysis["caveat"]
    assert card.yolo_class == "Water_spot"
    labels = dict(card.metrics)
    assert "Fracción de óxido" in labels and labels["Fracción de óxido"] == "12.0 %"
    assert labels["Píxeles válidos"] == "800"
    assert "Referencia local del acero" in labels
    assert "Δ croma" not in labels  # null metrics are not rendered as zero


def test_color_cards_skip_detections_without_analysis():
    assert d.color_cards(payload(det("Crack"))) == []


def test_a_contradicted_card_is_flagged_prominent():
    analysis = {"verdict": "OXIDO", "agreement": "CONTRADICHO", "metrics": {}}
    card = d.color_cards(payload(det("Oil_spot", analysis=analysis)))[0]

    assert card.prominent is True
    ok = {"verdict": "ACEITE", "agreement": "CONSISTENTE", "metrics": {}}
    assert d.color_cards(payload(det("Oil_spot", analysis=ok)))[0].prominent is False


# --- contaminant suggestion --------------------------------------------------------


def stain(verdict):
    return det("Water_spot", analysis={"verdict": verdict, "agreement": "RECLASIFICADO", "metrics": {}})


def test_suggestion_follows_a_single_conclusive_verdict():
    assert d.suggest_contaminant(payload(stain("OXIDO"))) == "OXIDO"
    assert d.suggest_contaminant(payload(stain("ACEITE"), stain("ACEITE"))) == "ACEITE"


def test_suggestion_is_none_when_inconclusive_mixed_or_absent():
    assert d.suggest_contaminant(payload(stain("NO CONCLUYENTE"))) is None
    assert d.suggest_contaminant(payload(stain("OXIDO"), stain("ACEITE"))) is None
    assert d.suggest_contaminant(payload(det("Crack"))) is None
    assert d.suggest_contaminant(None) is None


# --- annotated image ----------------------------------------------------------------


def png(colour, size=(320, 240)):
    buffer = io.BytesIO()
    Image.new("RGB", size, colour).save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.mark.parametrize("background", [(12, 12, 12), (245, 245, 245)])
def test_boxes_are_visible_on_dark_and_light_photos(background):
    items = payload(det("Crack", 0.9, (60, 60, 200, 180)), width=320, height=240)["detections"]
    out = d.annotate_image(png(background), items)
    base = Image.open(io.BytesIO(png(background))).convert("RGB")

    assert out.size == base.size
    changed = sum(1 for a, b in zip(out.getdata(), base.getdata()) if a != b)
    assert changed > 300
    # The outline pixels contrast with the photo on both extremes.
    assert out.getpixel((60, 120)) != base.getpixel((60, 120))


def test_label_chip_is_drawn_inside_the_image_even_for_a_box_at_the_edge():
    items = [det("Undercut", 0.5, (0, 0, 50, 40))]

    out = d.annotate_image(png((90, 90, 90)), items)

    assert out.size == (320, 240)


def test_boxes_partly_outside_the_image_do_not_raise():
    items = [det("Crack", 0.5, (-30, -30, 900, 900)), det("Crack", 0.5, (400, 400, 500, 500))]

    assert d.annotate_image(png((90, 90, 90)), items).size == (320, 240)


def test_no_detections_returns_an_unchanged_copy():
    out = d.annotate_image(png((10, 20, 30)), [])

    assert list(out.getdata()) == list(Image.open(io.BytesIO(png((10, 20, 30)))).convert("RGB").getdata())


def test_annotation_works_on_images_with_alpha_or_palette_modes():
    buffer = io.BytesIO()
    Image.new("RGBA", (100, 80), (0, 0, 0, 255)).save(buffer, format="PNG")

    out = d.annotate_image(buffer.getvalue(), [det("Crack", 0.9, (10, 10, 60, 50))])

    assert out.mode == "RGB"
