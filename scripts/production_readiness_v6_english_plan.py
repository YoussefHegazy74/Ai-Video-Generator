"""English-only Phase 5 narrative plan.

Uses only sentences that already exist in the approved 30-minute English
source.  New-audio lines from Phase 3 remain explicit dependencies; they are
not represented as recorded plan rows.
"""

from __future__ import annotations

from pathlib import Path

from ai_video_generator.video.english_narrative import (
    BeatSpec,
    SentenceRef,
    resolve_plan,
)

ROOT = Path(__file__).resolve().parents[1]
SCENE_SET = (
    ROOT
    / "artifacts/final_videos/machine-learning-english-professional-v3/scene_set.json"
)


def _ref(scene: str, segment: str, index: int) -> SentenceRef:
    return SentenceRef(scene, segment, index)


def _run(scene: str, segment: str, *indices: int) -> tuple[SentenceRef, ...]:
    return tuple(_ref(scene, segment, index) for index in indices)


ENGLISH_BEATS: tuple[BeatSpec, ...] = (
    BeatSpec(
        beat_id="opening",
        section="frame",
        role="opening",
        label_en="Opening",
        title_en="From examples to generalization",
        focus_en="The model does not memorize one house",
        takeaway_en="A model learns a reusable relationship from examples; the real test is whether it works on a new house.",
        composition="house",
        runs=(
            _run("scene-001", "seg-1", 3),
            _run("scene-001", "seg-1", 7),
            _run("scene-001", "seg-2", 7),
        ),
    ),
    BeatSpec(
        beat_id="dataset",
        section="data",
        role="definition",
        label_en="Dataset",
        title_en="Dataset: samples, features, and labels",
        focus_en="A dataset is a collection of examples",
        takeaway_en="Rows are samples, columns are features, and the label is the answer the model predicts.",
        composition="dataset",
        runs=(_run("scene-001", "seg-3", 0, 1, 2, 3, 4),),
    ),
    BeatSpec(
        beat_id="data_collection",
        section="data",
        role="workflow",
        label_en="Data collection",
        title_en="From the decision to a clean dataset",
        focus_en="Split into training, validation, and test sets",
        takeaway_en="Start from the decision, collect representative data, inspect it, and split before preprocessing.",
        composition="data_collection",
        runs=(
            _run("scene-005", "seg-1", 0, 1, 2, 3, 4),
            _run("scene-004", "seg-1", 2),
        ),
    ),
    BeatSpec(
        beat_id="data_preprocessing",
        section="data",
        role="rationale",
        label_en="Data quality and bias",
        title_en="Data quality and bias",
        focus_en="Data quality and bias deserve",
        takeaway_en="Labels can be wrong, features can be missing, and the same model can fail on a different season or population.",
        composition="dataset",
        runs=(
            _run("scene-004", "seg-4", 0, 1, 2, 3),
            _run("scene-001", "seg-4", 10),
        ),
    ),
    BeatSpec(
        beat_id="linear_regression",
        section="model",
        role="definition",
        label_en="Linear regression",
        title_en="Linear regression: learn the trend",
        focus_en="The label is the sale price",
        takeaway_en="Fit a simple line on training rows, predict test rows, and measure the error in the same currency as the price.",
        composition="regression",
        runs=(
            _run("scene-002", "seg-1", 1),
            _run("scene-001", "seg-5", 0),
            _run("scene-001", "seg-5", 1),
            _run("scene-001", "seg-5", 3, 4, 5, 6),
        ),
    ),
    BeatSpec(
        beat_id="classification",
        section="model",
        role="definition",
        label_en="Classification",
        title_en="Classification: learn a boundary",
        focus_en="Classification predicts a category",
        takeaway_en="When the answer is a category, the model learns a boundary instead of a continuous line.",
        composition="classification",
        runs=(
            _run("scene-002", "seg-1", 2, 3, 4),
            _run("scene-002", "seg-1", 8),
        ),
    ),
    BeatSpec(
        beat_id="clustering",
        section="model",
        role="contrast",
        label_en="Clustering",
        title_en="Clustering: groups without labels",
        focus_en="Clustering groups samples that are similar",
        takeaway_en="Without labels, clustering looks for structure; the analyst decides whether the groups mean anything.",
        composition="clustering",
        runs=(_run("scene-002", "seg-3", 0, 1, 2, 3, 4),),
    ),
    BeatSpec(
        beat_id="neural_network",
        section="model",
        role="model",
        label_en="Neural network",
        title_en="Neural network: layers of simple units",
        focus_en="A neural network is a flexible model",
        takeaway_en="Layers learn representations; weights and biases are the parameters adjusted during training.",
        composition="network",
        runs=(
            _run("scene-003", "seg-1", 2),
            _run("scene-003", "seg-1", 4),
            _run("scene-003", "seg-1", 6, 7, 8, 9),
        ),
    ),
    BeatSpec(
        beat_id="training",
        section="train",
        role="mechanism",
        label_en="Training loop",
        title_en="The training loop: batch, loss, update",
        focus_en="A small training loop makes the mechanics concrete",
        takeaway_en="One batch, one forward pass, one loss, one gradient, one update, then repeat.",
        composition="training_loop",
        runs=(
            _run("scene-003", "seg-1", 0),
            _run("scene-003", "seg-5", 0),
            _run("scene-003", "seg-2", 0),
            _run("scene-003", "seg-5", 1, 2, 3, 4, 5),
        ),
    ),
    BeatSpec(
        beat_id="gradient_descent",
        section="train",
        role="mechanism",
        label_en="Gradient descent",
        title_en="Gradient descent: follow the slope",
        focus_en="The learning rate controls the step size",
        takeaway_en="The gradient gives the direction; the learning rate decides how far to move, and both failure modes matter.",
        composition="gradient_descent",
        runs=(_run("scene-003", "seg-2", 2, 3, 4, 5, 6),),
    ),
    BeatSpec(
        beat_id="overfitting",
        section="train",
        role="resolution",
        label_en="Overfitting and generalization",
        title_en="Overfitting and generalization",
        focus_en="Generalization is the ability",
        takeaway_en="Validation loss is the honest signal; the goal is performance on data the model has not seen.",
        composition="loss_curve",
        runs=(
            _run("scene-003", "seg-4", 0, 1, 2),
            _run("scene-003", "seg-4", 3, 4, 5),
        ),
    ),
    BeatSpec(
        beat_id="leakage",
        section="evaluate",
        role="integrity",
        label_en="Data leakage",
        title_en="Data leakage: keep the test set unseen",
        focus_en="Data leakage occurs",
        takeaway_en="Split first, fit preprocessing on training data only, and never let test or future information enter training.",
        composition="leakage",
        runs=(
            _run("scene-003", "seg-4", 8),
            _run("scene-004", "seg-1", 3, 4),
            _run("scene-004", "seg-1", 6, 7, 8, 9),
        ),
    ),
    BeatSpec(
        beat_id="precision_recall",
        section="evaluate",
        role="metrics",
        label_en="Precision and recall",
        title_en="Precision, recall, and accuracy",
        focus_en="Precision is fifteen divided by twenty",
        takeaway_en="Each metric answers a different question about errors, and the metric choice follows the cost of each mistake.",
        composition="precision_recall",
        runs=(
            _run("scene-004", "seg-2", 3),
            _run("scene-004", "seg-5", 0, 1, 2, 3),
            _run("scene-004", "seg-2", 4, 5),
            _run("scene-004", "seg-5", 5, 6, 7),
        ),
    ),
    BeatSpec(
        beat_id="calibration",
        section="evaluate",
        role="resolution",
        label_en="Calibration",
        title_en="Calibration: probabilities versus reality",
        focus_en="Calibration asks whether predicted probabilities",
        takeaway_en="Ranking is not calibration; a model that says 0.9 should be right about 90 percent of the time.",
        composition="calibration",
        runs=(_run("scene-004", "seg-4", 7, 8, 9),),
    ),
    BeatSpec(
        beat_id="deployment",
        section="deploy",
        role="production",
        label_en="Deployment and monitoring",
        title_en="Deployment: a service under monitoring",
        focus_en="Deployment adds latency",
        takeaway_en="Deployment is a lifecycle: serve, log, monitor drift, detect decay, and retrain with validation and rollback.",
        composition="deployment",
        runs=(
            _run("scene-005", "seg-6", 0),
            _run("scene-005", "seg-4", 0, 1),
            _run("scene-005", "seg-6", 2),
            _run("scene-005", "seg-4", 3),
            _run("scene-005", "seg-6", 5, 6),
        ),
    ),
    BeatSpec(
        beat_id="closing",
        section="closing",
        role="closing",
        label_en="Conclusion",
        title_en="Conclusion: generalization in a changing world",
        focus_en="The goal is not a model that never changes",
        takeaway_en="The lesson closes on evidence, generalization, and a system that detects change and responds safely.",
        composition="workflow",
        runs=(
            _run("scene-005", "seg-4", 7),
            _run("scene-005", "seg-6", 7),
        ),
    ),
)

