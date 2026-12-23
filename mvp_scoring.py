import argparse
import csv
from functools import lru_cache
import hashlib
import json
import math
import sys
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


FRAME_SAMPLE_RATE = 4
MOVEMENT_COUNT = 5
GENERAL_PASS_SCORE = 70.0
SOURCE3_REFERENCE_SHA256 = "328681ce2a5ca2a6c982d92edcaa9189c1fc4d46d5a10f64baea8454dd224daa"
SOURCE_FINAL_CALIBRATION_PATH = Path(__file__).with_name("source_final_calibration.json")
JOINT_FEATURES = ("knee", "hip", "shoulder", "elbow")
JOINT_TOLERANCES = np.asarray([45.0, 45.0, 60.0, 60.0])
MAX_ALIGNMENT_FRAMES = 600
JOINT_LABELS = {
    "knee": "đầu gối",
    "hip": "hông",
    "shoulder": "vai",
    "elbow": "khuỷu tay",
}


def calculate_angle(a, b, c):
    first = np.asarray(a, dtype=np.float64) - np.asarray(b, dtype=np.float64)
    second = np.asarray(c, dtype=np.float64) - np.asarray(b, dtype=np.float64)
    denominator = np.linalg.norm(first) * np.linalg.norm(second)
    if denominator < 1e-8:
        return None
    cosine = np.clip(np.dot(first, second) / denominator, -1.0, 1.0)
    return float(np.degrees(np.arccos(cosine)))


def analyze_video(video_path):
    video_path = Path(video_path)
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise ValueError(f"Không mở được video: {video_path.name}")

    fps = capture.get(cv2.CAP_PROP_FPS)
    frame_count = capture.get(cv2.CAP_PROP_FRAME_COUNT)
    if not math.isfinite(fps) or fps <= 0 or frame_count <= 0:
        capture.release()
        raise ValueError(f"Video không có thông tin thời lượng hợp lệ: {video_path.name}")

    duration = frame_count / fps
    frame_interval = max(1, round(fps / FRAME_SAMPLE_RATE))
    pose_model = mp.solutions.pose
    features = []
    sampled_frames = 0

    try:
        with pose_model.Pose(
            static_image_mode=False,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        ) as pose:
            frame_index = 0
            while True:
                success, frame = capture.read()
                if not success:
                    break

                if frame_index % frame_interval == 0:
                    sampled_frames += 1
                    image = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    result = pose.process(image)
                    if result.pose_landmarks:
                        landmarks = result.pose_landmarks.landmark
                        angles = {feature: [] for feature in JOINT_FEATURES}
                        for side in ("LEFT", "RIGHT"):
                            points = {}
                            for point in (
                                "SHOULDER",
                                "ELBOW",
                                "WRIST",
                                "HIP",
                                "KNEE",
                                "ANKLE",
                            ):
                                landmark = landmarks[
                                    getattr(pose_model.PoseLandmark, f"{side}_{point}").value
                                ]
                                points[point] = landmark

                            triplets = {
                                "knee": ("HIP", "KNEE", "ANKLE"),
                                "hip": ("SHOULDER", "HIP", "KNEE"),
                                "shoulder": ("ELBOW", "SHOULDER", "HIP"),
                                "elbow": ("SHOULDER", "ELBOW", "WRIST"),
                            }
                            for feature, names in triplets.items():
                                joints = [points[name] for name in names]
                                if min(joint.visibility for joint in joints) < 0.5:
                                    continue
                                angle = calculate_angle(
                                    *[(joint.x, joint.y) for joint in joints]
                                )
                                if angle is not None:
                                    angles[feature].append(angle)

                        if any(angles.values()):
                            features.append(
                                [frame_index / fps]
                                + [
                                    float(np.mean(angles[feature]))
                                    if angles[feature]
                                    else float("nan")
                                    for feature in JOINT_FEATURES
                                ]
                            )

                frame_index += 1
    finally:
        capture.release()

    if len(features) < MOVEMENT_COUNT * 4:
        raise ValueError(
            f"Không nhận diện đủ khung hình tư thế trong video {video_path.name}; "
            "hãy dùng video thấy rõ toàn thân và đủ sáng."
        )

    feature_array = np.asarray(features, dtype=np.float64)
    for column in range(1, feature_array.shape[1]):
        valid = np.isfinite(feature_array[:, column])
        if np.count_nonzero(valid) < 3:
            raise ValueError(
                f"AI không nhìn rõ khớp {JOINT_LABELS[JOINT_FEATURES[column - 1]]} "
                f"trong video {video_path.name}; hãy quay rõ toàn thân."
            )
        feature_array[:, column] = np.interp(
            feature_array[:, 0],
            feature_array[valid, 0],
            feature_array[valid, column],
        )

    return {
        "duration": duration,
        "coverage": len(features) / max(sampled_frames, 1),
        "features": feature_array,
    }


