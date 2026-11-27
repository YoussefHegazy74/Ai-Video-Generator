"""Teaching plan for the concept-visual-diversity pilot v2.

Every spoken beat is an actual sentence from the approved Machine Learning
narration. The pilot re-cuts those approved sentences into a three-beat teaching
unit; it does not synthesize new narration. The visual cues and takeaways are
authored summaries grounded in the same approved content.

English and Egyptian Arabic are pedagogical equivalents: the same concept,
mechanism, and takeaway, using the approved wording in each language.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SourceRef:
    scene_id: str
    segment_id: str
    marker: str


@dataclass(frozen=True, slots=True)
class ConceptLesson:
    concept_id: str
    label_en: str
    label_ar: str
    title_en: str
    title_ar: str
    phases_en: tuple[str, str, str]
    phases_ar: tuple[str, str, str]
    takeaway_en: str
    takeaway_ar: str
    sentences_en: tuple[str, str, str]
    sentences_ar: tuple[str, str, str]
    source_en: tuple[SourceRef, SourceRef, SourceRef]
    source_ar: tuple[SourceRef, SourceRef, SourceRef]
    terms_en: tuple[str, ...]
    terms_ar: tuple[str, ...]
    visual_type: str = "concept"

    def title(self, language: str) -> str:
        return self.title_ar if language == "ar-EG" else self.title_en

    def phases(self, language: str) -> tuple[str, str, str]:
        return self.phases_ar if language == "ar-EG" else self.phases_en

    def takeaway(self, language: str) -> str:
        return self.takeaway_ar if language == "ar-EG" else self.takeaway_en

    def sentences(self, language: str) -> tuple[str, str, str]:
        return self.sentences_ar if language == "ar-EG" else self.sentences_en

    def sources(self, language: str) -> tuple[SourceRef, SourceRef, SourceRef]:
        return self.source_ar if language == "ar-EG" else self.source_en

    def terms(self, language: str) -> tuple[str, ...]:
        return self.terms_ar if language == "ar-EG" else self.terms_en

    def label(self, language: str) -> str:
        return self.label_ar if language == "ar-EG" else self.label_en


def _en(scene: str, segment: str, *markers: str) -> tuple[SourceRef, SourceRef, SourceRef]:
    return tuple(
        SourceRef(scene, segment, marker) for marker in markers
    )  # type: ignore[return-value]


def _ar(scene: str, segment: str, *markers: str) -> tuple[SourceRef, SourceRef, SourceRef]:
    return tuple(
        SourceRef(scene, segment, marker) for marker in markers
    )  # type: ignore[return-value]


CONCEPTS: tuple[ConceptLesson, ...] = (
    ConceptLesson(
        "dataset",
        "Dataset",
        "الـ Dataset",
        "Dataset: samples, features, and labels",
        "الـ Dataset: Samples وFeatures وLabels",
        ("Rows are samples", "Columns are features", "The label is the answer"),
        ("الصفوف Samples", "الأعمدة Features", "الإجابة هي Label"),
        "Name the label before choosing the task.",
        "سمّي الـ Label قبل ما تختار الـ Task.",
        (
            "A dataset is a collection of examples.",
            "Each example is a sample, and each sample is described by features.",
            "A label is the answer we want to predict, such as the price or whether an email is spam.",
        ),
        (
            "الـ Dataset مجموعة من الأمثلة.",
            "كل مثال اسمه Sample، وكل Sample بيوصفها Features.",
            "الـ Label هي الإجابة اللي عايزين نتوقعها، زي السعر أو إذا كان الإيميل Spam ولا لأ.",
        ),
        _en(
            "scene-001",
            "seg-3",
            "A dataset is a collection of examples.",
            "Each example is a sample",
            "A label is the answer",
        ),
        _ar(
            "scene-001",
            "seg-3",
            "الـ Dataset مجموعة",
            "كل مثال اسمه Sample",
            "الـ Label هي الإجابة",
        ),
        ("dataset", "sample", "feature", "label"),
        ("Dataset", "Sample", "Feature", "Label"),
        "concept",
    ),
    ConceptLesson(
        "data_collection",
        "Data collection",
        "جمع البيانات",
        "Data collection: from the decision to a dataset",
        "جمع البيانات: من القرار لـ Dataset",
        ("Start from the decision", "Collect representative data", "Inspect labels and gaps"),
        ("ابدأ من القرار", "اجمع بيانات ممثلة", "افحص الـ Labels"),
        "A biased sample makes the same mistake larger.",
        "عينة متحيزة = نفس الغلط أكبر.",
        (
            "Decide what the model will predict, who will use the prediction, and what errors are acceptable.",
            "Collect data that match the real use case.",
            "Inspect the data, correct obvious label errors, and record ambiguous cases.",
        ),
        (
            "حدد الـ Model هيتوقع إيه، مين هيستخدم التوقع، وإيه الأخطاء المقبولة.",
            "اجمع Data تمثل الاستخدام الحقيقي.",
            "افحص الـ Data، صحح أخطاء الـ Labels الواضحة، وسجل الحالات الغامضة.",
        ),
        _en(
            "scene-005",
            "seg-1",
            "Decide what the model will predict",
            "Collect data that match",
            "Inspect the data, correct",
        ),
        _ar(
            "scene-003",
            "seg-1",
            "حدد الـ Model هيتوقع",
            "اجمع Data تمثل",
            "افحص الـ Data، صحح",
        ),
        ("sources", "records", "dataset", "labels"),
        ("المصادر", "السجلات", "Dataset", "Labels"),
        "workflow",
    ),
    ConceptLesson(
        "data_preprocessing",
        "Data preprocessing",
        "تجهيز البيانات",
        "Preprocessing: clean the table before modeling",
        "الـ Preprocessing: نظّف الجدول قبل الـ Modeling",
        ("Labels can be wrong", "Features can be missing", "Data quality matters"),
        ("Labels ممكن تكون غلط", "Features ممكن تكون ناقصة", "جودة البيانات مهمة"),
        "Clean the table, not the truth.",
        "نضّف الجدول من غير ما تغير معناه.",
        (
            "Labels can be wrong or ambiguous.",
            "Features can be missing or measured differently across sites.",
            "Data quality and bias deserve as much attention as model architecture.",
        ),
        (
            "جمع الـ Labels مكلف، وأحياناً أغلى من الـ Model نفسه.",
            "القيم الناقصة والـ Outliers لازم يتعالجوا قبل التدريب، مش بعده.",
            "عشان كده بنبدأ بفحص البيانات ونوثق مصادرها قبل أي Modeling.",
        ),
        _en(
            "scene-004",
            "seg-4",
            "Labels can be wrong",
            "Features can be missing",
            "Data quality and bias",
        ),
        _ar(
            "scene-001",
            "seg-11",
            "جمع الـ Labels مكلف",
            "القيم الناقصة والـ Outliers",
            "عشان كده بنبدأ بفحص",
        ),
        ("preprocessing", "missing values", "duplicates", "scale"),
        ("Preprocessing", "القيم الناقصة", "Outliers", "Scale"),
        "workflow",
    ),
    ConceptLesson(
        "leakage",
        "Data leakage",
        "تسريب البيانات",
        "Leakage: future data enters training",
        "الـ Leakage: بيانات المستقبل تدخل التدريب",
        ("Test or future data", "A hidden shortcut", "Split first, fit on train"),
        ("Test أو المستقبل", "Shortcut مخفي", "اقسم الأول"),
        "No test information in the transform.",
        "مفيش معلومة من الـ Test في التحويل.",
        (
            "Data leakage occurs when information from the test set or the future enters training.",
            "Scaling features before splitting, using a patient's later records to predict an earlier outcome, or including an identifier correlated with the label can create leakage.",
            "A clean pipeline splits first, fits preprocessing on training data only, and applies the frozen transformation to validation and test data.",
        ),
        (
            "الـ Data Leakage بيحصل لما معلومات من الـ Test أو من المستقبل تدخل التدريب.",
            "لو عملت Scaling قبل الـ Split، أو استخدمت سجلات المريض اللاحقة لتوقع نتيجة سابقة، أو دخلت Identifier مرتبط بالـ Label، ممكن يحصل Leakage.",
            "الـ Pipeline النضيف بيقسم الأول، يfit الـ Preprocessing على التدريب بس، ويطبق التحويل المجمد على Validation وTest.",
        ),
        _en(
            "scene-004",
            "seg-1",
            "Data leakage occurs",
            "Scaling features before splitting",
            "A clean pipeline splits first",
        ),
        _ar(
            "scene-002",
            "seg-9",
            "الـ Data Leakage بيحصل",
            "لو عملت Scaling",
            "الـ Pipeline النضيف",
        ),
        ("leakage", "split", "preprocessing", "test set"),
        ("Leakage", "Split", "Preprocessing", "Test"),
        "workflow",
    ),
    ConceptLesson(
        "linear_regression",
        "Linear regression",
        "الانحدار الخطي",
        "Linear regression: fit the trend",
        "الـ Linear Regression: اتعلم الاتجاه",
        ("Predict a number", "Fit a line", "Real data contain noise"),
        ("توقع رقم", "fit خط", "الداتا فيها Noise"),
        "Learn the trend, not every point.",
        "اتعلم الاتجاه، مش كل نقطة.",
        (
            "Regression predicts a continuous number, such as a house price, a temperature, or a delivery time.",
            "A regression model might learn a line or curve that maps house size and location to price.",
            "The line will not pass through every training point, because real data contain noise.",
        ),
        (
            "الـ Regression بيتوقع رقم مستمر، زي سعر بيت أو درجة حرارة أو وقت توصيل.",
            "الـ Regression Model ممكن يتعلم Line أو Curve بتربط مساحة البيت ومكانه بالسعر.",
            "الخط مش هيمشي على كل نقطة تدريب لأن الداتا فيها Noise، والهدف إنه يلتقط الاتجاه اللي ينفع لبيوت جديدة.",
        ),
        _en(
            "scene-002",
            "seg-1",
            "Regression predicts a continuous number",
            "A regression model might learn a line",
            "The line will not pass",
        ),
        _ar(
            "scene-001",
            "seg-5",
            "الـ Regression بيتوقع رقم مستمر",
            "الـ Regression Model ممكن",
            "الخط مش هيمشي",
        ),
        ("regression", "line", "residuals", "prediction"),
        ("Regression", "خط", "Residuals", "Prediction"),
        "chart",
    ),
    ConceptLesson(
        "classification",
        "Classification",
        "التصنيف",
        "Classification: learn a boundary",
        "الـ Classification: اتعلم Boundary",
        ("Predict a category", "Learn a boundary", "The boundary has a shape"),
        ("فئة مش رقم", "Boundary تفصل", "شكل الـ Boundary"),
        "The boundary comes from examples.",
        "الـ Boundary بتتعلم من الأمثلة.",
        (
            "Classification predicts a category, such as spam or not spam, cat or dog, or a disease risk level.",
            "A classification model might learn a boundary that separates spam from ordinary email.",
            "The boundary can be a line, a curve, or a complex surface in a high-dimensional feature space.",
        ),
        (
            "الـ Classification بيتوقع فئة، زي Spam أو Not Spam، قطة أو كلب، أو مستوى خطر.",
            "الـ Classification Model ممكن يتعلم Boundary بتفصل الـ Spam عن الإيميل العادي.",
            "الـ Boundary ممكن تكون Line أو Curve أو Surface معقد في Feature Space عالي الأبعاد.",
        ),
        _en(
            "scene-002",
            "seg-1",
            "Classification predicts a category",
            "A classification model might learn a boundary",
            "The boundary can be a line",
        ),
        _ar(
            "scene-001",
            "seg-5",
            "الـ Classification بيتوقع فئة",
            "الـ Classification Model ممكن",
            "الـ Boundary ممكن تكون",
        ),
        ("classification", "boundary", "labels", "spam"),
        ("Classification", "Boundary", "Labels", "Spam"),
        "chart",
    ),
    ConceptLesson(
        "neural_network",
        "Neural network",
        "الشبكة العصبية",
        "Neural network: layers of simple units",
        "الـ Neural Network: Layers من وحدات بسيطة",
        ("Layers of units", "Forward pass", "Backpropagation"),
        ("طبقات من وحدات", "تمرير Forward", "رجوع Backprop"),
        "Layers learn representations, not rules.",
        "الطبقات بتتعلم تمثيلات، مش قواعد مكتوبة.",
        (
            "A neural network is a flexible model built from layers of simple units.",
            "A forward pass carries the input through the layers and produces an output.",
            "Backpropagation then carries the error backward and computes how each weight contributed to it.",
        ),
        (
            "الـ Neural Network Model مرن مبني من Layers من وحدات بسيطة.",
            "الـ Forward Pass بيمرر الـ Input خلال الطبقات ويطلع Output.",
            "الـ Backpropagation بيرجع الخطأ للخلف ويحسب كل Weight ساهم قد إيه في الخطأ.",
        ),
        _en(
            "scene-003",
            "seg-1",
            "A neural network is a flexible model",
            "A forward pass carries",
            "Backpropagation then carries",
        ),
        _ar(
            "scene-002",
            "seg-1",
            "الـ Neural Network Model مرن",
            "الـ Forward Pass",
            "الـ Backpropagation بيرجع",
        ),
        ("neural network", "layers", "weights", "activation"),
        ("Neural Network", "Layers", "Weights", "Activation"),
        "workflow",
    ),
    ConceptLesson(
        "training",
        "Training loop",
        "حلقة التدريب",
        "Training loop: batch, loss, update",
        "الـ Training Loop: Batch وLoss وUpdate",
        ("Start with weights", "Forward pass and loss", "Update every weight"),
        ("ابدأ بـ Weights", "Forward ثم Loss", "Optimizer يحدّث"),
        "One batch, one update, repeat.",
        "Batch واحدة، Update واحد، وكرر.",
        (
            "Start with random weights.",
            "Take one mini-batch, compute the forward pass, and compare the output with the labels using the loss.",
            "The optimiser updates each weight by a small step opposite the gradient.",
        ),
        (
            "ابدأ بـ Weights عشوائية.",
            "خد Mini-Batch، اعمل Forward Pass، وقارن الـ Output بالـ Labels باستخدام الـ Loss.",
            "الـ Optimizer بيعدل كل Weight بخطوة صغيرة عكس الـ Gradient.",
        ),
        _en(
            "scene-003",
            "seg-5",
            "Start with random weights",
            "Take one mini-batch",
            "The optimiser updates each weight",
        ),
        _ar(
            "scene-002",
            "seg-5",
            "ابدأ بـ Weights",
            "خد Mini-Batch",
            "الـ Optimizer بيعدل",
        ),
        ("training", "batch", "loss", "optimizer"),
        ("Training", "Batch", "Loss", "Optimizer"),
        "workflow",
    ),
    ConceptLesson(
        "gradient_descent",
        "Gradient descent",
        "التدرج",
        "Gradient descent: follow the slope",
        "الـ Gradient Descent: اتبع الميل",
        ("Compute the slope", "Choose the step size", "Too large or too small"),
        ("ميل الـ Loss", "حجم الخطوة", "كبيرة أوي؟"),
        "The gradient gives direction; the rate gives step size.",
        "الـ Gradient بيقول الاتجاه، والـ Learning Rate بتقول الخطوة.",
        (
            "Gradient descent computes the slope of the loss with respect to each parameter and moves the parameters in the downhill direction.",
            "The learning rate controls the step size.",
            "If it is too large, training can jump past a good region, oscillate, or diverge.",
        ),
        (
            "الـ Gradient Descent بيحسب ميل الـ Loss بالنسبة لكل Parameter، وبيحرك الـ Parameters في اتجاه الانخفاض.",
            "الـ Learning Rate بتحدد حجم الخطوة.",
            "لو كبيرة أوي، التدريب ممكن يتخطى منطقة كويسة، يتذبذب، أو يتباعد.",
        ),
        _en(
            "scene-003",
            "seg-2",
            "Gradient descent computes the slope",
            "The learning rate controls",
            "If it is too large",
        ),
        _ar(
            "scene-002",
            "seg-2",
            "الـ Gradient Descent بيحسب",
            "الـ Learning Rate بتحدد",
            "لو كبيرة أوي",
        ),
        ("gradient descent", "learning rate", "loss", "minimum"),
        ("Gradient Descent", "Learning Rate", "Loss", "Minimum"),
        "chart",
    ),
    ConceptLesson(
        "overfitting",
        "Overfitting and generalization",
        "الإفراط والتعميم",
        "Overfitting and generalization",
        "الـ Overfitting والـ Generalization",
        ("Memorizing training details", "Underfitting misses the pattern", "Test on unseen data"),
        ("الإفراط Overfitting", "التقصير Underfitting", "التعميم Generalization"),
        "Validation loss is the honest signal.",
        "Validation Loss هي الإشارة الصادقة.",
        (
            "Overfitting means learning details that are specific to the training examples but not to the underlying concept.",
            "Underfitting means the model is too simple or training is insufficient, so it misses the pattern in both training and validation data.",
            "Generalization is the ability to perform well on data the model has not seen.",
        ),
        (
            "الـ Overfitting معناه إن الـ Model بيتعلم تفاصيل خاصة بأمثلة التدريب مش بالمفهوم الحقيقي.",
            "الـ Underfitting معناه إن الـ Model بسيط أوي أو التدريب مش كفاية، فبيفوته الـ Pattern في التدريب والـ Validation.",
            "الـ Generalization هي القدرة على الأداء الكويس على Data ما شفهاش.",
        ),
        _en(
            "scene-003",
            "seg-4",
            "Overfitting means learning details",
            "Underfitting means the model",
            "Generalization is the ability",
        ),
        _ar(
            "scene-002",
            "seg-4",
            "الـ Overfitting معناه",
            "الـ Underfitting معناه",
            "الـ Generalization هي",
        ),
        ("overfitting", "underfitting", "generalization", "validation"),
        ("Overfitting", "Underfitting", "Generalization", "Validation"),
        "chart",
    ),
    ConceptLesson(
        "precision_recall",
        "Confusion matrix and precision/recall",
        "مصفوفة الارتباك والدقة والاستدعاء",
        "Precision, recall, and F1",
        "الـ Precision والـ Recall والـ F1",
        ("Precision", "Recall", "F1 and error cost"),
        ("الدقة Precision", "الاستدعاء Recall", "F1 والتكلفة"),
        "Match the metric to the cost of error.",
        "اختار الـ Metric حسب تكلفة الغلط.",
        (
            "Precision is fifteen divided by twenty, which is 0.75.",
            "Recall is fifteen divided by twenty-five real spam emails, which is 0.60.",
            "F1 balances precision and recall, but the product team may prefer higher recall if missing spam is costly, or higher precision if blocking a real message is worse.",
        ),
        (
            "الـ Precision = 15 ÷ 20 = 0.75.",
            "الـ Recall = 15 ÷ 25 = 0.60.",
            "الـ F1 بيوازن Precision وRecall، لكن فريق المنتج ممكن يفضل Recall أعلى لو تفويت Spam مكلف، أو Precision أعلى لو حجب رسالة حقيقية أسوأ.",
        ),
        _en(
            "scene-004",
            "seg-5",
            "Precision is fifteen divided",
            "Recall is fifteen divided",
            "F1 balances precision and recall",
        ),
        _ar(
            "scene-002",
            "seg-10",
            "الـ Precision = 15",
            "الـ Recall = 15",
            "الـ F1 بيوازن",
        ),
        ("confusion matrix", "precision", "recall", "f1"),
        ("Confusion Matrix", "Precision", "Recall", "F1"),
        "chart",
    ),
    ConceptLesson(
        "calibration",
        "Calibration",
        "المعايرة",
        "Calibration: probabilities versus reality",
        "الـ Calibration: الاحتمالات مقابل الواقع",
        ("Predicted vs observed", "0.9 means 90 percent", "Ranking is not calibration"),
        ("احتمال مقابل تكرار", "0.9 يعني 90%", "الترتيب مش Calibration"),
        "A good ranking is not a calibrated probability.",
        "Ranking كويس مش معناه Probability معايرة.",
        (
            "Calibration asks whether predicted probabilities match observed frequencies: a model that says 0.9 should be correct about 90 percent of the time among examples where it says 0.9.",
            "A model can rank examples well and still be poorly calibrated.",
            "When the probability itself drives a decision, calibration matters.",
        ),
        (
            "الـ Calibration سؤال مختلف عن الـ Ranking.",
            "Model بيقول 0.9 لازم يكون صح حوالي 90% من المرات بين الأمثلة اللي قال عليها 0.9.",
            "Model ممكن يرتب الأمثلة كويس لكن احتمالاته مش معايرة.",
        ),
        _en(
            "scene-004",
            "seg-4",
            "Calibration asks whether predicted",
            "A model can rank examples well",
            "When the probability itself",
        ),
        _ar(
            "scene-002",
            "seg-11",
            "الـ Calibration سؤال",
            "Model بيقول 0.9",
            "Model ممكن يرتب",
        ),
        ("calibration", "probability", "observed frequency", "reliability"),
        ("Calibration", "Probability", "التكرار الحقيقي", "Reliability"),
        "chart",
    ),
    ConceptLesson(
        "clustering",
        "Clustering",
        "التجميع",
        "Clustering: groups without labels",
        "الـ Clustering: مجموعات من غير Labels",
        ("No labels", "Customer example", "The analyst interprets"),
        ("من غير Labels", "مثال العملاء", "المحلل بيفسر"),
        "Clusters are a starting point, not a fact.",
        "الـ Clusters بداية للتحقيق، مش إجابة نهائية.",
        (
            "Clustering groups samples that are similar to one another.",
            "A company might group customers by purchase frequency and average spending, then design different services for each group.",
            "The analyst interprets the clusters and decides whether they are meaningful.",
        ),
        (
            "الـ Clustering بيجمع Samples متشابهة.",
            "شركة ممكن تجمع العملاء حسب تكرار الشراء ومتوسط الإنفاق، وبعدين تصمم خدمة مختلفة لكل Group.",
            "الخوارزمية مش عارفة أسماء المجموعات مقدماً؛ المحلل هو اللي بيفسر الـ Clusters ويقرر إذا كانت ذات معنى.",
        ),
        _en(
            "scene-002",
            "seg-3",
            "Clustering groups samples",
            "A company might group customers",
            "The analyst interprets",
        ),
        _ar(
            "scene-001",
            "seg-6",
            "الـ Clustering بيجمع",
            "شركة ممكن تجمع",
            "الخوارزمية مش عارفة",
        ),
        ("clustering", "groups", "customers", "similarity"),
        ("Clustering", "Groups", "العملاء", "Similarity"),
        "illustration",
    ),
    ConceptLesson(
        "deployment",
        "Deployment and monitoring",
        "النشر والمراقبة",
        "Deployment: a monitored service",
        "النشر: خدمة تحت المراقبة",
        ("Latency and traffic", "Data drifts", "Retrain and roll back"),
        ("Latency و Traffic", "البيانات بتتغير", "Retraining و Rollback"),
        "A deployed model is a monitored service.",
        "الـ Model المنشور خدمة مراقبة، مش Notebook.",
        (
            "Deployment adds latency, traffic, privacy, and monitoring concerns.",
            "A sudden change in camera quality, season, or user behaviour can shift the data.",
            "Retraining is a controlled process with its own validation and rollback plan.",
        ),
        (
            "النشر بيضيف Latency وTraffic وPrivacy وMonitoring.",
            "تغير مفاجئ في جودة الكاميرا أو الموسم أو سلوك المستخدمين بيغير الـ Data.",
            "الـ Retraining عملية منضبطة ليها Validation وخطة Rollback.",
        ),
        _en(
            "scene-005",
            "seg-4",
            "Deployment adds latency",
            "A sudden change in camera quality",
            "Retraining is a controlled process",
        ),
        _ar(
            "scene-003",
            "seg-4",
            "النشر بيضيف",
            "تغير مفاجئ",
            "الـ Retraining عملية",
        ),
        ("deployment", "latency", "monitoring", "drift"),
        ("Deployment", "Latency", "Monitoring", "Drift"),
        "workflow",
    ),
)

FOCUS: dict[str, tuple[str, str]] = {
    "dataset": (
        "A dataset is a collection of examples.",
        "الـ Dataset مجموعة من الأمثلة.",
    ),
    "data_collection": (
        "Collect data that match the real use case.",
        "اجمع Data تمثل الاستخدام الحقيقي.",
    ),
    "data_preprocessing": (
        "Labels can be wrong or ambiguous.",
        "القيم الناقصة والـ Outliers لازم يتعالجوا",
    ),
    "leakage": (
        "Data leakage occurs when information",
        "الـ Data Leakage بيحصل لما معلومات",
    ),
    "linear_regression": (
        "Regression predicts a continuous number",
        "الـ Regression بيتوقع رقم مستمر",
    ),
    "classification": (
        "Classification predicts a category",
        "الـ Classification بيتوقع فئة",
    ),
    "neural_network": (
        "A neural network is a flexible model",
        "الـ Neural Network Model مرن",
    ),
    "training": (
        "Take one mini-batch, compute the forward pass",
        "ابدأ بـ Weights عشوائية.",
    ),
    "gradient_descent": (
        "Gradient descent computes the slope of the loss",
        "الـ Gradient Descent بيحسب ميل الـ Loss",
    ),
    "overfitting": (
        "Overfitting means learning details",
        "الـ Overfitting معناه إن الـ Model بيتعلم تفاصيل",
    ),
    "precision_recall": (
        "Precision is fifteen divided by twenty",
        "الـ F1 بيوازن Precision وRecall",
    ),
    "calibration": (
        "Calibration asks whether predicted probabilities",
        "الـ Calibration سؤال مختلف عن الـ Ranking.",
    ),
    "clustering": (
        "Clustering groups samples that are similar",
        "الـ Clustering بيجمع Samples متشابهة.",
    ),
    "deployment": (
        "Deployment adds latency, traffic, privacy, and monitoring concerns.",
        "النشر بيضيف Latency",
    ),
}


CONCEPT_BY_ID = {concept.concept_id: concept for concept in CONCEPTS}


def focus_for(concept_id: str, language: str) -> str:
    english, arabic = FOCUS[concept_id]
    return arabic if language == "ar-EG" else english


def lesson_for(concept_id: str) -> ConceptLesson:
    return CONCEPT_BY_ID[concept_id]


__all__ = [
    "CONCEPTS",
    "CONCEPT_BY_ID",
    "ConceptLesson",
    "FOCUS",
    "SourceRef",
    "focus_for",
    "lesson_for",
]