CASE_BY_BEAT: dict[str, str] = {
    "opening": "house",
    "dataset": "house",
    "data_collection": "house",
    "data_preprocessing": "house",
    "linear_regression": "house",
    "classification": "house_spam",
    "clustering": "customers",
    "neural_network": "model",
    "training": "model",
    "gradient_descent": "model",
    "overfitting": "model",
    "leakage": "split",
    "precision_recall": "spam",
    "calibration": "spam",
    "deployment": "service",
    "closing": "service",
}

NEW_AUDIO_DEPENDENCIES: tuple[dict[str, str], ...] = (
    {
        "id": "EN-N1",
        "purpose": "Exact spoken thesis (optional; existing hook carries it)",
        "text": "This lesson follows one question: can a model learn from examples and still work on data it has never seen?",
    },
    {
        "id": "EN-N2",
        "purpose": "Clustering → neural bridge",
        "text": "Clustering works without labels. When we have labels and a boundary too complex for a line, the neural network is one flexible model family to try.",
    },
    {
        "id": "EN-N3",
        "purpose": "Threshold gloss",
        "text": "The model flags an email when its score passes a cutoff, and changing that cutoff trades precision for recall.",
    },
    {
        "id": "EN-N4",
        "purpose": "Precision → calibration bridge",
        "text": "Precision and recall judge the decisions at that cutoff. But when the model says 0.9, is it right about ninety percent of the time?",
    },
    {
        "id": "EN-N5",
        "purpose": "Calibration → deployment bridge",
        "text": "Even an evaluated model is still a model in a notebook. Deployment is where it meets latency, traffic, privacy, and change.",
    },
    {
        "id": "EN-N6",
        "purpose": "Closing return",
        "text": "Generalization is working on data it has never seen; deployment adds a harder test, because the world changes.",
    },
)


def load_plan():
    return resolve_plan(ENGLISH_BEATS, SCENE_SET, case_by_beat=CASE_BY_BEAT)


__all__ = [
    "SCENE_SET",
    "ENGLISH_BEATS",
    "CASE_BY_BEAT",
    "NEW_AUDIO_DEPENDENCIES",
    "load_plan",
]
