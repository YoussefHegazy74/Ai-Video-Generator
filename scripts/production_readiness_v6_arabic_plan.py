"""Arabic-only Phase 4 narrative plan.

This plan uses only sentences that already exist in the approved 30-minute
Arabic source.  It deliberately does not include the Phase 3 new-audio lines;
those remain explicit dependencies in ``NEW_AUDIO_DEPENDENCIES``.

The plan is intentionally separate from ``production_readiness_v3_plan.py`` so
the V6 English path and its 42-row verified map stay reproducible.
"""

from __future__ import annotations

from pathlib import Path

from ai_video_generator.video.arabic_narrative import (
    BeatSpec,
    SentenceRef,
    resolve_plan,
)

ROOT = Path(__file__).resolve().parents[1]
SCENE_SET = (
    ROOT
    / "artifacts/final_videos/machine-learning-arabic-professional-v3/scene_set.json"
)


def _ref(scene: str, segment: str, index: int) -> SentenceRef:
    return SentenceRef(scene, segment, index)


def _run(scene: str, segment: str, *indices: int) -> tuple[SentenceRef, ...]:
    return tuple(_ref(scene, segment, index) for index in indices)


ARABIC_BEATS: tuple[BeatSpec, ...] = (
    BeatSpec(
        beat_id="opening",
        section="frame",
        role="opening",
        label_ar="الإطار",
        title_ar="هدف الدرس: من الأمثلة إلى التعميم",
        focus_ar="الـ Model مش بيحفظ بيت واحد",
        takeaway_ar="هنفهم إزاي الـ Model بيتعلم علاقة من الأمثلة، وليه لازم تنفع على بيت جديد.",
        composition="generalization",
        runs=(
            _run("scene-001", "seg-1", 0),
            _run("scene-001", "seg-2", 6),
            _run("scene-001", "seg-2", 7),
            _run("scene-001", "seg-1", 6),
            _run("scene-002", "seg-1", 1),
        ),
    ),
    BeatSpec(
        beat_id="dataset",
        section="data",
        role="definition",
        label_ar="الـ Dataset",
        title_ar="الـ Dataset: Samples وFeatures وLabels",
        focus_ar="الـ Dataset مجموعة من الأمثلة",
        takeaway_ar="الـ Dataset صفوف Samples، وكل Sample ليه Features وLabel.",
        composition="dataset",
        runs=(_run("scene-001", "seg-3", 0, 1, 2, 3, 4),),
    ),
    BeatSpec(
        beat_id="data_collection",
        section="data",
        role="workflow",
        label_ar="جمع البيانات",
        title_ar="من القرار إلى Dataset نضيف",
        focus_ar="اقسم لـ Training وValidation وTest",
        takeaway_ar="ابدأ بتعريف المشكلة، بعدين اجمع Data تمثل الاستخدام الحقيقي، واقسمها قبل أي Preprocessing.",
        composition="data_collection",
        runs=(
            _run("scene-003", "seg-1", 0, 1, 2, 3, 4),
            _run("scene-001", "seg-12", 1),
        ),
    ),
    BeatSpec(
        beat_id="data_preprocessing",
        section="data",
        role="procedure",
        label_ar="تجهيز البيانات",
        title_ar="الـ Preprocessing: نظّف الجدول قبل الـ Modeling",
        focus_ar="القيم الناقصة والـ Outliers",
        takeaway_ar="افحص المصدر، عالج القيم الناقصة والـ Outliers، ووثّق كل خطوة قبل أي Modeling.",
        composition="preprocessing",
        runs=(
            _run("scene-001", "seg-11", 2),
            _run("scene-001", "seg-11", 5, 6, 7),
        ),
    ),
    BeatSpec(
        beat_id="linear_regression",
        section="model",
        role="definition",
        label_ar="الانحدار الخطي",
        title_ar="الـ Linear Regression: اتعلم الاتجاه",
        focus_ar="الـ Label هو سعر البيع",
        takeaway_ar="بنfit خط بسيط على صفوف التدريب، وبنقيس الغلط على صفوف الاختبار.",
        composition="regression",
        runs=(
            _run("scene-001", "seg-5", 2),
            _run("scene-001", "seg-7", 0, 1, 2, 3, 4, 5, 6),
        ),
    ),
    BeatSpec(
        beat_id="classification",
        section="model",
        role="definition",
        label_ar="التصنيف",
        title_ar="الـ Classification: اتعلم Boundary",
        focus_ar="الـ Classification بيتوقع فئة",
        takeaway_ar="لو الإجابة فئة مش رقم، الـ Model بيتعلم Boundary تفصل بين الفئات.",
        composition="classification",
        runs=(
            _run("scene-001", "seg-5", 4),
            _run("scene-001", "seg-5", 3),
            _run("scene-001", "seg-5", 5, 6, 7, 8),
        ),
    ),
    BeatSpec(
        beat_id="clustering",
        section="model",
        role="contrast",
        label_ar="التجميع",
        title_ar="الـ Clustering: مجموعات من غير Labels",
        focus_ar="الـ Clustering بيجمع Samples متشابهة",
        takeaway_ar="لما مفيش Labels، الـ Clustering بيدور على Structure، والمحلل هو اللي بيفسر المجموعات.",
        composition="clustering",
        runs=(_run("scene-001", "seg-6", 0, 1, 2, 3, 4),),
    ),
    BeatSpec(
        beat_id="neural_network",
        section="model",
        role="model",
        label_ar="الشبكة العصبية",
        title_ar="الـ Neural Network: Layers من وحدات بسيطة",
        focus_ar="الـ Neural Network Model مرن",
        takeaway_ar="الطبقات بتتعلم تمثيلات، والـ Weights والـ Bias هما الـ Parameters اللي بتتعدل بالتدريب.",
        composition="network",
        runs=(_run("scene-002", "seg-1", 3, 4, 5, 6, 7, 8, 9),),
    ),
    BeatSpec(
        beat_id="training",
        section="train",
        role="mechanism",
        label_ar="حلقة التدريب",
        title_ar="الـ Training Loop: Batch وLoss وUpdate",
        focus_ar="الـ Optimizer بيعدل كل Weight",
        takeaway_ar="Batch واحدة، Forward وLoss وGradient وUpdate، وبعدين نكرر.",
        composition="training_loop",
        runs=(
            _run("scene-002", "seg-5", 0),
            _run("scene-002", "seg-2", 0),
            _run("scene-002", "seg-2", 8),
            _run("scene-002", "seg-5", 1, 2, 3, 4, 5),
        ),
    ),
    BeatSpec(
        beat_id="gradient_descent",
        section="train",
        role="mechanism",
        label_ar="التدرج",
        title_ar="الـ Gradient Descent: اتبع الميل",
        focus_ar="الـ Learning Rate بتحدد حجم الخطوة",
        takeaway_ar="الـ Gradient بيقول الاتجاه، والـ Learning Rate بتقول الخطوة: كبيرة أوي تتباعد، وصغيرة أوي تبطأ.",
        composition="gradient_descent",
        runs=(_run("scene-002", "seg-2", 2, 3, 4, 5, 6, 7),),
    ),
    BeatSpec(
        beat_id="overfitting",
        section="train",
        role="resolution",
        label_ar="الإفراط والتعميم",
        title_ar="الـ Overfitting والـ Generalization",
        focus_ar="الـ Generalization هي القدرة",
        takeaway_ar="الـ Validation Loss هي الإشارة الصادقة، والهدف هو التعميم على Data جديدة.",
        composition="loss_curve",
        runs=(
            _run("scene-002", "seg-3", 0),
            _run("scene-002", "seg-4", 0, 1, 2, 3, 4, 5),
        ),
    ),
    BeatSpec(
        beat_id="leakage",
        section="evaluate",
        role="integrity",
        label_ar="تسريب البيانات",
        title_ar="الـ Leakage: بيانات المستقبل تدخل التدريب",
        focus_ar="الـ Data Leakage بيحصل",
        takeaway_ar="الـ Test Set بيتستخدم مرة واحدة، والـ Pipeline النضيف بيقسم الأول ويتعلم الـ Preprocessing من التدريب بس.",
        composition="leakage",
        runs=(
            _run("scene-002", "seg-4", 8),
            _run("scene-002", "seg-9", 4, 5, 6, 7, 8),
        ),
    ),
    BeatSpec(
        beat_id="precision_recall",
        section="evaluate",
        role="metrics",
        label_ar="الدقة والاستدعاء",
        title_ar="الـ Precision والـ Recall والـ Accuracy",
        focus_ar="الـ Precision = 15",
        takeaway_ar="كل Metric بيسأل سؤال مختلف عن نوع الغلط، واختيارها قرار منتج.",
        composition="precision_recall",
        runs=(_run("scene-002", "seg-10", 0, 1, 2, 3, 4, 5, 6, 7),),
    ),
    BeatSpec(
        beat_id="calibration",
        section="evaluate",
        role="resolution",
        label_ar="المعايرة",
        title_ar="الـ Calibration: الاحتمالات مقابل الواقع",
        focus_ar="Model بيقول 0.9",
        takeaway_ar="الـ Ranking مش كفاية؛ لازم نتأكد إن الاحتمال اللي الـ Model بيقوله بيطابق الواقع.",
        composition="calibration",
        runs=(_run("scene-002", "seg-11", 0, 1, 2, 3, 4),),
    ),
    BeatSpec(
        beat_id="deployment",
        section="deploy",
        role="production",
        label_ar="النشر والمراقبة",
        title_ar="النشر: خدمة تحت المراقبة",
        focus_ar="النشر بيضيف Latency",
        takeaway_ar="النشر مش آخر خطوة؛ راقب الـ Data والـ Drift، وجهّز Retraining وRollback.",
        composition="deployment",
        runs=(_run("scene-003", "seg-4", 0, 1, 2, 3, 4),),
    ),
    BeatSpec(
        beat_id="closing",
        section="closing",
        role="closing",
        label_ar="الخلاصة",
        title_ar="الخلاصة: من الفكرة إلى التعميم",
        focus_ar="التقييم على Data جديدة",
        takeaway_ar="الدرس كله بيرجع لسؤال واحد: هل الـ Model بيتعمم على Data ما شفهاش؟",
        composition="workflow",
        runs=(
            _run("scene-003", "seg-6", 0),
            _run("scene-003", "seg-6", 5),
            _run("scene-003", "seg-6", 6),
            _run("scene-003", "seg-6", 10),
        ),
    ),
)

