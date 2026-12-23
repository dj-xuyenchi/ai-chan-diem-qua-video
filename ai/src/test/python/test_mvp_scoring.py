import importlib.util
import hashlib
import json
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np


SCRIPT_PATH = Path(__file__).resolve().parents[4] / "mvp_scoring.py"
SPEC = importlib.util.spec_from_file_location("mvp_scoring", SCRIPT_PATH)
mvp_scoring = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mvp_scoring)


class MovementScoringTests(unittest.TestCase):
    def test_calculate_angle_uses_all_three_points(self):
        angle = mvp_scoring.calculate_angle((1, 0), (0, 0), (0, 1))

        self.assertAlmostEqual(angle, 90.0)

    def test_segment_video_detects_five_ordered_actions(self):
        times = np.arange(120, dtype=np.float64) / 4
        phase = np.repeat(np.arange(6), 20)
        features = np.column_stack(
            [
                times,
                100 + 25 * np.sin(phase + times),
                105 + 20 * np.cos(phase * 0.8 + times * 0.7),
                90 + 35 * np.sin(phase * 0.6 + times * 0.5),
                95 + 30 * np.cos(phase + times * 0.4),
            ]
        )

        result = mvp_scoring.segment_video(
            {"features": features, "duration": 30, "coverage": 1.0}
        )

        self.assertEqual(result["movementCount"], 5)
        self.assertEqual(len(result["movements"]), 5)
        self.assertTrue(
            all(
                movement["startSeconds"] < movement["endSeconds"]
                for movement in result["movements"]
            )
        )

    def test_segment_video_rejects_six_movement_assignments(self):
        features = np.column_stack(
            [np.arange(120, dtype=np.float64) / 4, np.ones((120, 4))]
        )

        with self.assertRaisesRegex(ValueError, "đúng 5 động tác"):
            mvp_scoring.segment_video(
                {"features": features, "duration": 30, "coverage": 1.0},
                movement_count=6,
            )

    def test_reference_segmentation_uses_teacher_selected_movement_count(self):
        times = np.arange(120, dtype=np.float64) / 4
        features = np.column_stack([times, np.tile([90.0, 100.0, 110.0, 120.0], (120, 1))])

        result = mvp_scoring.segment_video(
            {"features": features, "duration": 30, "coverage": 1.0},
            movement_count=5,
        )

        self.assertEqual(result["movementCount"], 5)
        self.assertEqual(len(result["movements"]), 5)

    def test_reference_analysis_preserves_teacher_confirmed_boundaries(self):
        movements = [
            {
                "movementNumber": index,
                "startSeconds": (index - 1) * 2.0,
                "endSeconds": index * 2.0,
                "durationSeconds": 2.0,
                "focus": "toàn thân",
            }
            for index in range(1, 6)
        ]
        video = {
            "features": np.zeros((20, 5)),
            "duration": 10.0,
            "coverage": 0.9,
        }
        with patch.object(mvp_scoring, "analyze_video", return_value=video):
            result = mvp_scoring.analyze_reference("sample.mp4", 5, movements)

        self.assertEqual(result["movementCount"], 5)
        self.assertEqual(result["movements"], movements)
        self.assertEqual(result["durationSeconds"], 10.0)

    def test_reference_analysis_rejects_overlapping_teacher_boundaries(self):
        movements = [
            {
                "movementNumber": index,
                "startSeconds": (index - 1) * 1.5,
                "endSeconds": index * 1.5 + 0.5,
                "durationSeconds": 2.0,
                "focus": "toàn thân",
            }
            for index in range(1, 6)
        ]
        video = {
            "features": np.zeros((20, 5)),
            "duration": 10.0,
            "coverage": 1.0,
        }
        with patch.object(mvp_scoring, "analyze_video", return_value=video):
            with self.assertRaisesRegex(ValueError, "không hợp lệ"):
                mvp_scoring.analyze_reference("sample.mp4", 5, movements)

    def test_reference_analysis_accepts_displayed_rounded_video_end(self):
        movements = [
            {
                "movementNumber": index,
                "startSeconds": (index - 1) * 2.0,
                "endSeconds": index * 2.0,
                "durationSeconds": 2.0,
                "focus": "toàn thân",
            }
            for index in range(1, 6)
        ]
        video = {
            "features": np.zeros((20, 5)),
            "duration": 9.996,
            "coverage": 1.0,
        }
        with patch.object(mvp_scoring, "analyze_video", return_value=video):
            result = mvp_scoring.analyze_reference("sample.mp4", 5, movements)

        self.assertEqual(result["durationSeconds"], 10.0)
        self.assertEqual(result["movements"][-1]["endSeconds"], 10.0)

    def test_confirmation_validates_timestamps_without_running_pose_analysis(self):
        movements = [
            {
                "movementNumber": index,
                "startSeconds": (index - 1) * 2.0,
                "endSeconds": index * 2.0,
                "durationSeconds": 2.0,
                "focus": "toàn thân",
            }
            for index in range(1, 6)
        ]
        capture = Mock()
        capture.isOpened.return_value = True
        capture.get.side_effect = [25.0, 250.0]
        with patch.object(mvp_scoring.cv2, "VideoCapture", return_value=capture):
            result = mvp_scoring.validate_reference_movements(
                "sample.mp4", 5, movements
            )

        self.assertEqual(result["movementCount"], 5)
        self.assertEqual(result["durationSeconds"], 10.0)
        capture.release.assert_called_once()

    def test_reference_movements_load_from_utf8_file(self):
        movements = [{"movementNumber": 1, "focus": "khuỷu tay và vai"}]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reference-movements.json"
            path.write_text(json.dumps(movements, ensure_ascii=False), encoding="utf-8")

            result = mvp_scoring.load_reference_movements(
                Namespace(reference_movements_file=str(path), reference_movements=None)
            )

        self.assertEqual(result, movements)

    def test_submission_uses_the_reference_movements_without_resplitting(self):
        movements = [
            {
                "movementNumber": index,
                "startSeconds": (index - 1) * 2.0,
                "endSeconds": index * 2.0,
                "durationSeconds": 2.0,
                "focus": "toàn thân",
            }
            for index in range(1, 6)
        ]
        video = {"features": np.zeros((20, 5)), "duration": 10.0, "coverage": 1.0}
        result_movement = {
            "movementNumber": 1,
            "passed": False,
            "similarityPercent": 40.0,
            "pointsAwarded": 0.0,
            "maxPoints": 2.0,
            "focus": "toàn thân",
            "explanation": "Chưa đạt",
        }
        with (
            patch.object(mvp_scoring, "analyze_video", return_value=video),
            patch.object(mvp_scoring, "segment_video") as segment_video,
            patch.object(
                mvp_scoring,
                "align_submission_to_reference",
                return_value=video,
            ),
            patch.object(mvp_scoring, "is_source3_reference", return_value=False),
            patch.object(mvp_scoring, "find_source_final_reference", return_value=None),
            patch.object(mvp_scoring, "compare_movement", return_value=result_movement),
        ):
            result = mvp_scoring.compare_videos("reference.mp4", "submission.mp4", movements)

        segment_video.assert_not_called()
        self.assertNotIn("submissionMovementCount", result)
        self.assertNotIn("speedAssessment", result)

    def test_source_final_profile_is_selected_by_reference_fingerprint(self):
        profile = {"sha256": hashlib.sha256(b"source-final reference").hexdigest()}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reference.mp4"
            path.write_bytes(b"source-final reference")
            with patch.object(
                mvp_scoring,
                "load_source_final_calibration",
                return_value={"referenceProfiles": [profile]},
            ):
                self.assertIs(mvp_scoring.find_source_final_reference(path), profile)

    def test_source_final_classifier_reproduces_all_calibration_labels(self):
        calibration = mvp_scoring.load_source_final_calibration()
        video_labels = calibration["trainingLabels"]
        self.assertEqual(len(video_labels), calibration["trainingVideoCount"])
        self.assertEqual(len(calibration["referenceProfiles"]), 9)

        for movement_index, model in enumerate(calibration["movementModels"]):
            means = np.asarray(model["scaleMean"])
            scales = np.asarray(model["scaleStd"])
            for training_index, (video_name, labels) in enumerate(video_labels.items()):
                standardized = np.asarray(model["supportVectors"][training_index])
                features = means + standardized * scales
                with self.subTest(video=video_name, movement=movement_index + 1):
                    self.assertEqual(
                        mvp_scoring.source_final_model_passes(features, model),
                        labels[movement_index] == "1",
                    )

    def test_source_final_classifier_replaces_general_threshold_for_known_reference(self):
        times = np.arange(20, dtype=np.float64) / 2
        video = {
            "features": np.column_stack([times, np.full((20, 4), 90.0)]),
            "duration": 10.0,
            "coverage": 1.0,
        }
        movements = [
            {
                "movementNumber": index,
                "startSeconds": (index - 1) * 2.0,
                "endSeconds": index * 2.0 - 0.1,
                "durationSeconds": 1.9,
                "focus": "toàn thân",
            }
            for index in range(1, 6)
        ]
        expected = [True, False, True, False, True]
        with (
            patch.object(mvp_scoring, "analyze_video", return_value=video),
            patch.object(mvp_scoring, "is_source3_reference", return_value=False),
            patch.object(mvp_scoring, "find_source_final_reference", return_value={}),
            patch.object(
                mvp_scoring, "source_final_movement_passes", return_value=expected
            ) as classifier,
        ):
            result = mvp_scoring.compare_videos(
                "known-reference.mp4", "submission.mp4", movements
            )

        classifier.assert_called_once_with(video)
        self.assertEqual(
            [movement["passed"] for movement in result["movements"]], expected
        )
        self.assertEqual(result["correctMovementCount"], 3)
        self.assertIn("source-final", result["movements"][0]["explanation"])

    def test_source3_classifier_matches_all_labeled_examples(self):
        samples = {
            "00011": [
                (84.706, 84.298, 68.590),
                (72.158, 2.275, 10.256),
                (84.418, 84.226, 67.949),
                (94.109, 92.564, 49.359),
                (97.528, 93.748, 31.410),
            ],
            "00111": [
                (84.817, 84.679, 64.744),
                (87.999, 86.800, 71.154),
                (89.324, 88.441, 50.000),
                (90.151, 88.004, 69.231),
                (96.684, 94.392, 20.513),
            ],
            "01111": [
                (86.484, 86.505, 70.513),
                (89.813, 88.587, 79.487),
                (87.291, 86.276, 59.615),
                (92.890, 91.824, 73.718),
                (96.641, 92.531, 69.231),
            ],
            "10111": [
                (87.429, 86.681, 60.897),
                (90.620, 88.264, 82.051),
                (86.731, 86.472, 48.077),
                (92.400, 91.587, 71.154),
                (96.735, 93.272, 32.692),
            ],
            "11011": [
                (87.919, 84.821, 55.128),
                (75.587, 14.311, 9.615),
                (82.978, 82.496, 75.000),
                (90.968, 88.401, 64.103),
                (94.162, 84.239, 62.179),
            ],
            "11100": [
                (90.571, 90.135, 66.667),
                (90.351, 89.585, 79.487),
                (76.153, 71.203, 40.385),
                (74.735, 62.626, 54.487),
                (96.263, 92.285, 13.462),
            ],
            "11101": [
                (92.157, 91.709, 69.872),
                (91.586, 89.620, 79.487),
                (72.928, 69.895, 50.000),
                (92.341, 91.364, 62.821),
                (96.307, 90.390, 25.641),
            ],
            "11110": [
                (91.725, 90.227, 62.821),
                (91.778, 89.566, 76.923),
                (84.751, 84.351, 59.615),
                (79.431, 65.833, 57.692),
                (96.760, 94.068, 26.923),
            ],
        }

        for expected, actions in samples.items():
            with self.subTest(sample=expected):
                actual = "".join(
                    "1" if mvp_scoring.source3_movement_passes(index, *scores) else "0"
                    for index, scores in enumerate(actions, start=1)
                )
                self.assertEqual(expected, actual)

    def test_source3_classifier_accepts_the_reference_video_itself(self):
        for movement_number in range(1, 6):
            with self.subTest(movement=movement_number):
                self.assertTrue(
                    mvp_scoring.source3_movement_passes(
                        movement_number, 100.0, 100.0, 100.0
                    )
                )

    def test_alignment_preserves_identical_pose_sequence(self):
        times = np.arange(20, dtype=np.float64) / 4
        angles = np.column_stack(
            [
                90 + 20 * np.sin(times),
                100 + 15 * np.cos(times),
                80 + 10 * np.sin(times * 0.5),
                110 + 25 * np.cos(times * 0.7),
            ]
        )
        video = {"features": np.column_stack([times, angles])}

        aligned = mvp_scoring.align_submission_to_reference(video, video)

        np.testing.assert_allclose(aligned["features"], video["features"])

    def test_source3_reference_calibration_uses_reference_video_fingerprint(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reference.mp4"
            path.write_bytes(b"source3 labeled reference")
            expected_hash = mvp_scoring.SOURCE3_REFERENCE_SHA256
            with patch.object(
                mvp_scoring,
                "SOURCE3_REFERENCE_SHA256",
                hashlib.sha256(path.read_bytes()).hexdigest(),
            ):
                self.assertTrue(mvp_scoring.is_source3_reference(path))
            self.assertEqual(
                mvp_scoring.SOURCE3_REFERENCE_SHA256,
                expected_hash,
            )

    def test_fingerprinted_reference_uses_source3_classifier(self):
        movements = [
            {
                "movementNumber": index,
                "startSeconds": (index - 1) * 2.0,
                "endSeconds": index * 2.0,
                "durationSeconds": 2.0,
                "focus": "toàn thân",
            }
            for index in range(1, 6)
        ]
        video = {"features": np.zeros((20, 5)), "duration": 10.0, "coverage": 1.0}
        movement_result = {
            "movementNumber": 1,
            "passed": True,
            "similarityPercent": 100.0,
            "pointsAwarded": 0.0,
            "maxPoints": 0.0,
            "focus": "toàn thân",
            "explanation": "Đạt",
        }

        with (
            patch.object(mvp_scoring, "analyze_video", return_value=video),
            patch.object(mvp_scoring, "is_source3_reference", return_value=True),
            patch.object(
                mvp_scoring, "align_submission_to_reference", return_value=video
            ),
            patch.object(
                mvp_scoring, "compare_movement", return_value=movement_result
            ) as compare_movement,
        ):
            result = mvp_scoring.compare_videos(
                "source3-reference.mp4", "submission.mp4", movements
            )

        self.assertEqual(len(compare_movement.call_args_list), 5)
        self.assertTrue(all(call.args[-1] for call in compare_movement.call_args_list))
        self.assertNotIn("passThresholdPercent", result["movements"][0])

    def test_movement_explanation_identifies_pose_deviation_without_exposing_threshold(self):
        times = np.arange(20, dtype=np.float64) / 4
        reference_features = np.column_stack(
            [times, np.full((20, 4), 90.0)]
        )
        submission_features = np.column_stack(
            [times, np.full((20, 4), 130.0)]
        )
        segment = {
            "movementNumber": 1,
            "startSeconds": 0.0,
            "endSeconds": 4.75,
            "durationSeconds": 4.75,
            "focus": "đầu gối",
        }

        result = mvp_scoring.compare_movement(
            {"features": reference_features},
            {"features": submission_features},
            segment,
            segment,
        )

        self.assertFalse(result["passed"])
        self.assertLess(result["similarityPercent"], 70)
        self.assertIn("đầu gối", result["explanation"])
        self.assertIn("lệch trung bình", result["explanation"])
        self.assertNotIn("passThresholdPercent", result)


if __name__ == "__main__":
    unittest.main()
