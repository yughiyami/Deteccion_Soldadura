"""Pure parts of `scripts/evaluate_models.py`: labels, IoU matching, Wilson, summary.

The model run itself (ONNX, real images) is exercised by running the script; what
decides whether the published numbers can be trusted is tested here: a polygon
label must become the right box, a detection must match at most one ground truth,
a wrong class must count as both a false positive and a miss, and the Wilson
interval must be the textbook one.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "evaluate_models.py"


@pytest.fixture(scope="module")
def ev():
    spec = importlib.util.spec_from_file_location("evaluate_models_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve string annotations through it
    spec.loader.exec_module(module)
    return module


def box(ev, cls, x1, y1, x2, y2):
    return ev.GroundTruth(class_name=cls, bbox=(x1, y1, x2, y2))


def det(ev, cls, conf, x1, y1, x2, y2):
    return ev.Detected(class_name=cls, confidence=conf, bbox=(x1, y1, x2, y2))


# --- label parsing --------------------------------------------------------------------


def test_a_box_label_has_five_values_and_becomes_a_corner_box(ev):
    class_id, bbox = ev.parse_label_line("2 0.5 0.5 0.2 0.4")

    assert class_id == 2
    assert bbox == pytest.approx((0.4, 0.3, 0.6, 0.7))


def test_a_polygon_label_becomes_the_bounding_box_of_its_points(ev):
    class_id, bbox = ev.parse_label_line("1 0.2 0.3 0.6 0.1 0.5 0.8 0.1 0.6")

    assert class_id == 1
    assert bbox == pytest.approx((0.1, 0.1, 0.6, 0.8))


def test_a_polygon_with_the_minimum_three_points_is_accepted(ev):
    class_id, bbox = ev.parse_label_line("0 0.1 0.1 0.5 0.1 0.3 0.4")

    assert bbox == pytest.approx((0.1, 0.1, 0.5, 0.4))


@pytest.mark.parametrize(
    "line",
    [
        "1 0.2 0.3 0.4",  # too few values
        "1 0.2 0.3 0.4 0.5 0.6 0.7 0.8",  # polygon with an odd number of coordinates
        "a 0.2 0.3 0.4 0.5",  # class is not an integer
        "1 x 0.3 0.4 0.5",  # coordinate is not a number
        "-1 0.5 0.5 0.2 0.2",  # negative class
        "1 0.5 0.5 0.0 0.2",  # zero-width box
    ],
)
def test_malformed_label_lines_are_rejected_not_guessed(ev, line):
    with pytest.raises(ValueError):
        ev.parse_label_line(line)


def test_a_float_formatted_class_id_is_accepted(ev):
    assert ev.parse_label_line("3.0 0.5 0.5 0.2 0.2")[0] == 3


def test_ground_truth_is_read_in_pixels_and_clipped_to_the_image(ev, tmp_path):
    path = tmp_path / "a.txt"
    path.write_text("0 0.5 0.5 0.5 0.5\n\n1 0.1 0.1 0.9 0.1 0.5 0.9\n", encoding="utf-8")

    boxes = ev.read_ground_truth(path, ["Crack", "Pore"], width=200, height=100)

    assert [b.class_name for b in boxes] == ["Crack", "Pore"]
    assert boxes[0].bbox == pytest.approx((50, 25, 150, 75))
    assert boxes[1].bbox == pytest.approx((20, 10, 180, 90))


def test_a_missing_label_file_means_no_objects(ev, tmp_path):
    assert ev.read_ground_truth(tmp_path / "absent.txt", ["Crack"], 100, 100) == []


def test_a_class_id_outside_the_names_is_an_error_not_a_silent_skip(ev, tmp_path):
    path = tmp_path / "a.txt"
    path.write_text("5 0.5 0.5 0.2 0.2\n", encoding="utf-8")

    with pytest.raises(ValueError, match="class id 5"):
        ev.read_ground_truth(path, ["Crack"], 100, 100)


# --- IoU ----------------------------------------------------------------------------------


def test_iou_of_identical_boxes_is_one_and_of_disjoint_boxes_zero(ev):
    assert ev.iou((0, 0, 10, 10), (0, 0, 10, 10)) == pytest.approx(1.0)
    assert ev.iou((0, 0, 10, 10), (20, 20, 30, 30)) == 0.0


def test_iou_of_half_overlapping_boxes(ev):
    # intersection 50, union 150
    assert ev.iou((0, 0, 10, 10), (5, 0, 15, 10)) == pytest.approx(1 / 3)


def test_iou_of_a_degenerate_box_is_zero_not_a_division_error(ev):
    assert ev.iou((5, 5, 5, 5), (5, 5, 5, 5)) == 0.0


# --- matching -------------------------------------------------------------------------------


def counts(result, name):
    return result[name].tp, result[name].fp, result[name].fn


def test_a_detection_on_its_object_is_a_true_positive(ev):
    result = ev.match_image(
        [box(ev, "Crack", 0, 0, 10, 10)], [det(ev, "Crack", 0.9, 0, 0, 10, 10)]
    )

    assert counts(result, "Crack") == (1, 0, 0)


def test_a_detection_with_nothing_under_it_is_a_false_positive_and_an_object_alone_is_a_miss(ev):
    result = ev.match_image(
        [box(ev, "Crack", 0, 0, 10, 10)], [det(ev, "Crack", 0.9, 50, 50, 60, 60)]
    )

    assert counts(result, "Crack") == (0, 1, 1)


def test_a_wrong_class_counts_as_a_false_positive_of_its_class_and_a_miss_of_the_true_one(ev):
    result = ev.match_image(
        [box(ev, "Crack", 0, 0, 10, 10)], [det(ev, "Porosity", 0.9, 0, 0, 10, 10)]
    )

    assert counts(result, "Crack") == (0, 0, 1)
    assert counts(result, "Porosity") == (0, 1, 0)


def test_two_detections_on_one_object_give_one_true_positive_and_one_false_positive(ev):
    result = ev.match_image(
        [box(ev, "Crack", 0, 0, 10, 10)],
        [det(ev, "Crack", 0.9, 0, 0, 10, 10), det(ev, "Crack", 0.6, 1, 1, 10, 10)],
    )

    assert counts(result, "Crack") == (1, 1, 0)


def test_the_most_confident_detection_claims_the_object(ev):
    low_first = [det(ev, "Crack", 0.4, 0, 0, 10, 10), det(ev, "Crack", 0.9, 0, 0, 10, 9)]
    result = ev.match_image([box(ev, "Crack", 0, 0, 10, 10)], low_first)

    assert counts(result, "Crack") == (1, 1, 0)
    assert result["Crack"].matched_confidences == [0.9]


def test_an_iou_just_below_the_threshold_does_not_match_and_at_it_does(ev):
    ground = [box(ev, "Crack", 0, 0, 10, 10)]
    # IoU exactly 0.5: intersection 5x10 = 50 over union 100 + 100 - 50 = 150? use 2/3 split
    just_at = [det(ev, "Crack", 0.9, 0, 0, 10, 5)]  # inter 50, union 100 -> 0.5
    below = [det(ev, "Crack", 0.9, 0, 0, 10, 4.9)]

    assert counts(ev.match_image(ground, just_at, iou_threshold=0.5), "Crack") == (1, 0, 0)
    assert counts(ev.match_image(ground, below, iou_threshold=0.5), "Crack") == (0, 1, 1)


def test_class_names_are_compared_ignoring_case_and_padding(ev):
    result = ev.match_image(
        [box(ev, "Good Welding", 0, 0, 10, 10)], [det(ev, " good welding ", 0.9, 0, 0, 10, 10)]
    )

    assert sum(c.tp for c in result.values()) == 1


def test_an_image_without_objects_or_detections_counts_nothing(ev):
    assert ev.match_image([], []) == {}


# --- Wilson interval ----------------------------------------------------------------------------


def test_wilson_matches_the_textbook_values(ev):
    low, high = ev.wilson_interval(8, 10)
    assert (low, high) == pytest.approx((0.4902, 0.9433), abs=1e-3)

    low, high = ev.wilson_interval(0, 10)
    assert low == 0.0 and high == pytest.approx(0.2775, abs=1e-3)

    low, high = ev.wilson_interval(10, 10)
    assert low == pytest.approx(0.7225, abs=1e-3) and high == 1.0


def test_wilson_without_trials_is_undefined(ev):
    assert ev.wilson_interval(0, 0) is None


def test_wilson_rejects_impossible_counts(ev):
    with pytest.raises(ValueError):
        ev.wilson_interval(5, 4)
    with pytest.raises(ValueError):
        ev.wilson_interval(-1, 4)


def test_a_small_sample_gives_a_wide_interval(ev):
    small = ev.wilson_interval(3, 5)
    large = ev.wilson_interval(300, 500)

    assert (small[1] - small[0]) > 3 * (large[1] - large[0])


# --- summary ---------------------------------------------------------------------------------------------


def test_precision_and_recall_come_with_their_wilson_intervals(ev):
    stats = {"Crack": ev.ClassCounts(tp=8, fp=2, fn=4)}

    [row] = ev.summarize(stats, localisation_classes=())["classes"]

    assert row["class"] == "Crack"
    assert row["support"] == 12
    assert row["precision"] == pytest.approx(0.8)
    assert row["recall"] == pytest.approx(8 / 12)
    assert row["precision_ci"] == pytest.approx(ev.wilson_interval(8, 10))
    assert row["recall_ci"] == pytest.approx(ev.wilson_interval(8, 12))


def test_a_class_with_no_detections_has_no_precision_but_a_recall_of_zero(ev):
    [row] = ev.summarize({"Crack": ev.ClassCounts(tp=0, fp=0, fn=3)}, ())["classes"]

    assert row["precision"] is None and row["precision_ci"] is None
    assert row["recall"] == 0.0


def test_a_class_with_no_objects_has_no_recall(ev):
    [row] = ev.summarize({"Crack": ev.ClassCounts(tp=0, fp=4, fn=0)}, ())["classes"]

    assert row["recall"] is None and row["recall_ci"] is None
    assert row["precision"] == 0.0


def test_micro_sums_the_counts_and_macro_averages_the_classes(ev):
    stats = {
        "A": ev.ClassCounts(tp=9, fp=1, fn=1),
        "B": ev.ClassCounts(tp=1, fp=3, fn=3),
    }

    summary = ev.summarize(stats, ())

    micro = summary["micro"]
    assert micro["precision"] == pytest.approx(10 / 14)
    assert micro["recall"] == pytest.approx(10 / 14)
    macro = summary["macro"]
    assert macro["precision"] == pytest.approx((0.9 + 0.25) / 2)
    assert macro["recall"] == pytest.approx((0.9 + 0.25) / 2)


def test_the_localisation_class_is_left_out_of_the_defect_summary_only(ev):
    stats = {
        "Crack": ev.ClassCounts(tp=1, fp=1, fn=1),
        "Good Welding": ev.ClassCounts(tp=50, fp=0, fn=0),
    }

    summary = ev.summarize(stats, localisation_classes=("good welding",))

    assert summary["micro"]["precision"] == pytest.approx(51 / 52)
    assert summary["micro_defects"]["precision"] == pytest.approx(0.5)
    assert {row["class"] for row in summary["classes"]} == {"Crack", "Good Welding"}


def test_classes_are_listed_in_name_order_so_runs_diff_cleanly(ev):
    stats = {"B": ev.ClassCounts(tp=1), "A": ev.ClassCounts(tp=1)}

    assert [r["class"] for r in ev.summarize(stats, ())["classes"]] == ["A", "B"]


def test_the_markdown_table_shows_intervals_and_the_counts(ev):
    summary = ev.summarize({"Crack": ev.ClassCounts(tp=8, fp=2, fn=4)}, ())

    text = ev.format_markdown(summary, title="weld")

    assert "| Crack |" in text
    assert "0.800 [" in text  # precision with its interval
    assert "| 8 | 2 | 4 |" in text
    assert "Wilson" in text


# --- dataset layout ---------------------------------------------------------------------------------------------


def test_a_split_directory_with_images_and_labels_is_resolved(ev, tmp_path):
    (tmp_path / "images").mkdir()
    (tmp_path / "labels").mkdir()

    images, labels = ev.resolve_split(tmp_path)

    assert images == tmp_path / "images" and labels == tmp_path / "labels"


def test_an_images_directory_finds_its_sibling_labels_directory(ev, tmp_path):
    (tmp_path / "images" / "val").mkdir(parents=True)
    (tmp_path / "labels" / "val").mkdir(parents=True)

    images, labels = ev.resolve_split(tmp_path / "images" / "val")

    assert images == tmp_path / "images" / "val"
    assert labels == tmp_path / "labels" / "val"


def test_a_split_without_labels_is_an_error(ev, tmp_path):
    (tmp_path / "images" / "val").mkdir(parents=True)

    with pytest.raises(FileNotFoundError):
        ev.resolve_split(tmp_path / "images" / "val")


def test_class_names_are_read_from_a_list_or_a_mapping(ev, tmp_path):
    as_list = tmp_path / "list.yaml"
    as_list.write_text("names:\n- Crack\n- Pore\nnc: 2\n", encoding="utf-8")
    as_map = tmp_path / "map.yaml"
    as_map.write_text("names:\n  0: Punching\n  1: Weld_line\n", encoding="utf-8")

    assert ev.read_class_names(as_list) == ["Crack", "Pore"]
    assert ev.read_class_names(as_map) == ["Punching", "Weld_line"]


def test_a_mapping_with_gaps_in_the_ids_is_rejected(ev, tmp_path):
    path = tmp_path / "gap.yaml"
    path.write_text("names:\n  0: A\n  2: C\n", encoding="utf-8")

    with pytest.raises(ValueError):
        ev.read_class_names(path)


def test_data_yaml_is_looked_up_next_to_the_split_and_one_level_above(ev, tmp_path):
    split = tmp_path / "test"
    (split / "images").mkdir(parents=True)
    (tmp_path / "data.yaml").write_text("names: [A]\n", encoding="utf-8")

    assert ev.find_data_yaml(split) == tmp_path / "data.yaml"


def test_data_yaml_is_found_two_levels_above_for_the_images_val_layout(ev, tmp_path):
    split = tmp_path / "images" / "val"
    split.mkdir(parents=True)
    (tmp_path / "data.yaml").write_text("names: [A]\n", encoding="utf-8")

    assert ev.find_data_yaml(split) == tmp_path / "data.yaml"


def test_a_missing_data_yaml_is_an_error(ev, tmp_path):
    with pytest.raises(FileNotFoundError):
        ev.find_data_yaml(tmp_path)