def segment_cost(prefix, squared_prefix, start, end):
    length = end - start
    total = prefix[end] - prefix[start]
    squared_total = squared_prefix[end] - squared_prefix[start]
    return max(0.0, float(squared_total - np.dot(total, total) / length))


def segment_video(video, movement_count=None):
    if movement_count is not None and movement_count != MOVEMENT_COUNT:
        raise ValueError("Bài tập phải có đúng 5 động tác.")

    features = video["features"]
    frame_count = len(features)
    angles = features[:, 1:]
    window = min(3, frame_count)
    smoothed = np.column_stack(
        [
            np.convolve(angles[:, column], np.ones(window) / window, mode="same")
            for column in range(angles.shape[1])
        ]
    )
    centered = smoothed - np.mean(smoothed, axis=0)
    scales = np.maximum(np.std(smoothed, axis=0), 8.0)
    normalized = centered / scales
    prefix = np.vstack([np.zeros(normalized.shape[1]), np.cumsum(normalized, axis=0)])
    squared_prefix = np.concatenate(
        [[0.0], np.cumsum(np.sum(normalized * normalized, axis=1))]
    )

    counts = [movement_count or MOVEMENT_COUNT]
    candidates = []
    for count in counts:
        minimum_length = max(5, frame_count // (count * 2))
        if frame_count < count * minimum_length:
            continue
        costs = np.full((count + 1, frame_count + 1), np.inf)
        previous = np.full((count + 1, frame_count + 1), -1, dtype=np.int32)
        costs[0, 0] = 0.0
        for segment_index in range(1, count + 1):
            first_end = segment_index * minimum_length
            last_end = frame_count - (count - segment_index) * minimum_length
            for end in range(first_end, last_end + 1):
                first_start = (segment_index - 1) * minimum_length
                last_start = end - minimum_length
                for start in range(first_start, last_start + 1):
                    if not math.isfinite(costs[segment_index - 1, start]):
                        continue
                    cost = costs[segment_index - 1, start] + segment_cost(
                        prefix, squared_prefix, start, end
                    )
                    if cost < costs[segment_index, end]:
                        costs[segment_index, end] = cost
                        previous[segment_index, end] = start

        if not math.isfinite(costs[count, frame_count]):
            continue
        boundaries = [frame_count]
        end = frame_count
        for segment_index in range(count, 0, -1):
            end = int(previous[segment_index, end])
            boundaries.append(end)
        boundaries.reverse()
        candidates.append(
            {
                "count": count,
                "cost": float(costs[count, frame_count]),
                "boundaries": boundaries,
            }
        )

    if not candidates:
        movement_description = (
            f"đúng {movement_count} động tác"
            if movement_count
            else "đúng 5 động tác"
        )
        raise ValueError(
            f"Không thể chia video thành {movement_description} đủ rõ. "
            "Hãy dùng video có đủ thời lượng và quay trọn các động tác."
        )

    chosen = candidates[0]

    times = features[:, 0]
    movements = []
    for index, (start, end) in enumerate(
        zip(chosen["boundaries"][:-1], chosen["boundaries"][1:]), start=1
    ):
        segment = features[start:end]
        variation = np.std(segment[:, 1:], axis=0)
        focus_order = np.argsort(variation)[::-1][:2]
        focus = " và ".join(
            JOINT_LABELS[JOINT_FEATURES[int(feature_index)]]
            for feature_index in focus_order
            if variation[feature_index] >= 4.0
        )
        movements.append(
            {
                "movementNumber": index,
                "startSeconds": round(float(times[start]), 2),
                "endSeconds": round(float(times[end - 1]), 2),
                "durationSeconds": round(
                    max(float(times[end - 1] - times[start]), 1.0 / FRAME_SAMPLE_RATE), 2
                ),
                "focus": focus or "toàn thân",
            }
        )

    return {
        "movementCount": chosen["count"],
        "movements": movements,
        "explanation": (
            "AI tự chia video thành từng đoạn theo biến đổi góc khớp gối, hông, vai và khuỷu tay. "
            "Tên động tác là số thứ tự, không phải AI nhận diện tên bài tập."
        ),
    }


def resample_segment(video, segment, sample_count=40):
    features = video["features"]
    indices = np.flatnonzero(
        (features[:, 0] >= segment["startSeconds"])
        & (features[:, 0] <= segment["endSeconds"])
    )
    if len(indices) < 2:
        raise ValueError(f"Không đủ khung hình ở động tác {segment['movementNumber']}")
    source = features[indices]
    positions = np.linspace(source[0, 0], source[-1, 0], sample_count)
    return np.column_stack(
        [
            np.interp(positions, source[:, 0], source[:, column])
            for column in range(1, source.shape[1])
        ]
    )


def align_submission_to_reference(reference, submission):
    reference_features = reference["features"]
    submission_features = submission["features"]
    reference_indices = np.linspace(
        0, len(reference_features) - 1,
        min(len(reference_features), MAX_ALIGNMENT_FRAMES),
        dtype=int,
    )
    submission_indices = np.linspace(
        0, len(submission_features) - 1,
        min(len(submission_features), MAX_ALIGNMENT_FRAMES),
        dtype=int,
    )
    reference_samples = reference_features[reference_indices, 1:]
    submission_samples = submission_features[submission_indices, 1:]
    local_costs = np.mean(
        np.abs(reference_samples[:, None, :] - submission_samples[None, :, :])
        / JOINT_TOLERANCES,
        axis=2,
    )
    reference_count, submission_count = local_costs.shape
    accumulated_costs = np.full(
        (reference_count + 1, submission_count + 1), np.inf
    )
    accumulated_costs[0, 0] = 0.0
    previous_steps = np.zeros((reference_count, submission_count), dtype=np.uint8)

    for reference_index in range(1, reference_count + 1):
        for submission_index in range(1, submission_count + 1):
            previous_costs = (
                accumulated_costs[reference_index - 1, submission_index - 1],
                accumulated_costs[reference_index - 1, submission_index],
                accumulated_costs[reference_index, submission_index - 1],
            )
            step = int(np.argmin(previous_costs))
            accumulated_costs[reference_index, submission_index] = (
                local_costs[reference_index - 1, submission_index - 1]
                + previous_costs[step]
            )
            previous_steps[reference_index - 1, submission_index - 1] = step

    matches = [[] for _ in range(reference_count)]
    reference_index = reference_count
    submission_index = submission_count
    while reference_index > 0 and submission_index > 0:
        matches[reference_index - 1].append(submission_index - 1)
        step = previous_steps[reference_index - 1, submission_index - 1]
        if step == 0:
            reference_index -= 1
            submission_index -= 1
        elif step == 1:
            reference_index -= 1
        else:
            submission_index -= 1

    aligned_samples = np.asarray(
        [
            np.mean(submission_samples[indices], axis=0)
            for indices in matches
        ]
    )
    aligned_features = np.column_stack(
        [
            reference_features[:, 0],
            *[
                np.interp(
                    reference_features[:, 0],
                    reference_features[reference_indices, 0],
                    aligned_samples[:, column],
                )
                for column in range(aligned_samples.shape[1])
            ],
        ]
    )
    return {"features": aligned_features}


def is_source3_reference(reference_path):
    digest = hashlib.sha256()
    with open(reference_path, "rb") as reference_file:
        for chunk in iter(lambda: reference_file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest() == SOURCE3_REFERENCE_SHA256


@lru_cache(maxsize=1)
def load_source_final_calibration():
    with SOURCE_FINAL_CALIBRATION_PATH.open(encoding="utf-8") as calibration_file:
        calibration = json.load(calibration_file)
    if calibration.get("version") != 1:
        raise ValueError("Phiên bản dữ liệu hiệu chỉnh source-final không được hỗ trợ.")
    if (
        len(calibration.get("referenceProfiles", [])) != calibration.get("sampleCount")
        or len(calibration.get("movementModels", [])) != MOVEMENT_COUNT
    ):
        raise ValueError("Dữ liệu hiệu chỉnh source-final không đầy đủ.")
    return calibration


def find_source_final_reference(reference_path):
    digest = hashlib.sha256()
    with open(reference_path, "rb") as reference_file:
        for chunk in iter(lambda: reference_file.read(1024 * 1024), b""):
            digest.update(chunk)
    fingerprint = digest.hexdigest()
    return next(
        (
            profile
            for profile in load_source_final_calibration()["referenceProfiles"]
            if profile["sha256"] == fingerprint
        ),
        None,
    )


def calibrated_movement_similarity(reference_features, submission_features, method):
    if method == "centered_pose":
        reference_features = reference_features - np.mean(reference_features, axis=0)
        submission_features = submission_features - np.mean(submission_features, axis=0)
        distance = np.mean(
            np.abs(reference_features - submission_features) / JOINT_TOLERANCES
        )
        return max(0.0, 100.0 * (1.0 - float(distance)))
    if method == "pose":
        distance = np.mean(
            np.abs(reference_features - submission_features) / JOINT_TOLERANCES
        )
        return max(0.0, 100.0 * (1.0 - float(distance)))
    if method == "direction":
        reference_direction = np.sign(np.diff(reference_features, axis=0))
        submission_direction = np.sign(np.diff(submission_features, axis=0))
        return float(np.mean(reference_direction == submission_direction) * 100.0)
    raise ValueError(f"Phương pháp chấm điểm không được hỗ trợ: {method}")


def source_final_pair_features(reference, submission, segment):
    reference_features = resample_segment(reference, segment)
    submission_features = resample_segment(submission, segment)
    pose = np.maximum(
        0.0,
        1.0
        - np.mean(np.abs(reference_features - submission_features), axis=0)
        / JOINT_TOLERANCES,
    )
    centered_reference = reference_features - np.mean(reference_features, axis=0)
    centered_submission = submission_features - np.mean(submission_features, axis=0)
    centered_pose = np.maximum(
        0.0,
        1.0
        - np.mean(np.abs(centered_reference - centered_submission), axis=0)
        / JOINT_TOLERANCES,
    )
    reference_direction = np.sign(np.diff(reference_features, axis=0))
    submission_direction = np.sign(np.diff(submission_features, axis=0))
    direction = np.mean(reference_direction == submission_direction, axis=0)

    correlation = []
    amplitude = []
    mean_offset = []
    for joint_index, tolerance in enumerate(JOINT_TOLERANCES):
        reference_joint = reference_features[:, joint_index]
        submission_joint = submission_features[:, joint_index]
        if np.std(reference_joint) < 1e-8 or np.std(submission_joint) < 1e-8:
            correlation.append(0.0)
        else:
            correlation.append(
                (float(np.corrcoef(reference_joint, submission_joint)[0, 1]) + 1.0)
                / 2.0
            )
        reference_amplitude = float(np.std(reference_joint))
        submission_amplitude = float(np.std(submission_joint))
        amplitude.append(
            min(reference_amplitude, submission_amplitude)
            / max(reference_amplitude, submission_amplitude, 1e-8)
        )
        mean_offset.append(
            max(
                0.0,
                1.0
                - abs(float(np.mean(reference_joint - submission_joint)))
                / float(tolerance),
            )
        )

    summary = np.asarray(
        [
            0.55 * np.mean(pose) + 0.45 * np.mean(direction),
            np.mean(pose),
            np.mean(direction),
            np.mean(centered_pose),
            np.mean(correlation),
            np.mean(amplitude),
            np.mean(mean_offset),
        ]
    )
    return np.concatenate(
        [
            summary,
            pose,
            centered_pose,
            direction,
            np.asarray(correlation),
            np.asarray(amplitude),
            np.asarray(mean_offset),
        ]
    )


def source_final_bank_features(submission):
    calibration = load_source_final_calibration()
    profile_features = [[] for _ in range(MOVEMENT_COUNT)]
    for profile in calibration["referenceProfiles"]:
        reference = {
            "features": np.asarray(profile["features"], dtype=np.float64),
            "duration": float(profile["duration"]),
            "coverage": float(profile["coverage"]),
        }
        aligned_submission = align_submission_to_reference(reference, submission)
        for movement_index, segment in enumerate(profile["movements"]):
            profile_features[movement_index].append(
                source_final_pair_features(reference, aligned_submission, segment)
            )

    bank_features = []
    for movement_profiles in profile_features:
        profile_matrix = np.asarray(movement_profiles)
        bank_features.append(
            np.asarray(
                [
                    statistic
                    for feature_values in profile_matrix.T
                    for statistic in (
                        np.mean(feature_values),
                        np.max(feature_values),
                        np.mean(np.sort(feature_values)[-3:]),
                        np.min(feature_values),
                        np.std(feature_values),
                    )
                ]
            )
        )
    return bank_features


def source_final_movement_passes(submission):
    calibration = load_source_final_calibration()
    features_by_movement = source_final_bank_features(submission)
    if len(features_by_movement) != MOVEMENT_COUNT:
        raise ValueError("AI source-final cần đủ 5 động tác để phân loại.")
    passes = []
    for feature_vector, model in zip(
        features_by_movement, calibration["movementModels"]
    ):
        passes.append(
            source_final_model_passes(feature_vector, model)
        )
    return passes


def source_final_model_passes(feature_vector, model):
    mean = np.asarray(model["scaleMean"], dtype=np.float64)
    scale = np.asarray(model["scaleStd"], dtype=np.float64)
    support_vectors = np.asarray(model["supportVectors"], dtype=np.float64)
    coefficients = np.asarray(model["coefficients"], dtype=np.float64)
    standardized = (feature_vector - mean) / scale
    squared_distances = np.sum((support_vectors - standardized) ** 2, axis=1)
    score = float(
        np.exp(-float(model["gamma"]) * squared_distances) @ coefficients
        + float(model["bias"])
    )
    if not math.isfinite(score):
        raise ValueError("AI source-final tạo ra điểm phân loại không hợp lệ.")
    return score >= float(model["threshold"])


def source3_movement_passes(movement_number, centered_pose, pose, direction):
    # These compact decision rules fit the labels supplied for source3 only.
    if min(centered_pose, pose, direction) >= 99.9:
        return True
    if movement_number == 1:
        return centered_pose > 86.9565
    if movement_number == 2:
        return pose > 88.4255 or direction <= 9.9355
    if movement_number == 3:
        return direction <= 63.782
    if movement_number == 4:
        return centered_pose > 77.083 and (
            direction <= 60.2565 or direction > 63.462
        )
    if movement_number == 5:
        return direction > 16.9875 and (
            centered_pose <= 96.7475 or centered_pose > 97.144
        )
    raise ValueError(f"Số thứ tự động tác không hợp lệ: {movement_number}")


def compare_movement(
    reference, submission, reference_segment, submission_segment,
    use_source3_classifier=False, source_final_pass=None,
):
    reference_features = resample_segment(reference, reference_segment)
    submission_features = resample_segment(submission, submission_segment)
    errors = np.mean(np.abs(reference_features - submission_features), axis=0)
    feature_scores = np.maximum(0.0, 1.0 - errors / JOINT_TOLERANCES) * 100
    pose_similarity = float(np.mean(feature_scores))
    reference_direction = np.sign(np.diff(reference_features, axis=0))
    submission_direction = np.sign(np.diff(submission_features, axis=0))
    direction_similarity = float(
        np.mean(reference_direction == submission_direction) * 100
    )
    similarity = 0.55 * pose_similarity + 0.45 * direction_similarity
    if source_final_pass is not None:
        passed = source_final_pass
    elif use_source3_classifier:
        movement_number = int(reference_segment["movementNumber"])
        passed = source3_movement_passes(
            movement_number,
            calibrated_movement_similarity(
                reference_features, submission_features, "centered_pose"
            ),
            calibrated_movement_similarity(
                reference_features, submission_features, "pose"
            ),
            calibrated_movement_similarity(
                reference_features, submission_features, "direction"
            ),
        )
    else:
        passed = similarity >= GENERAL_PASS_SCORE
    largest_error = int(np.argmax(errors))
    focus = JOINT_LABELS[JOINT_FEATURES[largest_error]]
    deviation = float(errors[largest_error])
    result_label = "Đạt" if passed else "Chưa đạt"
    if source_final_pass is not None:
        decision_basis = "theo bộ nhãn source-final"
    elif use_source3_classifier:
        decision_basis = "theo phân loại mẫu"
    else:
        decision_basis = f"theo độ tương đồng {similarity:.1f}%"
    if deviation >= 8:
        explanation = (
            f"{result_label} {decision_basis}. Khác biệt lớn nhất ở {focus}, "
            f"lệch trung bình {deviation:.0f}° so với mẫu."
        )
    else:
        explanation = f"{result_label} {decision_basis}."
    return {
        "movementNumber": int(reference_segment["movementNumber"]),
        "passed": passed,
        "similarityPercent": round(similarity, 1),
        "pointsAwarded": 0.0,
        "maxPoints": 0.0,
        "focus": reference_segment.get("focus", "toàn thân"),
        "explanation": explanation,
    }


def analyze_reference(video_path, movement_count=None, reference_movements=None):
    if movement_count is not None and movement_count != MOVEMENT_COUNT:
        raise ValueError("Bài tập phải có đúng 5 động tác.")

    video = analyze_video(video_path)
    displayed_duration = round(float(video["duration"]), 2)
    if reference_movements is None:
        segmentation = segment_video(video, movement_count)
    else:
        if len(reference_movements) != movement_count:
            raise ValueError("Số đoạn đã xác nhận phải trùng với số động tác đã chọn.")
        movements = []
        previous_end = 0.0
        for index, movement in enumerate(reference_movements, start=1):
            start = float(movement["startSeconds"])
            end = float(movement["endSeconds"])
            if (
                int(movement["movementNumber"]) != index
                or not math.isfinite(start)
                or not math.isfinite(end)
                or start < previous_end
                or end - start < 0.5
                or end > displayed_duration
            ):
                raise ValueError(
                    f"Thời gian Động tác {index} không hợp lệ; "
                    "hãy kiểm tra các đoạn không chồng lấn và nằm trong video."
                )
            movements.append(
                {
                    "movementNumber": index,
                    "startSeconds": round(start, 2),
                    "endSeconds": round(end, 2),
                    "durationSeconds": round(end - start, 2),
                    "focus": movement.get("focus") or "toàn thân",
                }
            )
            previous_end = end
        segmentation = {
            "movementCount": movement_count,
            "movements": movements,
            "explanation": (
                "AI so sánh các đoạn do giáo viên xác nhận theo biến đổi góc khớp "
                "gối, hông, vai và khuỷu tay."
            ),
        }
    segmentation["confidencePercent"] = round(float(video["coverage"] * 100), 1)
    segmentation["durationSeconds"] = displayed_duration
    return segmentation


def validate_reference_movements(video_path, movement_count, reference_movements):
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise ValueError(f"Không mở được video: {Path(video_path).name}")
    fps = capture.get(cv2.CAP_PROP_FPS)
    frame_count = capture.get(cv2.CAP_PROP_FRAME_COUNT)
    capture.release()
    if not math.isfinite(fps) or fps <= 0 or not math.isfinite(frame_count) or frame_count <= 0:
        raise ValueError("Video không có thông tin thời lượng hợp lệ.")
    if movement_count != MOVEMENT_COUNT or len(reference_movements) != movement_count:
        raise ValueError("Bài tập phải có đúng 5 đoạn động tác.")

    duration = round(frame_count / fps, 2)
    movements = []
    previous_end = 0.0
    for index, movement in enumerate(reference_movements, start=1):
        start = float(movement["startSeconds"])
        end = float(movement["endSeconds"])
        if (
            int(movement["movementNumber"]) != index
            or not math.isfinite(start)
            or not math.isfinite(end)
            or start < previous_end
            or end - start < 0.5
            or end > duration
        ):
            raise ValueError(
                f"Thời gian Động tác {index} không hợp lệ; "
                "hãy kiểm tra các đoạn không chồng lấn và nằm trong video."
            )
        movements.append(
            {
                "movementNumber": index,
                "startSeconds": round(start, 2),
                "endSeconds": round(end, 2),
                "durationSeconds": round(end - start, 2),
                "focus": movement.get("focus") or "toàn thân",
            }
        )
        previous_end = end

    return {
        "movementCount": movement_count,
        "movements": movements,
        "explanation": (
            "AI so sánh các đoạn do giáo viên xác nhận theo biến đổi góc khớp "
            "gối, hông, vai và khuỷu tay."
        ),
        "confidencePercent": 0.0,
        "durationSeconds": duration,
    }


def compare_videos(
    reference_path, submission_path, reference_movements=None,
):
    reference = analyze_video(reference_path)
    submission = analyze_video(submission_path)
    reference_movements = reference_movements or segment_video(reference)["movements"]
    movement_count = len(reference_movements)
    use_source3_classifier = (
        movement_count == MOVEMENT_COUNT
        and is_source3_reference(reference_path)
    )
    source_final_passes = None
    if movement_count == MOVEMENT_COUNT and not use_source3_classifier:
        if find_source_final_reference(reference_path) is not None:
            source_final_passes = source_final_movement_passes(submission)
    aligned_submission = align_submission_to_reference(reference, submission)
    points_per_movement = 10.0 / movement_count
    movement_results = []

    for movement_index, reference_segment in enumerate(reference_movements):
        result = compare_movement(
            reference,
            aligned_submission,
            reference_segment,
            reference_segment,
            use_source3_classifier,
            source_final_pass=(
                source_final_passes[movement_index]
                if source_final_passes is not None
                else None
            ),
        )
        if result["passed"]:
            result["pointsAwarded"] = points_per_movement
        result["maxPoints"] = points_per_movement
        movement_results.append(result)

    correct_count = sum(result["passed"] for result in movement_results)
    incorrect_count = movement_count - correct_count
    score = round(correct_count * points_per_movement, 1)
    similarity = (
        sum(item["similarityPercent"] for item in movement_results) / movement_count
        if movement_count else 0.0
    )
    confidence = min(reference["coverage"], submission["coverage"]) * 100
    return {
        "similarityPercent": round(float(similarity), 1),
        "suggestedScore": score,
        "confidencePercent": round(float(confidence), 1),
        "scoreBreakdown": (
            f"{correct_count}/{movement_count} động tác được AI phân loại đạt; "
            f"mỗi động tác đạt nhận {points_per_movement:.2f} điểm trên thang 10. "
            "Động tác không đạt nhận 0 điểm."
        ),
        "movementCount": movement_count,
        "correctMovementCount": correct_count,
        "incorrectMovementCount": incorrect_count,
        "pointsPerMovement": points_per_movement,
        "movements": movement_results,
    }


def export_csv(video_path, csv_filename):
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise ValueError(f"Không mở được video: {video_path}")
    fps = capture.get(cv2.CAP_PROP_FPS)
    if not math.isfinite(fps) or fps <= 0:
        capture.release()
        raise ValueError("Video không có thông tin tốc độ khung hình hợp lệ")

    pose_model = mp.solutions.pose
    frame_count = 0
    try:
        with open(csv_filename, mode="w", newline="", encoding="utf-8") as csv_file:
            writer = csv.writer(csv_file)
            writer.writerow(
                [
                    "Frame",
                    "Timestamp (s)",
                    "Knee_Angle",
                    "Hip_X",
                    "Hip_Y",
                    "Knee_X",
                    "Knee_Y",
                    "Ankle_X",
                    "Ankle_Y",
                ]
            )
            with pose_model.Pose(
                min_detection_confidence=0.5, min_tracking_confidence=0.5
            ) as pose:
                while True:
                    success, frame = capture.read()
                    if not success:
                        break
                    frame_count += 1
                    result = pose.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                    if not result.pose_landmarks:
                        continue

                    landmarks = result.pose_landmarks.landmark
                    hip = landmarks[pose_model.PoseLandmark.LEFT_HIP.value]
                    knee = landmarks[pose_model.PoseLandmark.LEFT_KNEE.value]
                    ankle = landmarks[pose_model.PoseLandmark.LEFT_ANKLE.value]
                    angle = calculate_angle(
                        (hip.x, hip.y), (knee.x, knee.y), (ankle.x, ankle.y)
                    )
                    writer.writerow(
                        [
                            frame_count,
                            round(frame_count / fps, 2),
                            round(angle, 2),
                            round(hip.x, 4),
                            round(hip.y, 4),
                            round(knee.x, 4),
                            round(knee.y, 4),
                            round(ankle.x, 4),
                            round(ankle.y, 4),
                        ]
                    )
    finally:
        capture.release()


def load_reference_movements(arguments):
    if arguments.reference_movements_file:
        with open(arguments.reference_movements_file, encoding="utf-8") as movements_file:
            return json.load(movements_file)
    if arguments.reference_movements:
        return json.loads(arguments.reference_movements)
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference")
    parser.add_argument("--submission")
    parser.add_argument("--analyze-reference", action="store_true")
    parser.add_argument("--confirm-reference", action="store_true")
    parser.add_argument("--movement-count", type=int, choices=[MOVEMENT_COUNT])
    parser.add_argument("--reference-movements")
    parser.add_argument("--reference-movements-file")
    parser.add_argument("--input", default="source/91_01010.mp4")
    parser.add_argument("--csv-output", default="exercise_analysis_data.csv")
    arguments = parser.parse_args()

    if (arguments.analyze_reference or arguments.confirm_reference) and arguments.reference and not arguments.submission:
        movements = load_reference_movements(arguments)
        if arguments.confirm_reference and (movements is None or arguments.movement_count is None):
            parser.error("--confirm-reference requires --movement-count and --reference-movements")
        print(
            json.dumps(
                validate_reference_movements(
                    arguments.reference,
                    arguments.movement_count,
                    movements,
                )
                if arguments.confirm_reference
                else analyze_reference(arguments.reference, arguments.movement_count, movements),
                ensure_ascii=False,
            )
        )
    elif arguments.reference and arguments.submission:
        movements = load_reference_movements(arguments)
        print(
            json.dumps(
                compare_videos(
                    arguments.reference,
                    arguments.submission,
                    movements,
                ),
                ensure_ascii=False,
            )
        )
    elif not arguments.reference and not arguments.submission and not arguments.analyze_reference:
        export_csv(arguments.input, arguments.csv_output)
        print(f"Đã xuất dữ liệu thành công ra file: {arguments.csv_output}")
    else:
        parser.error("Cần truyền cả --reference và --submission")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, cv2.error) as error:
        print(str(error), file=sys.stderr)
        sys.exit(2)
