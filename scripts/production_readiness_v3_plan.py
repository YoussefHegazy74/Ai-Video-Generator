"""Contiguous approved-narration plan for production-readiness V3.

Every concept uses three *consecutive* approved sentences. The audio builder cuts
one continuous passage per concept, so no source range can overlap another
sentence or concept. Sentence boundaries inside the passage are estimated only
for visual timing; they are never used to re-cut the audio into overlapping
clips.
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
    focus_en: str
    focus_ar: str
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

    def focus(self, language: str) -> str:
        return self.focus_ar if language == "ar-EG" else self.focus_en

    def terms(self, language: str) -> tuple[str, ...]:
        return self.terms_ar if language == "ar-EG" else self.terms_en

    def label(self, language: str) -> str:
        return self.label_ar if language == "ar-EG" else self.label_en


def _refs(scene: str, segment: str, *markers: str) -> tuple[SourceRef, SourceRef, SourceRef]:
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
        "A dataset is rows of samples with features and a label.",
        "الـ Dataset صفوف Samples وFeatures وLabel.",
        (
            "Each example is a sample, and each sample is described by features.",
            "A feature is a measurable property, such as a house's size, age, or distance to the city center.",
            "A label is the answer we want to predict, such as the price or whether an email is spam.",
        ),
        (
            "كل مثال اسمه Sample، وكل Sample بيوصفها Features.",
            "الـ Feature هي خاصية قابلة للقياس، زي مساحة البيت أو عمره أو المسافة عن المركز.",
            "الـ Label هي الإجابة اللي عايزين نتوقعها، زي السعر أو إذا كان الإيميل Spam ولا لأ.",
        ),
        _refs(
            "scene-001",
            "seg-3",
            "Each example is a sample",
            "A feature is a measurable property",
            "A label is the answer",
        ),
        _refs(
            "scene-001",
            "seg-3",
            "كل مثال اسمه Sample",
            "الـ Feature هي خاصية",
            "الـ Label هي الإجابة",
        ),
        "Each example is a sample",
        "كل مثال اسمه Sample",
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
        "The decision, sources, and labels shape the dataset.",
        "القرار والمصادر والـ Labels بيشكلوا الـ Dataset.",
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
        _refs(
            "scene-005",
            "seg-1",
            "Decide what the model will predict",
            "Collect data that match",
            "Inspect the data, correct",
        ),
        _refs(
            "scene-003",
            "seg-1",
            "حدد الـ Model هيتوقع",
            "اجمع Data تمثل",
            "افحص الـ Data، صحح",
        ),
        "Collect data that match the real use case.",
        "اجمع Data تمثل الاستخدام الحقيقي.",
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
        ("Data quality matters", "Labels can be wrong", "Features can be missing"),
        ("القيم الناقصة + Outliers", "بيانات قليلة", "مصدر البيانات"),
        "Clean the table, not the truth.",
        "افحص المصدر قبل أي Modeling.",
        (
            "Data quality and bias deserve as much attention as model architecture.",
            "Labels can be wrong or ambiguous.",
            "Features can be missing or measured differently across sites.",
        ),
        (
            "القيم الناقصة والـ Outliers لازم يتعالجوا قبل التدريب، مش بعده.",
            "والـ Data الصغيرة ممكن تعطي نتائج غير مستقرة؛ اختبار على عينة صغيرة مش كفاية للحكم على النظام.",
            "عشان كده بنبدأ بفحص البيانات ونوثق مصادرها قبل أي Modeling.",
        ),
        _refs(
            "scene-004",
            "seg-4",
            "Data quality and bias",
            "Labels can be wrong",
            "Features can be missing",
        ),
        _refs(
            "scene-001",
            "seg-11",
            "القيم الناقصة والـ Outliers",
            "والـ Data الصغيرة",
            "عشان كده بنبدأ بفحص",
        ),
        "Labels can be wrong or ambiguous.",
        "القيم الناقصة والـ Outliers لازم يتعالجوا",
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
        ("بيانات المستقبل", "اختصار مخفي", "اقسم الأول"),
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
        _refs(
            "scene-004",
            "seg-1",
            "Data leakage occurs",
            "Scaling features before splitting",
            "A clean pipeline splits first",
        ),
        _refs(
            "scene-002",
            "seg-9",
            "الـ Data Leakage بيحصل",
            "لو عملت Scaling",
            "الـ Pipeline النضيف",
        ),
        "Data leakage occurs when information",
        "الـ Data Leakage بيحصل لما معلومات",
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
        ("Split first", "Fit the line", "Measure the error"),
        ("اقسم الأول", "لائم الخط", "قيس الخطأ"),
        "Learn the trend, not every point.",
        "اتعلم الاتجاه، مش كل نقطة.",
        (
            "We split the rows into a training set and a test set before we compute any scaling statistic.",
            "We fit a simple linear regression on the training rows, then predict the test rows.",
            "The mean absolute error tells us the average size of the mistake in the same currency as the price.",
        ),
        (
            "بنقسم الصفوف لـ Training وTest قبل أي Scaling.",
            "بنfit Linear Regression بسيط على صفوف التدريب، ونتوقع صفوف الاختبار.",
            "الـ Mean Absolute Error بيقولنا متوسط حجم الغلط بنفس عملة السعر.",
        ),
        _refs(
            "scene-001",
            "seg-5",
            "We split the rows into a training set",
            "We fit a simple linear regression",
            "The mean absolute error",
        ),
        _refs(
            "scene-001",
            "seg-7",
            "بنقسم الصفوف لـ Training",
            "بنfit Linear Regression",
            "الـ Mean Absolute Error",
        ),
        "We fit a simple linear regression",
        "بنfit Linear Regression",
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
        ("Predict a category", "The label defines the task", "A price band changes the task"),
        ("الخط والـ Noise", "حد يفصل الفئات", "خط أو منحنى أو سطح"),
        "Same price; the band creates the label.",
        "الـ Boundary بتتعلم من الأمثلة.",
        (
            "Classification predicts a category, such as spam or not spam, cat or dog, or a disease risk level.",
            "The same dataset can support different tasks depending on the label.",
            "A price is a regression target; a price band such as low, medium, or high turns the same problem into classification.",
        ),
        (
            "الخط مش هيمشي على كل نقطة تدريب لأن الداتا فيها Noise، والهدف إنه يلتقط الاتجاه اللي ينفع لبيوت جديدة.",
            "الـ Classification Model ممكن يتعلم Boundary بتفصل الـ Spam عن الإيميل العادي.",
            "الـ Boundary ممكن تكون Line أو Curve أو Surface معقد في Feature Space عالي الأبعاد.",
        ),
        _refs(
            "scene-002",
            "seg-1",
            "Classification predicts a category",
            "The same dataset can support different tasks",
            "A price is a regression target",
        ),
        _refs(
            "scene-001",
            "seg-5",
            "الخط مش هيمشي",
            "الـ Classification Model ممكن",
            "الـ Boundary ممكن تكون",
        ),
        "Classification predicts a category",
        "الـ Classification Model ممكن يتعلم Boundary",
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
        ("Forward pass", "Backpropagation", "Weight update"),
        ("الـ Forward Pass", "الـ Backpropagation", "تحديث الأوزان"),
        "Layers learn representations, not rules.",
        "الطبقات بتتعلم تمثيلات، مش قواعد مكتوبة.",
        (
            "A forward pass carries the input through the layers and produces an output.",
            "Backpropagation then carries the error backward and computes how each weight contributed to it.",
            "The optimiser updates the weights.",
        ),
        (
            "الـ Forward Pass بيمرر الـ Input خلال الطبقات ويطلع Output.",
            "الـ Backpropagation بيرجع الخطأ للخلف ويحسب كل Weight ساهم قد إيه في الخطأ.",
            "الـ Optimizer بيعدل الـ Weights، والدورة دي بتتكرر مرات كتير.",
        ),
        _refs(
            "scene-003",
            "seg-1",
            "A forward pass carries",
            "Backpropagation then carries",
            "The optimiser updates the weights",
        ),
        _refs(
            "scene-002",
            "seg-1",
            "الـ Forward Pass",
            "الـ Backpropagation بيرجع",
            "الـ Optimizer بيعدل",
        ),
        "A forward pass carries the input",
        "الـ Forward Pass بيمرر الـ Input",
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
        ("Random weights", "Forward pass and loss", "Gradient"),
        ("ابدأ بـ Weights", "Forward ثم Loss", "الـ Gradient"),
        "One batch, one update, repeat.",
        "Batch واحدة، Update واحد، وكرر.",
        (
            "Start with random weights.",
            "Take one mini-batch, compute the forward pass, and compare the output with the labels using the loss.",
            "Backpropagation gives the gradient for every weight.",
        ),
        (
            "ابدأ بـ Weights عشوائية.",
            "خد Mini-Batch، اعمل Forward Pass، وقارن الـ Output بالـ Labels باستخدام الـ Loss.",
            "الـ Backpropagation بيدي Gradient لكل Weight.",
        ),
        _refs(
            "scene-003",
            "seg-5",
            "Start with random weights",
            "Take one mini-batch",
            "Backpropagation gives the gradient",
        ),
        _refs(
            "scene-002",
            "seg-5",
            "ابدأ بـ Weights",
            "خد Mini-Batch",
            "الـ Backpropagation بيدي",
        ),
        "Take one mini-batch, compute the forward pass",
        "خد Mini-Batch، اعمل Forward Pass",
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
        ("Compute the slope", "Choose the step size", "Overshoot or diverge"),
        ("ميل الـ Loss", "حجم الخطوة", "تخطي أو تباعد"),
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
        _refs(
            "scene-003",
            "seg-2",
            "Gradient descent computes the slope",
            "The learning rate controls",
            "If it is too large",
        ),
        _refs(
            "scene-002",
            "seg-2",
            "الـ Gradient Descent بيحسب",
            "الـ Learning Rate بتحدد",
            "لو كبيرة أوي",
        ),
        "Gradient descent computes the slope of the loss",
        "الـ Gradient Descent بيحسب ميل الـ Loss",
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
        ("Memorizing training details", "Underfitting misses the pattern", "Capacity must match data"),
        ("الـ Overfitting", "الـ Underfitting", "Capacity مناسب"),
        "Validation loss is the honest signal.",
        "Validation Loss هي الإشارة الصادقة.",
        (
            "Overfitting means learning details that are specific to the training examples but not to the underlying concept.",
            "Underfitting means the model is too simple or training is insufficient, so it misses the pattern in both training and validation data.",
            "A model with many parameters can memorize a small dataset, while a model with too few parameters can fail to represent the relationship.",
        ),
        (
            "الـ Overfitting معناه إن الـ Model بيتعلم تفاصيل خاصة بأمثلة التدريب مش بالمفهوم الحقيقي.",
            "الـ Underfitting معناه إن الـ Model بسيط أوي أو التدريب مش كفاية، فبيفوته الـ Pattern في التدريب والـ Validation.",
            "Model فيه Parameters كتير ممكن يحفظ Dataset صغير، وModel فيه Parameters قليلة ممكن يفشل يمثل العلاقة.",
        ),
        _refs(
            "scene-003",
            "seg-4",
            "Overfitting means learning details",
            "Underfitting means the model",
            "A model with many parameters",
        ),
        _refs(
            "scene-002",
            "seg-4",
            "الـ Overfitting معناه",
            "الـ Underfitting معناه",
            "Model فيه Parameters كتير",
        ),
        "Overfitting means learning details",
        "الـ Overfitting معناه إن الـ Model بيتعلم تفاصيل",
        ("overfitting", "underfitting", "generalization", "validation"),
        ("Overfitting", "Underfitting", "Generalization", "Validation"),
        "chart",
    ),
    ConceptLesson(
        "precision_recall",
        "Confusion matrix and precision/recall",
        "مصفوفة الارتباك والدقة والاستدعاء",
        "Precision, recall, and accuracy",
        "الـ Precision والـ Recall والـ Accuracy",
        ("Precision", "Recall", "Accuracy can mislead"),
        ("الـ Precision", "الـ Recall", "Accuracy مضللة"),
        "Match the metric to the cost of error.",
        "اختار الـ Metric حسب تكلفة الغلط.",
        (
            "Precision is fifteen divided by twenty, which is 0.75.",
            "Recall is fifteen divided by twenty-five real spam emails, which is 0.60.",
            "Accuracy may still look high because most emails are ordinary, but the missed spam and the blocked messages are the errors users actually feel.",
        ),
        (
            "الـ Precision = 15 ÷ 20 = 0.75.",
            "الـ Recall = 15 ÷ 25 = 0.60.",
            "الـ Accuracy ممكن تبان عالية لأن معظم الإيميلات عادية، لكن الأخطاء اللي المستخدم بيحسها هي الـ Spam اللي عدى والرسائل المهمة اللي اتحجبت.",
        ),
        _refs(
            "scene-004",
            "seg-5",
            "Precision is fifteen divided",
            "Recall is fifteen divided",
            "Accuracy may still look high",
        ),
        _refs(
            "scene-002",
            "seg-10",
            "الـ Precision = 15",
            "الـ Recall = 15",
            "الـ Accuracy ممكن تبان",
        ),
        "Precision is fifteen divided by twenty",
        "الـ Precision = 15",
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
        ("Predicted vs observed", "Ranking is not calibration", "Probability drives decisions"),
        ("احتمال مقابل تكرار", "الترتيب مش Calibration", "الاحتمال يحرك قرار"),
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
        _refs(
            "scene-004",
            "seg-4",
            "Calibration asks whether predicted",
            "A model can rank examples well",
            "When the probability itself",
        ),
        _refs(
            "scene-002",
            "seg-11",
            "الـ Calibration سؤال",
            "Model بيقول 0.9",
            "Model ممكن يرتب",
        ),
        "Calibration asks whether predicted probabilities",
        "الـ Calibration سؤال مختلف",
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
            "The algorithm does not know the group names in advance.",
        ),
        (
            "الـ Clustering بيجمع Samples متشابهة.",
            "شركة ممكن تجمع العملاء حسب تكرار الشراء ومتوسط الإنفاق، وبعدين تصمم خدمة مختلفة لكل Group.",
            "الخوارزمية مش عارفة أسماء المجموعات مقدماً؛ المحلل هو اللي بيفسر الـ Clusters ويقرر إذا كانت ذات معنى.",
        ),
        _refs(
            "scene-002",
            "seg-3",
            "Clustering groups samples",
            "A company might group customers",
            "The algorithm does not know",
        ),
        _refs(
            "scene-001",
            "seg-6",
            "الـ Clustering بيجمع",
            "شركة ممكن تجمع",
            "الخوارزمية مش عارفة",
        ),
        "Clustering groups samples that are similar",
        "الـ Clustering بيجمع Samples متشابهة",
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
        ("Latency and traffic", "Monitor inputs", "Data drifts"),
        ("Latency ثم Traffic", "راقب الـ Inputs", "البيانات بتتغير"),
        "A deployed model is a monitored service.",
        "الـ Model المنشور خدمة مراقبة، مش Notebook.",
        (
            "Deployment adds latency, traffic, privacy, and monitoring concerns.",
            "Log predictions and confidence scores, protect user data, and watch the input distribution.",
            "A sudden change in camera quality, season, or user behaviour can shift the data.",
        ),
        (
            "النشر بيضيف Latency وTraffic وPrivacy وMonitoring.",
            "سجل التوقعات وConfidence Scores، احمي بيانات المستخدمين، وراقب توزيع الـ Inputs.",
            "تغير مفاجئ في جودة الكاميرا أو الموسم أو سلوك المستخدمين بيغير الـ Data.",
        ),
        _refs(
            "scene-005",
            "seg-4",
            "Deployment adds latency",
            "Log predictions and confidence",
            "A sudden change in camera quality",
        ),
        _refs(
            "scene-003",
            "seg-4",
            "النشر بيضيف",
            "سجل التوقعات",
            "تغير مفاجئ",
        ),
        "Deployment adds latency",
        "النشر بيضيف Latency",
        ("deployment", "latency", "monitoring", "drift"),
        ("Deployment", "Latency", "Monitoring", "Drift"),
        "workflow",
    ),
)


CONCEPT_BY_ID = {concept.concept_id: concept for concept in CONCEPTS}


def lesson_for(concept_id: str) -> ConceptLesson:
    return CONCEPT_BY_ID[concept_id]


__all__ = ["CONCEPTS", "CONCEPT_BY_ID", "ConceptLesson", "SourceRef", "lesson_for"]
