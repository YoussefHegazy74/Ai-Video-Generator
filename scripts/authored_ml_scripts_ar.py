"""Authored Egyptian Arabic plan and scripts for the 30-minute ML lesson."""

from __future__ import annotations

import json
from pathlib import Path

OBJECTIVES = [
    "أشرح يعني إيه AI وMachine Learning، وأفرق بينهم وبين البرمجة التقليدية، وأعرّف الـ Dataset والـ Features والـ Labels.",
    "أقارن بين Supervised وUnsupervised وReinforcement Learning، وأحدد Regression وClassification وClustering بأمثلة عملية.",
    "أوضح إزاي الـ Model بيتدرب باستخدام Loss Function وGradient Descent، وإزاي نتجنب Overfitting ونحافظ على Generalization.",
    "أختار الـ Metrics المناسبة، وأقسم البيانات لـ Training وValidation وTest، وأتجنب Data Leakage والـ Bias.",
    "أنفذ Workflow كامل من تعريف المشكلة لحد النشر والمراقبة، وأشرح مثال عملي باستخدام scikit-learn.",
]

PLAN_DRAFT = {
    "title": "تعلّم الآلة: من الأمثلة إلى التعميم",
    "description": "درس تمهيدي بالعربي المصري بيشرح أساسيات الـ Machine Learning، أنواع التعلّم، التدريب والتقييم، وبعدين Workflow كامل من البيانات لحد النشر.",
    "learning_objectives": OBJECTIVES,
    "prerequisites": [],
    "scenes": [
        {
            "title": "أساسيات الـ AI والـ Machine Learning وأنواع التعلّم",
            "objective": OBJECTIVES[0],
            "topics": [
                "AI كهدف عام وMachine Learning كطريقة",
                "البرمجة التقليدية مقابل التعلّم من الأمثلة",
                "Dataset وSample وFeatures وLabels",
                "Supervised وUnsupervised وReinforcement Learning",
                "Regression وClassification وClustering",
            ],
            "target_duration_seconds": 600.0,
            "source_ids": ["src-p1", "src-p2"],
            "covered_objectives": [OBJECTIVES[0], OBJECTIVES[1]],
        },
        {
            "title": "التدريب والتقييم: من الـ Loss إلى الـ Generalization",
            "objective": OBJECTIVES[2],
            "topics": [
                "Neural Network وLayers وWeights وBias",
                "Loss Function وGradient Descent وLearning Rate",
                "Batch وEpoch وBackpropagation",
                "Overfitting وUnderfitting وRegularization",
                "Training وValidation وTest",
                "Accuracy وPrecision وRecall وF1 وMAE وMSE",
            ],
            "target_duration_seconds": 600.0,
            "source_ids": ["src-p3", "src-p4"],
            "covered_objectives": [OBJECTIVES[2], OBJECTIVES[3]],
        },
        {
            "title": "من البيانات إلى النشر: Workflow عملي وخلاصة",
            "objective": OBJECTIVES[4],
            "topics": [
                "تعريف المشكلة وجمع البيانات والـ Baseline",
                "Workflow باستخدام scikit-learn",
                "تحليل الأخطاء وSubgroups",
                "Deployment وMonitoring وData Drift",
                "مثال عملي وخلاصة الدرس",
            ],
            "target_duration_seconds": 600.0,
            "source_ids": ["src-p5"],
            "covered_objectives": [OBJECTIVES[4]],
        },
    ],
}

