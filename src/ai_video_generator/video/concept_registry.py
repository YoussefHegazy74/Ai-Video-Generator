"""Concept-driven visual composition selection.

The registry is deliberately separate from rendering. It maps the educational
meaning of a narration beat to a composition family that has the right visual
objects and relationships, rather than falling back to a universal diagram.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ConceptDefinition:
    concept_id: str
    label: str
    family: str
    composition: str
    purpose: str
    required_objects: tuple[str, ...]
    relationships: tuple[str, ...]
    patterns: tuple[str, ...]

    def matches(self, text: str) -> bool:
        lowered = text.casefold()
        for pattern in self.patterns:
            needle = pattern.casefold()
            if any("\u0600" <= char <= "\u06ff" for char in needle):
                if needle in lowered:
                    return True
            elif re.search(
                rf"(?<![a-z0-9]){re.escape(needle)}(?![a-z0-9])",
                lowered,
            ):
                return True
        return False


# More specific concepts come first. A broad concept must not swallow a
# specific metric, diagnostic, or lifecycle statement.
CONCEPTS: tuple[ConceptDefinition, ...] = (
    ConceptDefinition(
        "data_collection", "Data collection", "data",
        "data_collection",
        "Show multiple sources being gathered into one dataset.",
        ("source cards", "collection arrows", "dataset table"),
        ("sources feed the dataset", "collection combines records"),
        ("collect the data", "collect data", "collect representative data", "gather", "data sources", "records from", "sensors",
         "نجمع البيانات", "المصادر", "نجمع", "نسجل البيانات"),
    ),
    ConceptDefinition(
        "data_preprocessing", "Data preprocessing", "data",
        "preprocessing",
        "Show raw imperfections becoming a cleaned, consistent dataset.",
        ("raw table", "missing values", "cleaning operations", "clean table"),
        ("raw data has defects", "cleaning transforms the table"),
        ("preprocess", "preprocessing", "clean the data", "missing value", "impute",
         "normalize", "normalise", "outlier", "inconsistent", "تنظيف", "ناقصة",
         "القيم الناقصة", "معالجة البيانات", "تطبيع"),
    ),
    ConceptDefinition(
        "feature_engineering", "Feature engineering", "data",
        "feature_engineering",
        "Show original variables being transformed into new useful features.",
        ("raw variables", "transformation cards", "derived features"),
        ("raw variables transform into derived features", "features encode domain knowledge"),
        ("feature engineering", "derive a feature", "derived feature", "interaction feature",
         "polynomial feature", "ratio feature", "استخراج features", "هندسة الميزات",
         "ميزة جديدة", "نشتق"),
    ),
    ConceptDefinition(
        "precision_recall", "Precision, recall, and F1", "evaluation",
        "precision_recall",
        "Highlight the confusion-matrix cells behind each metric and show the formula.",
        ("TP cell", "FP cell", "FN cell", "precision formula", "recall formula"),
        ("precision uses TP and FP", "recall uses TP and FN", "F1 balances both"),
        ("precision", "recall", "f1", "false positive", "false negative",
         "الدقة", "الاستدعاء", "إنذار خاطئ", "سبام فائت"),
    ),
    ConceptDefinition(
        "confusion_matrix", "Confusion matrix", "evaluation",
        "confusion_matrix",
        "Build actual/predicted dimensions and the four outcomes.",
        ("actual axis", "predicted axis", "TP", "FP", "FN", "TN"),
        ("rows are actual", "columns are predicted", "four outcomes"),
        ("confusion matrix", "true positive", "true negative",
         "مصفوفة الارتباك", "مصفوفة الالتباس"),
    ),
    ConceptDefinition(
        "calibration", "Calibration", "evaluation",
        "calibration",
        "Compare predicted confidence with observed frequency.",
        ("confidence buckets", "observed frequency", "ideal diagonal", "gap"),
        ("confidence should match frequency", "ranking differs from calibration"),
        ("calibration", "reliability diagram", "predicted probability",
         "المعايرة", "الكاليبريشن", "الاحتمال المتوقع"),
    ),
    ConceptDefinition(
        "evaluation_metrics", "Evaluation metrics", "evaluation",
        "metrics",
        "Compare metric definitions and what each error question measures.",
        ("metric labels", "bars or values", "data scope note"),
        ("each metric answers a different question", "metric choice follows error cost"),
        ("metric", "accuracy", "mae", "mse", "rmse", "mean absolute error",
         "مقياس", "مقاييس", "دقة", "متوسط الخطأ"),
    ),
    ConceptDefinition(
        "generalization", "Generalization", "evaluation",
        "generalization",
        "Show performance on seen versus unseen examples and the generalization gap.",
        ("training examples", "unseen examples", "performance bars", "gap"),
        ("training performance can be optimistic", "unseen performance is the test"),
        ("generalization", "generalisation", "unseen data", "unseen example",
         "generalize", "التعميم", "بيانات جديدة", "لم تشاهدها"),
    ),
    ConceptDefinition(
        "leakage", "Data leakage", "data",
        "leakage",
        "Show future or test information improperly entering training.",
        ("training pipeline", "test/future data", "leak path", "warning"),
        ("test data must not enter training", "future information inflates scores"),
        ("leakage", "leak", "future information", "test data enters",
         "تسريب", "Leakage", "بيانات المستقبل"),
    ),
    ConceptDefinition(
        "overfitting", "Overfitting and underfitting", "training",
        "loss_curve",
        "Show training and validation curves for underfit, good fit, and overfit.",
        ("axes", "training curve", "validation curve", "fit labels"),
        ("validation loss exposes overfitting", "training loss alone is not enough"),
        ("overfit", "overfitting", "underfit", "underfitting", "validation loss", "training curve", "generalization gap",
         "إفراط", "تقصير", "Validation Loss", "منحنى التدريب"),
    ),
    ConceptDefinition(
        "gradient_descent", "Gradient descent", "training",
        "gradient_descent",
        "Show a loss surface and parameter steps moving toward a minimum.",
        ("loss valley", "parameter points", "step arrows", "minimum"),
        ("gradient points downhill", "learning rate controls step size"),
        ("gradient descent", "learning rate", "loss surface", "downhill",
         "التدرج", "معدل التعلم", "Loss Surface", "الوادي"),
    ),
    ConceptDefinition(
        "training", "Training loop", "training",
        "training_loop",
        "Show a repeated batch → forward → loss → backward → update cycle.",
        ("batch", "forward pass", "loss", "gradient", "weight update", "repeat arrow"),
        ("training iterates over batches", "gradients update weights"),
        ("training is the process", "training loop", "forward pass", "backprop",
         "weight update", "التدريب", "Training Loop", "تعديل الأوزان"),
    ),
    ConceptDefinition(
        "neural_network", "Neural network", "model",
        "network",
        "Show input, hidden, and output layers with progressive connections.",
        ("input layer", "hidden layers", "output layer", "connections", "activation"),
        ("features enter the input layer", "hidden layers learn patterns", "output is prediction"),
        ("neural network", "hidden layer", "activation function", "weights", "neuron", "neural",
         "شبكة عصبية", "طبقات مخفية", "أوزان", "انحياز"),
    ),
    ConceptDefinition(
        "linear_regression", "Linear regression", "model",
        "regression",
        "Show observations, a fitted line, predictions, and residuals.",
        ("scatter points", "axes", "regression line", "residuals", "prediction"),
        ("the line minimizes error", "residuals are prediction errors"),
        ("linear regression", "regression line", "residual", "continuous number",
         "انحدار خطي", "خط الانحدار", "البواقي", "رقم مستمر"),
    ),
    ConceptDefinition(
        "classification", "Classification", "model",
        "classification",
        "Show classes, a decision boundary, and a new example being assigned.",
        ("class A points", "class B points", "decision boundary", "new example"),
        ("the boundary separates classes", "the new example receives a class"),
        ("classification", "classifier", "decision boundary", "class label",
         "تصنيف", "المصنف", "حد القرار", "فئة"),
    ),
    ConceptDefinition(
        "clustering", "Clustering", "model",
        "clustering",
        "Show unlabeled points forming groups with centers or boundaries.",
        ("unlabeled points", "cluster groups", "centers", "group labels"),
        ("similar points form groups", "clusters are structure without labels"),
        ("clustering", "cluster", "centroid", "customer segment",
         "تجميع", "مجموعات", "العملاء"),
    ),
    ConceptDefinition(
        "recommendation", "Recommendation", "model",
        "recommend",
        "Show a user and items producing a ranked recommendation.",
        ("user", "item cards", "interaction signals", "ranked recommendation"),
        ("user history and item signals rank items", "the output is a recommendation"),
        ("recommend", "recommender", "recommendation", "توصية", "نظام التوصية"),
    ),
    ConceptDefinition(
        "inference", "Inference", "deployment",
        "inference",
        "Show requests entering a trained model and predictions leaving a service.",
        ("request", "trained model", "prediction", "latency"),
        ("inference uses a trained model", "a request produces a prediction"),
        ("inference", "predict on new", "new request", "استنتاج", "توقع جديد"),
    ),
    ConceptDefinition(
        "deployment", "Deployment and monitoring", "deployment",
        "deployment",
        "Show a model integrated into a service with traffic, monitoring, drift, and retraining.",
        ("service", "requests", "predictions", "monitoring", "drift", "retrain"),
        ("deployment serves predictions", "monitoring detects drift", "retraining is controlled"),
        ("deploy", "deployment", "production", "latency", "monitoring", "drift",
         "النشر", "الإنتاج", "المراقبة", "انحراف"),
    ),
    ConceptDefinition(
        "bias", "Bias and subgroup performance", "evaluation",
        "subgroup_gap",
        "Show aggregate performance hiding a weaker subgroup.",
        ("aggregate bar", "subgroup bars", "gap annotation"),
        ("aggregate scores can hide subgroup harm", "compare subgroups"),
        ("bias can enter", "subgroup", "fairness", "تحيز", "مجموعة فرعية", "العدالة"),
    ),
    ConceptDefinition(
        "spam", "Spam classification", "model",
        "spam",
        "Show email features feeding a spam classifier and verdict.",
        ("email card", "feature chips", "classifier", "verdict"),
        ("email features feed the classifier", "the verdict is spam or not spam"),
        ("spam filter", "spam email", "email spam", "spam classifier", "سبام", "فلتر"),
    ),
    ConceptDefinition(
        "dataset", "Dataset", "data",
        "dataset",
        "Show a table of samples, feature columns, and the label column.",
        ("table", "rows", "feature columns", "label column"),
        ("rows are samples", "columns are features", "answer is the label"),
        ("dataset", "data set", "sample", "feature", "label", "table",
         "بيانات", "ميزة", "تسمية", "عينة", "جدول"),
    ),
    ConceptDefinition(
        "code", "Code demonstration", "code",
        "code",
        "Show code lines and execution output in sequence.",
        ("code lines", "current line highlight", "output"),
        ("load data", "fit model", "predict"),
        ("python", "scikit", "sklearn", "fit(", "predict(", "كود", "بايثون"),
    ),
    ConceptDefinition(
        "model_selection", "Model selection", "workflow",
        "comparison",
        "Compare candidate models using validation evidence.",
        ("candidate cards", "validation evidence", "selection"),
        ("use validation to choose", "do not choose by complexity"),
        ("choose the model", "model selection", "baseline", "candidate model",
         "اختيار الموديل", "Baseline"),
    ),
    ConceptDefinition(
        "workflow", "Workflow", "workflow",
        "workflow",
        "Show a meaningful sequence of stages from problem to deployment.",
        ("stage cards", "arrows", "feedback"),
        ("stages have prerequisites", "monitoring feeds retraining"),
        ("workflow", "pipeline", "سير العمل", "خط الأنابيب", "Workflow"),
    ),
    ConceptDefinition(
        "house_price", "House-price regression", "model",
        "house",
        "Show property features feeding a regression estimate.",
        ("property", "feature cards", "model", "price"),
        ("features feed the model", "the price is an estimate"),
        ("house price", "sale price", "property", "سعر البيت", "العقار", "بيت"),
    ),
)

FALLBACK = ConceptDefinition(
    "unsupported_concept",
    "Unsupported concept",
    "unsupported",
    "unsupported",
    "No concept-specific visual is registered; report instead of inventing one.",
    (),
    (),
    (),
)


_PRIORITY_IDS = (
    "leakage",
    "confusion_matrix",
    "evaluation_metrics",
    "precision_recall",
    "spam",
    "house_price",
    "data_collection",
    "data_preprocessing",
    "feature_engineering",
    "overfitting",
    "gradient_descent",
    "neural_network",
    "linear_regression",
    "classification",
    "clustering",
    "recommendation",
    "inference",
    "deployment",
    "generalization",
    "bias",
    "dataset",
    "code",
    "model_selection",
    "workflow",
)


def classify_concept(text: str) -> ConceptDefinition | None:
    """Return the first concept whose specific patterns match the beat."""
    ordered = []
    by_id = {concept.concept_id: concept for concept in CONCEPTS}
    for concept_id in _PRIORITY_IDS:
        concept = by_id.get(concept_id)
        if concept is not None:
            ordered.append(concept)
    ordered.extend(concept for concept in CONCEPTS if concept not in ordered)
    for concept in ordered:
        if concept.matches(text):
            return concept
    return None


def concept_by_id(concept_id: str) -> ConceptDefinition | None:
    return next((item for item in CONCEPTS if item.concept_id == concept_id), None)


__all__ = [
    "CONCEPTS",
    "FALLBACK",
    "ConceptDefinition",
    "classify_concept",
    "concept_by_id",
]
