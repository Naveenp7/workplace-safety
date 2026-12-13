"""Unit tests for the vision logic (no model weights needed)."""
from __future__ import annotations

import numpy as np
import pytest

from app.vision.detector import normalize_ppe_label
from app.vision.pose import PoseAnalyzer, classify
from app.vision.ppe import PPEAnalyzer, head_region, torso_region
from app.vision.tracker import Tracker
from app.vision.types import ObjectDet, PersonDet, PPEDet
from app.vision.zones import ObstacleMonitor, ZoneShape

from tests.backend.helpers import lying_person, standing_person


@pytest.mark.parametrize("label,kind", [
    ("Hard_hat", "helmet"), ("Hardhat", "helmet"), ("helmet", "helmet"), ("NO-Hardhat", "no_helmet"),
    ("No-Helmet", "no_helmet"), ("no_helmet", "no_helmet"), ("Safety Vest", "vest"), ("Vest", "vest"),
    ("NO-Safety Vest", "no_vest"), ("No-Vest", "no_vest"), ("Worker", "person"), ("Person", "person"),
    ("Glove", None), ("Mask", None), ("NO-Mask", None),
])
def test_label_mapping(label, kind):
    assert normalize_ppe_label(label) == kind


def _run(frames, analyzer, tracker, persons_fn, ppe_fn):
    tracks = []
    for i in range(frames):
        persons = persons_fn(i)
        tracks, _ = tracker.update(persons, now=i * 0.1)
        analyzer.observe(tracks, ppe_fn(i, tracks), 720, 70)
    return tracks


def test_helmet_and_vest_worn_is_compliant():
    p = standing_person(600, 150)
    helmet = PPEDet("helmet", np.array([570, 135, 630, 190], np.float32), 0.8)
    vest = PPEDet("vest", np.array([555, 245, 645, 420], np.float32), 0.75)
    tracks = _run(6, PPEAnalyzer(), Tracker(), lambda i: [p], lambda i, t: [helmet, vest])
    assert PPEAnalyzer.status(tracks[0], ["helmet", "vest"]) == ("compliant", [])


def test_no_ppe_becomes_violation_after_a_few_frames():
    p = standing_person(600, 150)
    an, tr = PPEAnalyzer(), Tracker()
    tracks = _run(1, an, tr, lambda i: [p], lambda i, t: [])
    assert PPEAnalyzer.status(tracks[0], ["helmet", "vest"])[0] == "verifying"  # never alarms on the first frame
    tracks = _run(6, an, tr, lambda i: [p], lambda i, t: [])
    assert PPEAnalyzer.status(tracks[0], ["helmet", "vest"]) == ("violation", ["helmet", "vest"])


def test_helmet_carried_at_waist_does_not_count():
    p = standing_person(600, 150)
    held = PPEDet("helmet", np.array([640, 390, 700, 440], np.float32), 0.9)  # in hand near the hip
    vest = PPEDet("vest", np.array([555, 245, 645, 420], np.float32), 0.75)
    tracks = _run(6, PPEAnalyzer(), Tracker(), lambda i: [p], lambda i, t: [held, vest])
    assert PPEAnalyzer.status(tracks[0], ["helmet", "vest"]) == ("helmet_missing", ["helmet"])


def test_vest_on_floor_does_not_count():
    p = standing_person(600, 150)
    helmet = PPEDet("helmet", np.array([570, 135, 630, 190], np.float32), 0.8)
    floor_vest = PPEDet("vest", np.array([560, 590, 660, 650], np.float32), 0.8)
    tracks = _run(6, PPEAnalyzer(), Tracker(), lambda i: [p], lambda i, t: [helmet, floor_vest])
    assert PPEAnalyzer.status(tracks[0], ["helmet", "vest"]) == ("vest_missing", ["vest"])


def test_one_helmet_is_not_shared_by_two_overlapping_workers():
    a, b = standing_person(600, 150), standing_person(660, 160)
    helmet = PPEDet("helmet", np.array([570, 135, 630, 190], np.float32), 0.85)  # on worker A's head
    tracks = _run(6, PPEAnalyzer(), Tracker(), lambda i: [a, b], lambda i, t: [helmet])
    status = {round(float(t.bbox[0])): PPEAnalyzer.status(t, ["helmet"])[0] for t in tracks}
    assert sorted(status.values()) == ["compliant", "helmet_missing"]