SCENES = [
    {
        "scene_id": "scene-001",
        "source": "src-p1",
        "key_points": [
            ("kp-1", "AI هدف عام، وMachine Learning بيتعلم Patterns من الأمثلة.", "core"),
            ("kp-2", "الـ Dataset فيه Samples وFeatures، والـ Label هو الإجابة.", "core"),
            ("kp-3", "Supervised وUnsupervised وReinforcement Learning لكل واحد فيهم Feedback مختلف.", "core"),
        ],
        "segments": [
            (
                "أهلاً بيكم في درس النهارده. هنبدأ من الأول خالص: يعني إيه Artificial Intelligence، ويعني إيه Machine Learning؟ الـ AI هو الهدف الكبير: إننا نبني أنظمة تقدر تعمل حاجات عادةً محتاجة ذكاء بشري، زي إنها تفهم صورة، تفهم كلام، تخطط طريق، أو ترشح منتج. الـ Machine Learning هو طريقة من الطرق اللي بنوصل بيها للهدف ده. بدل ما المبرمج يكتب كل قاعدة بإيده، إحنا بندي البرنامج أمثلة كتير، وهو بيستخرج Pattern من الأمثلة دي. البرنامج لسه Software، لكن سلوكه بيتشكل من الـ Data مش بس من التعليمات. النتيجة اسمها Model، وده Mapping من الـ Input للـ Prediction. الفرق ده مهم لأنه بيغير شغل المطوّر: هو لسه بيحدد المشكلة ويجمع الأمثلة ويتأكد من النتيجة، لكن القاعدة نفسها بتتعلّم أثناء الـ Training.",
                ["kp-1"],
            ),
            (
                "خلينا نقارن بالبرمجة التقليدية. في البرمجة التقليدية، المطوّر بيكتب Rules، البرنامج بياخد Input، وبيطلع Answer. مثلاً فلتر Spam ممكن يكون فيه قاعدة بتقول: لو الإيميل فيه عبارة معروفة من عبارات النصب، يبقى Spam. ده شغال لحد ما النصابين يغيروا الصياغة. الـ Machine Learning بيعكس جزء من العملية: إحنا بندي Inputs والإجابات اللي عايزينها، وخوارزمية الـ Training بتدور على Mapping يقدر يعمم على Inputs جديدة. في مثال سعر البيت، الـ Inputs ممكن تكون المساحة والعمر والمسافة عن وسط البلد، والإجابة هي سعر البيع. الـ Model مش بيحفظ بيت واحد؛ هو بيتعلم علاقة تنفع لبيت تاني. جودة العلاقة دي بتعتمد على الأمثلة والـ Features وصدق التقييم.",
                ["kp-1"],
            ),
            (
                "طيب إيه هو الـ Dataset؟ الـ Dataset مجموعة من الأمثلة. كل مثال اسمه Sample، وكل Sample بيوصفها Features. الـ Feature هي خاصية قابلة للقياس، زي مساحة البيت أو عمره أو المسافة عن المركز. الـ Label هي الإجابة اللي عايزين نتوقعها، زي السعر أو إذا كان الإيميل Spam ولا لأ. في الـ Supervised Learning كل Sample في التدريب معاها Label، فالـ Model يقدر يقارن توقعه بالحقيقة. في الـ Unsupervised Learning مفيش Labels، والـ Model بيدور على Structure بدل الإجابات. نفس الجدول ممكن يخدم Tasks مختلفة حسب العمود اللي بنعتبره Label. السعر Target للـ Regression، لكن لو حولناه لفئات زي رخيص ومتوسط وغالي، نفس المشكلة تبقى Classification. تسمية الـ Task صح هي أول خطوة لاختيار Metric منطقي.",
                ["kp-2"],
            ),
            (
                "الـ Workflow بيبدأ بسؤال، مش بخوارزمية. إيه القرار اللي النظام هيدعمه؟ إيه الـ Data المتاحة وقت الـ Prediction؟ بيحصل إيه لو التوقع غلط؟ Model بيتوقع أسعار البيوت ممكن يساعد مشتري يقارن اختيارات، لكن مينفعش يتقدم كتقييم مضمون. تشبيه مفيد هو الفرق بين Recipe وApprentice. الـ Recipe بتحدد خطوات بالظبط، لكن الـ Apprentice بيتعلم من محاولات وتصحيحات كتير. الـ Machine Learning أقرب للـ Apprentice: بيشوف أمثلة، يتوقع، يقيس الخطأ، ويعدل. التشبيه له حدود: الـ Model مش بيفهم الدنيا زي الإنسان، هو بيتعلم Statistical Associations، والارتباطات دي ممكن تعكس Shortcuts أو Bias في الـ Data. عشان كده Scope واضح وData كويسة وتقييم صادق أهم من Model معقد.",
                ["kp-3"],
            ),
            (
                "تعالوا نشوف Paradigms مختلفة. الـ Supervised Learning بيستخدم أمثلة معاها Labels. الـ Regression بيتوقع رقم مستمر، زي سعر بيت أو درجة حرارة أو وقت توصيل. الـ Classification بيتوقع فئة، زي Spam أو Not Spam، قطة أو كلب، أو مستوى خطر. نفس الـ Dataset ممكن يخدم Taskين حسب الـ Label. الـ Regression Model ممكن يتعلم Line أو Curve بتربط مساحة البيت ومكانه بالسعر. الخط مش هيمشي على كل نقطة تدريب لأن الداتا فيها Noise، والهدف إنه يلتقط الاتجاه اللي ينفع لبيوت جديدة. الـ Classification Model ممكن يتعلم Boundary بتفصل الـ Spam عن الإيميل العادي. الـ Boundary ممكن تكون Line أو Curve أو Surface معقد في Feature Space عالي الأبعاد.",
                ["kp-3"],
            ),
            (
                "الـ Unsupervised Learning بيشتغل من غير Labels. الـ Clustering بيجمع Samples متشابهة. شركة ممكن تجمع العملاء حسب تكرار الشراء ومتوسط الإنفاق، وبعدين تصمم خدمة مختلفة لكل Group. الخوارزمية مش عارفة أسماء المجموعات مقدماً؛ المحلل هو اللي بيفسر الـ Clusters ويقرر إذا كانت ذات معنى. الـ Clustering ممكن يكشف Structure، لكنه كمان ممكن يطلع مجموعات عشوائية لو الـ Features أو Distance Measure سيئة. الـ Cluster مش حقيقة عن العالم؛ هو ملخص من خوارزمية وتمثيل معين. لازم نسأل: هل المجموعات مستقرة؟ هل بتمثل احتياجات حقيقية؟ وهل التصرف عليها هيساعد الناس ولا يضرهم؟ مخرجات الـ Unsupervised بداية للتحقيق، مش إجابة نهائية. وفي الآخر، اختيار Paradigm بيعتمد على الـ Feedback المتاح وتكلفة الغلط.",
                ["kp-3"],
            ),
        ],
    },
    {
        "scene_id": "scene-002",
        "source": "src-p3",
        "key_points": [
            ("kp-1", "Training بيعدل الـ Weights والـ Bias، والـ Inference بيستخدم الـ Model على Input جديد.", "core"),
            ("kp-2", "Loss Function بتقيس الخطأ، والـ Gradient Descent بيقلله بخطوة محكومة.", "core"),
            ("kp-3", "Generalization محتاجة Capacity مناسبة وتقييم على بيانات ما شفهاش.", "core"),
        ],
        "segments": [
            (
                "دلوقتي هنخش جوه الـ Training. الـ Training هو عملية تعديل Parameters الـ Model عشان توقعاته تقرب من الـ Labels. الـ Inference هو استخدام الـ Model بعد التدريب على Input جديد. الـ Neural Network Model مرن مبني من Layers من وحدات بسيطة. كل وحدة بتضرب الـ Inputs في Weights، تضيف Bias، وتطبق Activation Function. الـ Weights والـ Bias هما الـ Parameters اللي بتتعلم أثناء التدريب. الـ Architecture، يعني عدد الطبقات وترتيبها، بيتحدد قبل التدريب. الـ Forward Pass بيمرر الـ Input خلال الطبقات ويطلع Output. الـ Backpropagation بيرجع الخطأ للخلف ويحسب كل Weight ساهم قد إيه في الخطأ. الـ Optimizer بيعدل الـ Weights، والدورة دي بتتكرر مرات كتير. الشبكة مش مبرمجة بفكرة الأذن أو العجلة؛ هي بتتعلم تمثيلات بتقلل الـ Loss على الأمثلة اللي شافتها.",
                ["kp-1"],
            ),
            (
                "الـ Loss Function بتقيس الفرق بين التوقع والـ Target. الـ Mean Squared Error شائع في الـ Regression، والـ Cross-Entropy شائع في الـ Classification. الـ Loss بتحول أخطاء فردية كتير لرقم واحد الـ Optimizer يقدر يقلله. الـ Gradient Descent بيحسب ميل الـ Loss بالنسبة لكل Parameter، وبيحرك الـ Parameters في اتجاه الانخفاض. الـ Learning Rate بتحدد حجم الخطوة. لو كبيرة أوي، التدريب ممكن يتخطى منطقة كويسة، يتذبذب، أو يتباعد. لو صغيرة أوي، التدريب مستقر لكن بطيء وممكن يبان واقف. Learning Rate Schedule بيقلل الخطوة مع الوقت عشان الـ Model يستقر. الـ Data عادةً بتتقسم لـ Mini-Batches؛ كل Batch بتنتج تقدير Gradient واحد وتحديث واحد. الـ Epoch هو دورة كاملة على كل بيانات التدريب.",
                ["kp-2"],
            ),
            (
                "منحنى التدريب أداة تشخيص. لو Training Loss بينزل باستمرار والـ Validation Loss بيطلع، دي علامة Overfitting. لو الاتنين بينزلوا ببطء، ممكن الـ Learning Rate صغيرة أو الـ Model مش قادر يمثل العلاقة. لو الـ Loss بينفجر، غالباً الـ Learning Rate كبيرة أو فيه مشكلة في Scaling أو Numerical Bug. الـ Early Stopping بيوقف التدريب لما أداء الـ Validation يتوقف عن التحسن. طرق الـ Regularization زي Weight Decay وDropout وData Augmentation بتمنع الـ Model إنه يعتمد على إشارات هشة. الـ Optimizer بيشوف الـ Loss والـ Data بس. لو الـ Labels فيها Noise، الـ Model ممكن يتعلم الـ Noise. لو بيانات التدريب متحيزة، الـ Model هيتعلم التحيز بكفاءة. الـ Optimization محرك ضروري، لكنه مش بديل عن تعريف المشكلة والقياس الصادق.",
                ["kp-2"],
            ),
            (
                "الـ Overfitting معناه إن الـ Model بيتعلم تفاصيل خاصة بأمثلة التدريب مش بالمفهوم الحقيقي. الـ Underfitting معناه إن الـ Model بسيط أوي أو التدريب مش كفاية، فبيفوته الـ Pattern في التدريب والـ Validation. Model فيه Parameters كتير ممكن يحفظ Dataset صغير، وModel فيه Parameters قليلة ممكن يفشل يمثل العلاقة. الـ Capacity المناسبة بتعتمد على كمية وجودة الـ Data. الـ Generalization هي القدرة على الأداء الكويس على Data ما شفهاش. دي الهدف الأساسي مش Metric ثانوية. Model بيتوقع Labels التدريب بشكل مثالي لكن بيفشل في Samples جديدة ما اتعلمش المفهوم. Model أقل دقة شوية في التدريب لكنه أكتر موثوقية في الجديد عادةً يكون الاختيار الأفضل. عشان كده التقييم لازم يستخدم Data ما اتستخدمتش في تدريب الـ Parameters.",
                ["kp-3"],
            ),
            (
                "تعالوا نشوف Training Loop صغير بشكل ملموس. ابدأ بـ Weights عشوائية. خد Mini-Batch، اعمل Forward Pass، وقارن الـ Output بالـ Labels باستخدام الـ Loss. الـ Backpropagation بيدي Gradient لكل Weight. الـ Optimizer بيعدل كل Weight بخطوة صغيرة عكس الـ Gradient. كرر مع الـ Batch اللي بعدها. بعد Epoch واحد، الـ Model شاف كل مثال تدريب مرة. لو Training Loss بينزل والـ Validation Loss بيطلع، الـ Model بدأ يحفظ. لو الاتنين ثابتين، ممكن الـ Learning Rate صغيرة أو الـ Features مش كفاية. لو الـ Loss طلع لرقم ضخم، ممكن الـ Learning Rate كبيرة أو الـ Inputs محتاجة Scaling. دي مشاكل هندسية قابلة للتشخيص، مش ألغاز.",
                ["kp-1", "kp-2"],
            ),
            (
                "فكرة الـ Learning Rate بسيطة: تخيل الـ Loss Surface وادي. الخطوة الصغيرة بتتبع الميل بحرص لكن محتاجة خطوات كتير للقاع. الخطوة الكبيرة ممكن تعدي القاع وتطلع الناحية التانية، وبعدها ترجع، فيحصل Oscillation. الخطوة الكبيرة أوي ممكن تخرج من الوادي خالص وتخلي الـ Loss يكبر. الـ Schedule بيبدأ بخطوة معتدلة ويقللها مع اقتراب الـ Model من منطقة كويسة. الـ Gradient بيقول الاتجاه، والـ Learning Rate بتقرر نثق فيه قد إيه. عشان كده التدريب بيتابع مش بيتفترض. أفضل Learning Rate مش ثابت لكل الحالات؛ بتعتمد على الـ Model وحجم الـ Data والـ Batch Size والـ Loss. تجربة قصيرة بقيم مختلفة غالباً أنفع من Run طويل بقيمة سيئة. وكمان لازم نتابع الـ Validation مش Training بس. الـ Training Loss لوحده مش دليل على الجودة. الـ Model ممكن يحفظ البيانات ويبان ممتاز في التدريب، لكن يفشل في الجديد. عشان كده الـ Validation والـ Test جزء أساسي من أي تجربة. وأي تعديل في الـ Features أو الـ Labels لازم يتوثق عشان النتائج تبقى قابلة للتكرار، وده اللي هيخلينا نثق في النتيجة قبل أي نشر.",
                ["kp-2", "kp-3"],
            ),
        ],
    },
    {
        "scene_id": "scene-003",
        "source": "src-p5",
        "key_points": [
            ("kp-1", "الـ Workflow بيبدأ بتعريف المشكلة وجمع بيانات ممثلة وBaseline بسيط.", "core"),
            ("kp-2", "scikit-learn بيخلي Regression وClassification وClustering قابلين للتكرار، لكن الفهم أساسي.", "core"),
            ("kp-3", "النشر محتاج فحص أخطاء وSubgroups وMonitoring وخطة Retraining.", "core"),
        ],
        "segments": [
            (
                "الـ Workflow الكامل بيبدأ بتعريف المشكلة. حدد الـ Model هيتوقع إيه، مين هيستخدم التوقع، وإيه الأخطاء المقبولة. اجمع Data تمثل الاستخدام الحقيقي. افحص الـ Data، صحح أخطاء الـ Labels الواضحة، وسجل الحالات الغامضة. اقسم لـ Training وValidation وTest قبل ما تعمل أي Preprocessing. ابنِ Baseline بسيط الأول، وبعدين جرّب Model أعقد لو استحق التعقيد. الـ Baseline ممكن يكون Mean Prediction في الـ Regression أو Majority Class في الـ Classification. مش الهدف إنه يبهرك؛ الهدف إنه مرجع. لو Model معقد مش قادر يغلبه على Data جديدة، الفريق لازم يحقق قبل ما يحتفل. تعريف واضح للمشكلة وSplit نضيف بيمنعوا مشاكل كتير بعدين.",
                ["kp-1"],
            ),
            (
                "في Python، scikit-learn بيوفر Interface موحد. مثال Regression عادةً بيعمل Train-Test Split، يfit Model زي Linear Regression أو Random Forest، يتوقع على الـ Test Set، ويطلع Mean Absolute Error. مثال Classification بيعمل fit لـ Logistic Regression أو Decision Tree ويطلع Accuracy وPrecision وRecall وF1 وConfusion Matrix. مثال Clustering بيعمل fit لـ KMeans ويفحص أحجام الـ Clusters ومتوسطات الـ Features. المكتبة مش بديل عن الفهم؛ هي بتخلي الـ Workflow قابل للتكرار. نفس Pattern الـ fit والـ predict والـ score بيتطبق على Models كتير. الاتساق ده بيساعد المبتدئ يقارن طرق من غير ما يعيد كتابة البرنامج كله. وكمان بيسهل مراجعة الـ Preprocessing والتقييم، بشرط الحفاظ على Split نضيف.",
                ["kp-2"],
            ),
            (
                "بعد التدريب، قيّم مرة واحدة على الـ Test Set وافحص الأخطاء بإيدك. الأخطاء سببها Blur، Occlusion، حالات غريبة، ولا أخطاء Labels؟ اطلع Metrics لـ Subgroups مهمة، مش Average عام بس. Average قوي ممكن يخفي فشل خطير لمجموعة مستخدمين. احفظ إعدادات الـ Preprocessing مع الـ Model عشان الـ Inference يعيد نفس Pipeline بالظبط. جمّد التحويل، سجل نسخة الـ Model، واحتفظ باختبار صغير بيمرر نفس الـ Input خلال الـ Pipeline المحفوظ. Model من غير Preprocessing Contract ناقص. تحليل الأخطاء هو مصدر التحسين التالي عادةً، لأنه بيحول Score غامض لقائمة مشاكل محددة قابلة للإصلاح.",
                ["kp-3"],
            ),
            (
                "النشر بيضيف Latency وTraffic وPrivacy وMonitoring. سجل التوقعات وConfidence Scores، احمي بيانات المستخدمين، وراقب توزيع الـ Inputs. تغير مفاجئ في جودة الكاميرا أو الموسم أو سلوك المستخدمين بيغير الـ Data. Model كان دقيق وقت الإطلاق ممكن يضعف من غير أي تغيير في الكود. الـ Retraining عملية منضبطة ليها Validation وخطة Rollback. الدرس يتلخص في تسلسل واحد: عرّف المشكلة، اجمع Data ممثلة، حدد Features وLabels، اختر Paradigm، اقسم الـ Data، درّب Model، قيس الـ Loss، قيّم على Data جديدة، افحص الأخطاء، وانشر مع Monitoring. أهم عادة إنك تربط كل قرار تقني بالدليل. Model أكبر مش تلقائياً أفضل، وTest Score عالي مش تلقائياً موثوق.",
                ["kp-3"],
            ),
            (
                "تعالوا نطبق على مثال سعر بيت. عندنا جدول، كل صف بيت. الـ Features هي المساحة والعمر والمسافة عن المركز وعدد الغرف. الـ Label هو سعر البيع. نقسم الصفوف لـ Training وTest قبل أي Scaling. نfit Linear Regression على صفوف التدريب، ونتوقع صفوف الاختبار. الـ Mean Absolute Error بيقولنا متوسط حجم الغلط بنفس عملة السعر. لو الغلط كبير، نفحص أسوأ الصفوف: يمكن الـ Model فايت شقق صغيرة في المركز، أو بيتعامل مع بيت قديم متجدد زي غير متجدد. الملاحظات دي أنفع من Score واحد لأنها بتشير لFeature ناقصة أو مشكلة Data أو قرار الـ Model مش قادر يدعمه. المثال كمان بيوضح إن تعريف الـ Label مهم: توقع السعر بالظبط Regression، لكن توقع إذا كان البيت مناسب لميزانية المشتري Classification.",
                ["kp-2", "kp-3"],
            ),
            (
                "خلاص، إحنا دلوقتي عندنا صورة كاملة. الـ Machine Learning بيتعلم من الأمثلة، والـ Data والـ Features والـ Labels بيحددوا المشكلة. الـ Model بيربط الـ Features بالـ Prediction. الـ Neural Networks بتركب تحويلات بسيطة لتمثيلات مفيدة. الـ Loss بيحدد الخطأ، والـ Gradient Descent بيقلله، والـ Learning Rate بتحدد الخطوة. التقييم على Data جديدة بيقولنا إذا كان الـ Model بيتعمم ولا بيحفظ. جودة الـ Data والـ Bias والـ Monitoring بيحددوا إذا كان التعميم ده هيستمر في الدنيا الحقيقية. وأهم حاجة: اربط كل اختيار تقني بالدليل. اسأل الـ Model شاف إيه، وإيه الـ Metric اللي اتحسن، وإيه الأخطاء اللي فضلت، ومين بيتحمل تكلفتها. كده الـ Machine Learning يبقى أداة تعليمية مسؤولة، مش مجموعة أدوات بس. شكراً لمتابعتكم.",
                ["kp-1", "kp-2", "kp-3"],
            ),
        ],
    },
]