CASE_BY_BEAT: dict[str, str] = {
    "opening": "house",
    "dataset": "house",
    "data_collection": "house",
    "data_preprocessing": "house",
    "linear_regression": "house",
    "classification": "house",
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

# These are genuine new-audio items from Phase 3.  They are not in this plan
# and must not be claimed as recorded.  The Phase 4 cut works without them by
# using the existing approved sentences plus visual section/definition cards.
NEW_AUDIO_DEPENDENCIES: tuple[dict[str, str], ...] = (
    {
        "id": "AR-N1",
        "purpose": "Exact spoken thesis (optional; the opening now uses the existing generalization thesis)",
        "text": "الدرس ده كله بيجاوب على سؤال واحد: هل الـ Model يقدر يتعلم من الأمثلة، ويفضل شغال على بيانات ما شفهاش؟",
    },
    {
        "id": "AR-N2",
        "purpose": "Classification → clustering bridge",
        "text": "بس مش كل المشاكل ليها Labels؛ ساعات الهدف نفسه إننا نكتشف مجموعات من غير ما نحدد الإجابة مقدمًا.",
    },
    {
        "id": "AR-N3",
        "purpose": "Clustering → neural bridge",
        "text": "الـ Clustering بيشتغل من غير Labels. لكن لما يكون عندنا Labels وBoundary معقد، فيه أكتر من Model مرن؛ واحد منهم الـ Neural Network.",
    },
    {
        "id": "AR-N4",
        "purpose": "Precision definition",
        "text": "الـ Precision بتجاوب على سؤال: من كل الإيميلات اللي قلنا عليها Spam، كام واحد كان Spam فعلاً؟",
    },
    {
        "id": "AR-N5",
        "purpose": "Recall definition",
        "text": "الـ Recall بتجاوب على سؤال: من كل الإيميلات اللي كانت Spam فعلاً، كام واحد لقيناه؟",
    },
    {
        "id": "AR-N5b",
        "purpose": "Threshold gloss",
        "text": "الـ Model بيحكم إن الإيميل Spam لما الـ Score يعدي حد معين، وتغيير الحد ده بيغيّر الـ Precision والـ Recall.",
    },
    {
        "id": "AR-N6",
        "purpose": "Metrics → calibration bridge (ranking and calibration definition)",
        "text": "الـ Precision والـ Recall بيحكموا على القرارات عند حد معين. والـ Ranking معناه ترتيب الأمثلة حسب الـ Score. لكن الـ Calibration بتسأل سؤال تاني: لما الـ Model يقول 0.9، هل هو صح في 90% من الحالات؟",
    },
    {
        "id": "AR-N7",
        "purpose": "Calibration → deployment bridge",
        "text": "حتى لو الـ Model اتقيّم، لسه Model في Notebook. النشر هو اللي بيحطه قدام مستخدمين حقيقيين، بتأخير وترافيك وخصوصية وتغيّر.",
    },
)


def load_plan():
    return resolve_plan(ARABIC_BEATS, SCENE_SET, case_by_beat=CASE_BY_BEAT)


__all__ = [
    "SCENE_SET",
    "ARABIC_BEATS",
    "CASE_BY_BEAT",
    "NEW_AUDIO_DEPENDENCIES",
    "load_plan",
]