def test_no_helmet_detection_is_negative_evidence():
    p = standing_person(600, 150)
    neg = PPEDet("no_helmet", np.array([575, 140, 625, 195], np.float32), 0.8)
    tracks = _run(4, PPEAnalyzer(), Tracker(), lambda i: [p], lambda i, t: [neg])
    assert PPEAnalyzer.status(tracks[0], ["helmet"]) == ("helmet_missing", ["helmet"])


def test_short_flicker_does_not_flip_state():
    p = standing_person(600, 150)
    helmet = PPEDet("helmet", np.array([570, 135, 630, 190], np.float32), 0.8)
    an, tr = PPEAnalyzer(), Tracker()
    tracks = _run(8, an, tr, lambda i: [p], lambda i, t: [helmet])
    tracks = _run(1, an, tr, lambda i: [p], lambda i, t: [])  # one missed detection
    assert tracks[0].state["ppe"]["helmet"]["worn"] is True


def test_regions_follow_keypoints():
    p = standing_person(600, 150)
    hr, tr = head_region(p, 720), torso_region(p, 720)
    assert hr[1] < 150 < hr[3] < 260          # head box covers the top of the person
    assert tr[1] < 260 and 400 < tr[3] < 470   # torso spans shoulders to hips


def test_tracker_keeps_ids_while_moving():
    tr = Tracker()
    ids = set()
    for i in range(20):
        tracks, _ = tr.update([standing_person(400 + i * 8, 150)], now=i * 0.1)
        ids |= {t.id for t in tracks}
    assert len(ids) == 1


def test_fall_detected_after_upright_then_lying():
    tr, pose = Tracker(), PoseAnalyzer()
    result = {}
    for i in range(30):
        person = standing_person(600, 150) if i < 15 else lying_person(600, 560)
        tracks, _ = tr.update([person], now=i * 0.1)
        for t in tracks:
            result = pose.update(t, now=i * 0.1)
    assert result["posture"] == "lying"
    assert result["fallen"] is True


def test_standing_person_is_not_a_fall():
    tr, pose = Tracker(), PoseAnalyzer()
    for i in range(30):
        tracks, _ = tr.update([standing_person(600, 150)], now=i * 0.1)
        res = pose.update(tracks[0], now=i * 0.1)
    assert classify(tracks[0]) == "standing" and res["fallen"] is False


def test_obstacle_alerts_only_after_persistence():
    zone = ZoneShape(1, "Walkway", "walkway", "#fff", 0.3, 2.0, [], [],
                     [{"x": 0.0, "y": 0.5}, {"x": 1.0, "y": 0.5}, {"x": 1.0, "y": 1.0}, {"x": 0.0, "y": 1.0}])
    zone.scale(1280, 720)
    mon = ObstacleMonitor()
    box = ObjectDet("suitcase", np.array([300, 500, 400, 600], np.float32), 0.8)
    assert mon.update([box], [zone], now=0.0, ran=True) == []
    assert mon.update([box], [zone], now=1.0, ran=True) == []
    assert len(mon.update([box], [zone], now=2.5, ran=True)) == 1
    outside = ObjectDet("chair", np.array([300, 50, 400, 150], np.float32), 0.8)
    assert all(t.label != "chair" for t in mon.update([outside], [zone], now=5.0, ran=True))


def test_snapshot_labels_are_legible():
    """Regression: the text stroke used to be the text height (~10px), turning labels into white blobs."""
    from app.vision.annotate import _label

    img = np.zeros((720, 1280, 3), np.uint8)
    _label(img, "Worker #2 | HELMET MISSING", 100, 100, (11, 158, 245))
    bg = np.all(img == (11, 158, 245), axis=-1)
    ys, xs = np.nonzero(bg)
    badge = bg[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    ink = 1 - badge.mean()
    assert 0.03 < ink < 0.35, f"text covers {ink:.0%} of the badge"