EXTRA_AR = {
    "scene-001": [
        (
            "تعالوا نشوف مثال بيت عملي. الجدول فيه صف لكل بيت. الـ Features هي المساحة بالمتر، العمر بالسنين، المسافة عن وسط البلد، وعدد الغرف. الـ Label هو سعر البيع. بنقسم الصفوف لـ Training وTest قبل أي Scaling. بنfit Linear Regression بسيط على صفوف التدريب، ونتوقع صفوف الاختبار. الـ Mean Absolute Error بيقولنا متوسط حجم الغلط بنفس عملة السعر. لو الغلط كبير، نفحص أسوأ الصفوف: يمكن الـ Model فايت شقق صغيرة في المركز، أو بيتعامل مع بيت قديم متجدد زي غير متجدد. الملاحظات دي أنفع من Score واحد لأنها بتشير لFeature ناقصة أو مشكلة Data أو قرار الـ Model مش قادر يدعمه. المثال كمان بيوضح إن تعريف الـ Label مهم: توقع السعر بالظبط Regression، لكن توقع إذا كان البيت مناسب لميزانية المشتري Classification.",
            ["kp-2", "kp-3"],
        ),
        (
            "أمثلة تانية بتوضح الاختيار. فلتر Spam هو Classification لأن الإجابة فئة: Spam أو Not Spam. تجميع العملاء حسب تكرار الشراء ومتوسط الإنفاق هو Clustering لأن مفيش Labels مقدماً. نظام التوصية بيجمع إشارات Supervised زي النقرات والمشتريات مع Exploration، وأحياناً Reinforcement Learning. لعبة بتتعلم من المكافآت هي Reinforcement Learning. لو عندنا Labels قليلة وData كتير من غير Labels، ممكن نستخدم Semi-Supervised أو Self-Supervised. ولو عندنا Model قوي على Task عام، ممكن نستخدم Transfer Learning ونكمل على Task أضيق. الاختيار مش حسب إنهي طريقة أحدث؛ الاختيار حسب الـ Feedback المتاح، معنى الـ Label، وتكلفة الغلط.",
            ["kp-3"],
        ),
        (
            "فيه مفاهيم خاطئة كتير. مش كل Machine Learning محتاج Neural Network؛ Model خطي أو Decision Tree ممكن يكون الأنسب لجدول صغير. المزيد من الـ Data مش بصلح تعريف مشكلة ضعيف؛ لو الـ Labels متضاربة أو الـ Features مش متاحة وقت التوقع، صفوف أكتر ممكن تكبر نفس الغلط. والـ Model مش موضوعي لمجرد إنه رياضيات؛ الرياضيات محايدة، لكن الـ Data والهدف واختيار الـ Metric مش محايدين. لازم الفريق يحدد معنى النجاح ومين بيتأثر لما الـ Model يغلط. عشان كده الدرس بيرجع دايماً للدليل والـ Scope والمراجعة البشرية. دلوقتي إحنا فاهمين الأساس وأنواع التعلّم؛ ننتقل للتدريب والتقييم. خلاصة سريعة: الـ AI هو الهدف، والـ ML وسيلة، والـ Data هي الوقود. الـ Features هي المدخلات، والـ Labels هي الإجابات، والـ Model هو العلاقة اللي بتتعلم. الـ Supervised بيستخدم Labels، والـ Unsupervised بيدور على Structure، والـ Reinforcement بيتعلم من المكافآت. واختيار الطريقة بيبدأ من السؤال والبيانات وتكلفة الغلط، مش من الخوارزمية. لو فهمنا الجزء ده، نقدر ندخل على التدريب بثقة. وهنستخدم أمثلة من الحياة اليومية عشان الفكرة تثبت، وهنربط كل مفهوم بمثال عملي فعلاً.",
            ["kp-1", "kp-3"],
        ),
        (
            "الـ Generalization هي الاختبار الحقيقي. تخيل Model اتدرب على صور قطط بيضاء وكلاب سوداء. لو الصور كلها بنفس النمط، ممكن يتعلم اللون بدل شكل الحيوان، ويبقى دقيق جداً على التدريب وفاشل على صورة قطة سوداء. ده اسمه Shortcut Learning: الـ Model لقى إشارة سهلة مرتبطة بالـ Label في البيانات، لكنها مش السبب الحقيقي. عشان نكتشف ده، لازم Test Set متنوع، وفحص Subgroups، وتجارب على بيانات من مصادر مختلفة. الـ Generalization مش رقم واحد؛ هي سلوك لازم يختبر في ظروف قريبة من الاستخدام الحقيقي. ولو البيانات نفسها متحيزة، الـ Model هيتعلم التحيز بكفاءة. الرياضيات مش هتصلح مشكلة في تعريف المشكلة أو في جمع البيانات.",
            ["kp-1", "kp-3"],
        ),
        (
            "الـ Data أنواع. فيه Data Structured زي الجداول اللي فيها صفوف وأعمدة، وفيه Unstructured زي الصور والنصوص والصوت. كل نوع ليه Preprocessing مختلف، لكن المبدأ واحد: لازم الـ Features تكون متاحة وقت الـ Prediction وممثلة للاستخدام الحقيقي. جمع الـ Labels مكلف، وأحياناً أغلى من الـ Model نفسه. لو الـ Labels جايه من مراجعين مختلفين، لازم نحدد تعريف واضح ونقيس الاتفاق. القيم الناقصة والـ Outliers لازم يتعالجوا قبل التدريب، مش بعده. والـ Data الصغيرة ممكن تعطي نتائج غير مستقرة؛ اختبار على عينة صغيرة مش كفاية للحكم على النظام. عشان كده بنبدأ بفحص البيانات ونوثق مصادرها قبل أي Modeling.",
            ["kp-2", "kp-3"],
        ),
        (
            "قبل أي Modeling، لازم نقسم البيانات ونحدد Baseline. الـ Training Set للتعلم، الـ Validation Set للاختيار، والـ Test Set للتقييم النهائي. القسمة لازم تحصل قبل أي Scaling أو Imputation، وإلا التسريب يدخل من الباب الخلفي. الـ Baseline ممكن يكون Mean Prediction في الـ Regression أو Majority Class في الـ Classification. Baseline بسيط بيدينا مرجع واضح: لو Model معقد مش قادر يغلبه على بيانات جديدة، يبقى التعقيد مش مفيد. كمان بنستخدم الـ Baseline عشان نتأكد إن الـ Pipeline شغال صح من الأول. لو Baseline نفسه ضعيف، المشكلة في البيانات أو التقسيم أو الـ Metric، مش في الـ Model. الـ Discipline دي بتوفر وقت كبير قبل ما نبدأ تجارب معقدة.",
            ["kp-2", "kp-3"],
        ),
    ],
    "scene-002": [
        (
            "خلينا نشوف Forward Pass بأرقام بسيطة. افترض Neuron بياخد Featureين، 2 و3، والأوزان 0.5 وسالب 0.2، والـ Bias 0.1. المجموع الموزون = 2 × 0.5 + 3 × سالب 0.2 + 0.1 = 0.5. لو الـ Activation هي ReLU، الناتج يفضل 0.5 لأنه موجب. لو Sigmoid، القيمة تقرب من 0.62. نفس الحساب بيتكرر في آلاف أو ملايين الـ Neurons، عشان كده Matrix Operations والـ Hardware المتخصص مهمين. الـ Backpropagation بيحسب مساهمة كل Weight في الـ Loss، والـ Optimizer بيعدل الوزن عكس الـ Gradient. لو الوزن زوّد الـ Loss، التحديث يقلله؛ ولو قلله، التحديث يعززه. حجم التحديث بيعتمد على الـ Gradient والـ Learning Rate، مش على رأي بشري في أهمية الـ Feature.",
            ["kp-1", "kp-2"],
        ),
        (
            "الـ Capacity لازم تتناسب مع كمية وجودة الـ Data. Network فيه ملايين Parameters ممكن يfit Dataset صغير بشكل مثالي، لكن ده حفظ مش تعلّم. Network أصغر مع Features قوية ممكن يعمم أحسن. الـ Transfer Learning وسط: نبدأ من Model اتدرب على Data عامة كبيرة، وبعدين نكيفه على Data متخصصة أصغر. الـ Pre-trained Features غالباً بتلتقط Edges وTextures وأشكال مفيدة خارج المهمة الأصلية. الـ Regularization زي Weight Decay وDropout وData Augmentation بتقلل الاعتماد على إشارات هشة. الـ Early Stopping بيوقف التدريب لما Validation يتوقف عن التحسن. الهدف مش أقل Training Loss؛ الهدف أفضل أداء على Data جديدة.",
            ["kp-2", "kp-3"],
        ),
        (
            "التقييم محتاج تقسيم نضيف. الـ Training Set بيfit الـ Parameters. الـ Validation Set بيوجه اختيارات زي Architecture وLearning Rate وEarly Stopping. الـ Test Set بيتستخدم مرة واحدة في الآخر لتقدير الأداء النهائي. إعادة استخدام الـ Test Set في التuning بتحوله لـ Validation Set وتخلي التقدير متفائل. الـ Data Leakage بيحصل لما معلومات من الـ Test أو من المستقبل تدخل التدريب. لو عملت Scaling قبل الـ Split، أو استخدمت سجلات المريض اللاحقة لتوقع نتيجة سابقة، أو دخلت Identifier مرتبط بالـ Label، ممكن يحصل Leakage. الـ Pipeline النضيف بيقسم الأول، يfit الـ Preprocessing على التدريب بس، ويطبق التحويل المجمد على Validation وTest. الـ Leakage ممكن يطلع Scores شبه مثالية تنهار في الإنتاج.",
            ["kp-3"],
        ),
        (
            "خلينا نحسب Confusion Matrix لمثال Spam. عندنا 100 إيميل. الـ Model قال Spam على 20 إيميل. 15 منهم Spam فعلاً، و5 إيميلات عادية. وفوّت 10 إيميلات Spam قال عليها عادية. الـ Precision = 15 ÷ 20 = 0.75. الـ Recall = 15 ÷ 25 = 0.60. الـ Accuracy ممكن تبان عالية لأن معظم الإيميلات عادية، لكن الأخطاء اللي المستخدم بيحسها هي الـ Spam اللي عدى والرسائل المهمة اللي اتحجبت. الـ F1 بيوازن Precision وRecall، لكن فريق المنتج ممكن يفضل Recall أعلى لو تفويت Spam مكلف، أو Precision أعلى لو حجب رسالة حقيقية أسوأ. اختيار الـ Metric قرار منتج مبني على الدليل، مش رقم بنختاره لأنه شكل حلو في التقرير.",
            ["kp-2", "kp-3"],
        ),
        (
            "الـ Calibration سؤال مختلف عن الـ Ranking. Model بيقول 0.9 لازم يكون صح حوالي 90% من المرات بين الأمثلة اللي قال عليها 0.9. Model ممكن يرتب الأمثلة كويس لكن احتمالاته مش معايرة. ده مهم لما الاحتمال نفسه بيحرك قرار، زي ترتيب مراجعة أو تحديد أولوية. الـ Reliability Diagram وCalibration Error بيكشفوا الفرق اللي الـ Accuracy لوحدها بتخفيه. وفي البيانات غير المتوازنة، لازم نختار الـ Metric والـ Threshold بحذر. الـ ROC AUC مفيد للمقارنة، لكنه ممكن يخفي أداء ضعيف لمجموعة معينة. التقييم الجيد بيجمع أكثر من رقم: Confusion Matrix، Subgroups، Calibration، وفحص يدوي للأخطاء.",
            ["kp-2", "kp-3"],
        ),
        (
            "لما البيانات محدودة، Cross-Validation أدق من Split واحد. بنقسم البيانات لـ Folds، كل Fold يبقى Validation مرة، والباقي Training. الناتج المتوسط والانحراف بيوضحوا استقرار النتيجة. لو Model ممتاز في Fold وضعيف في Fold تاني، النتيجة مش موثوقة. لازم الـ Preprocessing يتعمل جوه كل Fold، والـ Split يحترم وحدة التعميم: مريض، مستخدم، أو جهاز، مش صف عشوائي. الـ Cross-Validation مش علاج لتحيز البيانات؛ لو كل الـ Folds من نفس المستشفى أو الكاميرا أو الفترة الزمنية، التقدير لسه ممكن ما ينفعش في مكان جديد. لكنها أداة مهمة لتقليل الحظ في التقييم ولاختيار Model بثبات.",
            ["kp-1", "kp-3"],
        ),
    ],
    "scene-003": [
        (
            "في Python، scikit-learn بيدي Interface موحد. حمّل الجدول في DataFrame، افصل أعمدة الـ Features عن الـ Label، واقسم الصفوف لـ Training وTest. اعمل fit للـ Scaler على Features التدريب، وبعدين حوّل الاتنين بالـ Scaler المجمد. اعمل fit لـ Linear Regression أو Logistic Regression، توقع على Test، واحسب الـ Metric اللي يناسب القرار. في الـ Clustering، اعمل fit لـ KMeans وافحص أحجام الـ Clusters ومتوسطات الـ Features. احفظ الـ Scaler والـ Model مع بعض، سجل النسخة، وشغّل Input صغير خلال الـ Pipeline المحفوظ كاختبار Regression. استدعاءات المكتبة قصيرة، لكن الانضباط هو المهم: مفيش Test Leakage، مفيش Tuning على Test، ومفيش ادعاء إن Score عالي يثبت فايدة حقيقية. Pipeline قابل للتكرار أسهل في المراجعة والتحسين والنشر الآمن.",
            ["kp-1", "kp-2"],
        ),
        (
            "النشر بيضيف مخاطر جديدة. تخيل Model Fraud دقيق في الاختبار. في الإنتاج، مزيج المعاملات بيتغير في العطلة، طريقة دفع جديدة بتظهر، وInputs الـ Model بتتحرك. الفريق محتاج Dashboards لتوزيع الـ Inputs ومعدلات التوقع وتقارير أخطاء المراجعين. زيادة مفاجئة في False Positives ممكن تكلف العملاء؛ وانخفاض مفاجئ في التنبيهات ممكن يخفي Fraud. لازم يكون فيه Trigger للـ Retraining متحدد مقدماً، والـ Model الجديد يعدي نفس الـ Validation والـ Shadow Testing. لازم يكون فيه Rollback. الهدف مش Model ما بيتغيرش؛ الهدف نظام بيكتشف التغيير ويتصرف بأمان. ده الفرق بين Notebook تجربة وأداة إنتاج.",
            ["kp-3"],
        ),
        (
            "مثال Recommender بيجمع كل الأفكار. عندنا users وitems وتفاعلات زي clicks وpurchases. الـ Features ممكن تكون تاريخ المستخدم وخصائص الـ Item والسياق. الـ Label ممكن يكون click أو purchase أو rating. بنقسم زمنياً، مش عشوائياً، عشان ما نسرّبش المستقبل. نقيس Precision وRecall وNDCG حسب القرار، ونفحص Subgroups زي المستخدمين الجدد. بعد النشر، نراقب الـ Drift ونحدّث الـ Model بشكل منضبط. وفي الآخر، المسؤولية مهمة: نوضح حدود النظام، نحمي الخصوصية، ونسمح بالتصحيح. الـ Machine Learning أداة قوية لما البيانات والتعريف والتقييم يكونوا صادقين. شكراً لمتابعتكم، وخلوا أهم عادة: اربطوا كل قرار تقني بالدليل.",
            ["kp-2", "kp-3"],
        ),
        (
            "اختيار الـ Model جزء من الـ Workflow. ابدأ بـ Baseline بسيط، وقارنه بـ Model أعقد باستخدام Validation وCross-Validation. لو الفرق صغير، فضّل الأبسط لأنه أسهل في الشرح والمراجعة والصيانة. لو الفرق كبير ومستقر عبر Folds، ممكن التعقيد يستحق. الـ Cross-Validation بتقسم البيانات لفolds، كل fold يبقى Validation مرة، والناتج المتوسط والانحراف بيوضحوا حساسية النتيجة للـ Split. لو التباين عالي، النتيجة مش موثوقة. كمان لازم نتأكد إن الـ Preprocessing بيتعمل جوه كل Fold، مش على كل البيانات قبل التقسيم. القرار الجيد مش أعلى Score؛ القرار الجيد هو الأبسط اللي بيحقق فرق حقيقي ومستقر وقابل للتفسير.",
            ["kp-1", "kp-2"],
        ),
        (
            "في النشر، المسؤولية مش رفاهية. لازم نوضح الاستخدام المقصود والحدود المعروفة، ونحمي خصوصية المستخدمين، ونراجع الأداء لمجموعات مختلفة. Model Card قصير ممكن يسجل البيانات والـ Metrics والقيود وشخص المراجعة. لازم يكون فيه قناة للإبلاغ عن توقع غلط، وخطة Rollback، ومراجعة دورية. لو النظام بيأثر على قرار مهم، لازم يكون فيه إنسان في الحلقة. الـ Monitoring مش بس للـ Accuracy؛ كمان لتوزيع الـ Inputs ومعدل التوقعات والشكاوى. وأهم درس: الـ Machine Learning أداة تعليمية قوية لما نستخدمها بوعي، ونفهم إن النتيجة إحصائية مش حقيقة مطلقة. كده نكون خلصنا الرحلة من الفكرة لحد النشر.",
            ["kp-3"],
        ),
        (
            "لو الـ Model أداؤه ضعيف، فيه Checklist قبل تغيير الـ Architecture. الأول: هل البيانات نظيفة والـ Labels متسقة؟ الثاني: هل الـ Features متاحة وقت الـ Prediction ومقياسها صح؟ الثالث: هل الـ Split سليم ومفيش Leakage؟ الرابع: هل الـ Metric مناسب للقرار؟ الخامس: هل الـ Baseline اتحسب صح؟ بعد كده نجرّب Learning Rate مختلفة، Regularization، أو Features أحسن. لو Training Loss عالي والValidation عالي، غالباً Underfitting. لو Training منخفض والValidation عالي، غالباً Overfitting. لو الاتنين متذبذبين، مشكلة استقرار. التشخيص المنظم أنفع من تجربة Models عشوائية. وأخيراً، وثّق كل تجربة عشان تعرف إيه اللي اشتغل وإيه اللي ضيّع وقت. وفي الآخر، النشر مش نهاية المشروع. لازم مراقبة مستمرة، ومراجعة للأخطاء، وتحديث للـ Model لما البيانات تتغير. ولازم يكون فيه توثيق واضح للاستخدام والحدود، وقناة للمستخدم يبلغ عن توقع غلط. الـ Machine Learning الناجح هو نظام بيتحسن بالدليل، مش Model ثابت. وكل ما الفريق يوثق ويقيس ويراجع، كل ما القرار يبقى أأمن وأنفع. دي الخلاصة اللي نخرج بيها من الدرس. وأهم حاجة إننا نسأل: هل النتيجة دي نافعة للمستخدم؟ وهل الأخطاء مقبولة؟ وهل فيه بديل أبسط؟ الأسئلة دي بتوجه الفريق قبل أي قرار تقني، وبتخلي الدرس قابل للتطبيق مش مجرد معلومات. ولو الإجابة مش واضحة، يبقى محتاجين بيانات أو تقييم أحسن قبل ما نكمل. كده نكون خلصنا رحلة كاملة من الفكرة لحد المسؤولية. الدرس ده بداية، والمهم إنكم تجربوا على بيانات صغيرة وتتابعوا النتائج. وتفتكروا إن الـ Model مش سحر، هو رياضيات وبيانات وقرارات. صح. كمان. وكمان نراجع قبل النشر. دايماً.",
            ["kp-1", "kp-2", "kp-3"],
        ),
    ],
}


def scene_script(scene: dict) -> dict:
    segments = list(scene["segments"]) + list(
        EXTRA_AR.get(scene["scene_id"], [])
    )
    count = len(segments)
    duration = round(600.0 / count, 3)
    return {
        "schema_version": "1.0",
        "scene_id": scene["scene_id"],
        "language": "ar-EG",
        "segments": [
            {
                "segment_id": f"seg-{index}",
                "text": text,
                "estimated_duration_seconds": duration,
                "key_point_ids": key_ids,
            }
            for index, (text, key_ids) in enumerate(segments, 1)
        ],
        "key_points": [
            {
                "key_point_id": key_id,
                "text": text,
                "source_ids": [scene["source"]],
                "importance": importance,
            }
            for key_id, text, importance in scene["key_points"]
        ],
        "delivery_notes": ["اتكلم بهدوء ووضوح، وخد وقفة قصيرة بين الجمل."],
    }


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    output = root / "artifacts" / "project_completion" / "arabic_scripts.json"
    output.write_text(
        json.dumps(
            {
                "language": "ar-EG",
                "plan": PLAN_DRAFT,
                "scripts": [scene_script(scene) for scene in SCENES],
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    for scene in SCENES:
        words = sum(len(text.split()) for text, _ in scene["segments"])
        words += sum(
            len(text.split()) for text, _ in EXTRA_AR.get(scene["scene_id"], [])
        )
        print(scene["scene_id"], words)
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
