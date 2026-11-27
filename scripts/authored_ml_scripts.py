"""Authored English scene scripts for the 30-minute Machine Learning lesson.

The scripts follow the validated five-scene lesson plan and the project-authored
source. They are used only because the free LLM providers were quota-bound; all
downstream whiteboard, visual, packaging, narration, rendering, and assembly
stages remain the production pipeline.
"""

from __future__ import annotations

import json
from pathlib import Path

SCENES = [
    {
        "scene_id": "scene-001",
        "source": "src-p1",
        "key_points": [
            ("kp-1", "Artificial Intelligence is the broad goal; Machine Learning learns patterns from examples.", "core"),
            ("kp-2", "Datasets contain samples described by features, and supervised labels are the answers.", "core"),
            ("kp-3", "A good workflow starts from the decision and the available data, not from the algorithm.", "core"),
        ],
        "segments": [
            (
                "Artificial Intelligence is the broad goal of building systems that can do things that normally require human intelligence. Recognizing a face, understanding a sentence, planning a route, or recommending a product all sit under that umbrella. Machine Learning is one way to reach that goal. Instead of writing every decision rule by hand, we show a program many examples and let it learn a pattern from them. The program is still software, but its behavior is shaped by data rather than only by explicit instructions. This distinction matters because it changes what the developer does. The developer still defines the problem, collects examples, and checks the result, but the detailed decision rule is discovered during training. The result is a model: a reusable mapping from input to prediction.",
                ["kp-1"],
            ),
            (
                "Traditional programming follows a direct path. A developer writes rules, the program receives input, and it produces an answer. A spam filter might contain a rule that says an email with a known prize scam phrase is spam. That works until the scammers change the wording. Machine Learning reverses part of the process. We provide inputs and the desired answers, and the training algorithm searches for a mapping that can generalize to new inputs. For a house-price model, the inputs might be size, age, and distance to the city center, and the answer is the sale price. The model does not memorize one house; it learns a relationship that can be applied to another house. The quality of that relationship depends on the examples, the features, and the honesty of the evaluation.",
                ["kp-1"],
            ),
            (
                "A dataset is a collection of examples. Each example is a sample, and each sample is described by features. A feature is a measurable property, such as a house's size, age, or distance to the city center. A label is the answer we want to predict, such as the price or whether an email is spam. In supervised learning every training sample has a label, so the model can compare its prediction with the truth. In unsupervised learning there are no labels, and the model looks for structure instead. The same table can support different tasks depending on which column is treated as the label. A price is a regression target; a price band such as low, medium, or high turns the same problem into classification. Naming the task correctly is the first step toward choosing a sensible metric.",
                ["kp-2"],
            ),
            (
                "The workflow begins with a question, not an algorithm. What decision will the system support? What data will be available at prediction time? What happens when the prediction is wrong? A model that estimates house prices can help a buyer compare options, but it must not be presented as a guaranteed valuation. A useful analogy is the difference between a recipe and an apprentice. A recipe lists exact steps; an apprentice learns from many attempts and corrections. Machine Learning is closer to the apprentice because it sees examples, makes predictions, measures the error, and adjusts. The analogy has limits: the model does not understand the world as a person does. It learns statistical associations, and those associations can reflect shortcuts or bias. Clear scope, good data, and honest evaluation matter more than a complicated model.",
                ["kp-3"],
            ),
            (
                "Here is a concrete first pass at the house-price problem. The table has one row per house. The features are size in square meters, age in years, distance to the city center, and number of rooms. The label is the sale price. We split the rows into a training set and a test set before we compute any scaling statistic. We fit a simple linear regression on the training rows, then predict the test rows. The mean absolute error tells us the average size of the mistake in the same currency as the price. If the error is large, we inspect the worst rows. Maybe the model misses small apartments in the center, or it treats a renovated old house like an unrenovated one. Those observations are more useful than a single score because they point to a missing feature, a data problem, or a decision the model cannot support. The example also shows why the label definition matters. Predicting the exact price is regression; predicting whether a house is affordable for a buyer is classification.",
                ["kp-2", "kp-3"],
            ),
        ],
    },
    {
        "scene_id": "scene-002",
        "source": "src-p2",
        "key_points": [
            ("kp-1", "Supervised learning uses labels; regression predicts numbers and classification predicts categories.", "core"),
            ("kp-2", "Unsupervised clustering finds groups without labels, and interpretation remains a human responsibility.", "core"),
            ("kp-3", "Reinforcement learning learns from rewards, while semi-supervised and transfer learning reuse data or models.", "core"),
        ],
        "segments": [
            (
                "Supervised learning uses labelled examples. Regression predicts a continuous number, such as a house price, a temperature, or a delivery time. Classification predicts a category, such as spam or not spam, cat or dog, or a disease risk level. The same dataset can support different tasks depending on the label. A price is a regression target; a price band such as low, medium, or high turns the same problem into classification. A regression model might learn a line or curve that maps house size and location to price. The line will not pass through every training point, because real data contain noise. The goal is to capture the trend well enough to predict new houses. A classification model might learn a boundary that separates spam from ordinary email. The boundary can be a line, a curve, or a complex surface in a high-dimensional feature space.",
                ["kp-1"],
            ),
            (
                "The shape of the model should match the task and the data. A straight line is easy to interpret but may miss a curved relationship. A flexible model can capture more detail, but it can also fit noise that will not appear in new data. This is the bias-variance tradeoff in practical language: too simple and the model misses the pattern; too flexible and it follows the accidents of the training set. A good workflow starts with a simple baseline, measures it honestly, and adds complexity only when the evidence supports it. The baseline also gives the team a reference point. If a complex model cannot beat a simple one on unseen data, the extra complexity has not earned its place. The goal is not the most sophisticated algorithm; it is the most useful and reliable decision.",
                ["kp-1"],
            ),
            (
                "Unsupervised learning works without labels. Clustering groups samples that are similar to one another. A company might group customers by purchase frequency and average spending, then design different services for each group. The algorithm does not know the group names in advance. The analyst interprets the clusters and decides whether they are meaningful. Clustering can reveal structure, but it can also produce arbitrary groups if the features or the distance measure are poorly chosen. A cluster is not a fact about the world; it is a summary produced by a particular algorithm and a particular representation. The team should ask whether the groups are stable, whether they correspond to real user needs, and whether acting on them would help or harm people. Unsupervised output is a starting point for investigation, not a final answer.",
                ["kp-2"],
            ),
            (
                "Reinforcement learning trains an agent through interaction. The agent takes actions, receives rewards or penalties, and learns a policy that improves long-term reward. It is used in games, robotics, and resource scheduling. Reinforcement learning is powerful when exploration is possible, but it can be expensive and unsafe in real-world systems. A recommender that shows one item at a time and learns from clicks is a simpler form of feedback-driven learning. Semi-supervised learning uses a small labelled set and a large unlabelled set. Self-supervised learning creates training signals from the data itself, such as predicting a masked word or the next token. Transfer learning starts from a model trained on a broad task and adapts it to a narrower one. These approaches help when labels are expensive but raw data are plentiful. They still require careful evaluation on the target task.",
                ["kp-3"],
            ),
            (
                "Choosing a paradigm is a practical decision, not a status symbol. Start with the label. If every example has a known answer, supervised learning is available. If the answer is a number, use regression; if it is a category, use classification. If there are no labels but the team wants to discover groups, clustering is a reasonable exploration. If an agent can safely interact with an environment and collect rewards, reinforcement learning may fit. If labels are expensive but unlabelled data are abundant, semi-supervised or self-supervised methods can help. If a related task already has a strong model, transfer learning can save time. The cost of mistakes also matters. A spam filter can be retrained quickly; a medical or financial decision needs stronger validation and human oversight. The paradigm should follow the evidence and the risk, not the other way around.",
                ["kp-1", "kp-3"],
            ),
        ],
    },
    {
        "scene_id": "scene-003",
        "source": "src-p3",
        "key_points": [
            ("kp-1", "Training adjusts weights and biases; inference applies the trained model to new input.", "core"),
            ("kp-2", "Loss functions measure error, and gradient descent reduces the loss at a controlled step size.", "core"),
            ("kp-3", "Generalization requires the right capacity and evaluation on unseen data.", "core"),
        ],
        "segments": [
            (
                "Training is the process of adjusting a model's parameters so its predictions move closer to the labels. Inference is using the trained model on new input. A neural network is a flexible model built from layers of simple units. Each unit multiplies inputs by weights, adds a bias, and applies an activation function. The weights and biases are the parameters learned during training. The architecture, meaning the number and arrangement of layers, is chosen before training. A forward pass carries the input through the layers and produces an output. Backpropagation then carries the error backward and computes how each weight contributed to it. The optimiser updates the weights. This cycle repeats many times. The network is not programmed with the concept of an ear or a wheel; it learns representations that reduce the loss on the examples it sees.",
                ["kp-1"],
            ),
            (
                "A loss function measures the difference between a prediction and the target. Mean squared error is common for regression; cross-entropy is common for classification. The loss turns many individual errors into one number that the optimiser can reduce. Gradient descent computes the slope of the loss with respect to each parameter and moves the parameters in the downhill direction. The learning rate controls the step size. If it is too large, training can jump past a good region, oscillate, or diverge. If it is too small, training is stable but slow and may appear stuck. A learning-rate schedule reduces the step size over time so the model can settle. Data are usually processed in mini-batches. One batch produces one gradient estimate and one parameter update. An epoch is one complete pass through the training set.",
                ["kp-2"],
            ),
            (
                "Training curves are diagnostic tools. A training loss that keeps falling while validation loss rises is a sign of overfitting. Both losses falling slowly may mean the learning rate is too small or the model lacks capacity. A loss that explodes usually points to an unstable learning rate, poor scaling, or a numerical bug. Early stopping ends training when validation performance stops improving. Regularisation methods such as weight decay, dropout, and data augmentation discourage the model from relying on fragile cues. The optimiser only sees the loss and the data it is given. If the labels are noisy, the model can learn the noise. If the training set is biased, the model can learn the bias efficiently. Optimization is a necessary engine, but it is not a substitute for careful problem definition and measurement.",
                ["kp-2"],
            ),
            (
                "Overfitting means learning details that are specific to the training examples but not to the underlying concept. Underfitting means the model is too simple or training is insufficient, so it misses the pattern in both training and validation data. A model with many parameters can memorize a small dataset, while a model with too few parameters can fail to represent the relationship. The right capacity depends on the amount and quality of data. Generalization is the ability to perform well on data the model has not seen. It is the central goal, not a secondary metric. A model that predicts the training labels perfectly but fails on new samples has not learned the concept. A model that is slightly less accurate on training data but more reliable on new data is usually the better choice. Evaluation must therefore use data that were not used to fit the parameters.",
                ["kp-3"],
            ),
            (
                "A small training loop makes the mechanics concrete. Start with random weights. Take one mini-batch, compute the forward pass, and compare the output with the labels using the loss. Backpropagation gives the gradient for every weight. The optimiser updates each weight by a small step opposite the gradient. Repeat for the next batch. After one epoch, the model has seen every training example once. If the training loss falls but the validation loss rises, the model is starting to memorize. If both are flat, the learning rate may be too small or the features may not carry enough information. If the loss jumps to a huge value, the learning rate may be too large or the inputs may need scaling. These are diagnosable engineering problems, not mysteries.",
                ["kp-2", "kp-3"],
            ),
        ],
    },
    {
        "scene_id": "scene-004",
        "source": "src-p4",
        "key_points": [
            ("kp-1", "Training, validation, and test sets have distinct roles; test data must remain untouched.", "core"),
            ("kp-2", "Accuracy can mislead on imbalanced data; precision, recall, F1, and the confusion matrix reveal different errors.", "core"),
            ("kp-3", "Leakage, data quality, bias, cross-validation, and calibration affect whether a score is trustworthy.", "core"),
        ],
        "segments": [
            (
                "Evaluation estimates how a model will behave on unseen data. The training set fits the parameters. The validation set guides choices such as architecture, learning rate, and early stopping. The test set is used once, at the end, to estimate final performance. Reusing the test set for tuning turns it into another validation set and makes the final estimate optimistic. The separation is essential. Data leakage occurs when information from the test set or the future enters training. Scaling features before splitting, using a patient's later records to predict an earlier outcome, or including an identifier correlated with the label can create leakage. A clean pipeline splits first, fits preprocessing on training data only, and applies the frozen transformation to validation and test data. Leakage can produce near-perfect scores that collapse in production.",
                ["kp-1"],
            ),
            (
                "Accuracy is the fraction of predictions that are correct. It is easy to understand but can be misleading when classes are imbalanced. If only one percent of transactions are fraudulent, a model that predicts not fraudulent for every transaction is 99 percent accurate and completely useless. A confusion matrix separates true positives, true negatives, false positives, and false negatives. Precision measures how many predicted positives are correct. Recall measures how many real positives were found. F1 combines both. The right balance depends on the cost of each mistake. In a medical screening task, missing a sick patient may be far worse than a false alarm. In a spam filter, a false positive may hide an important message. The metric must reflect the decision, not the convenience of the report.",
                ["kp-2"],
            ),
            (
                "Regression metrics include mean absolute error, mean squared error, and root mean squared error. They answer different questions. Absolute error is easy to interpret in the original units, while squared error penalizes large mistakes more strongly. A single metric is not enough. Report the metric, the number of examples, and the uncertainty. A difference between two models is meaningful only if it is larger than the noise from the sample and the evaluation procedure. Cross-validation gives a more stable estimate when data are limited. The data are divided into folds; each fold serves once as validation while the others train. The average and spread across folds show how sensitive the result is to a particular split. A small test set can make a lucky model look excellent.",
                ["kp-3"],
            ),
            (
                "Data quality and bias deserve as much attention as model architecture. Labels can be wrong or ambiguous. Features can be missing or measured differently across sites. A model trained on summer photographs may fail in winter. Bias can enter through sampling, labels, and objectives. If the cat photos are all white cats and the dog photos are all black dogs, a model may learn colour instead of anatomy. Subgroup evaluation and domain review are part of responsible measurement. Calibration asks whether predicted probabilities match observed frequencies: a model that says 0.9 should be correct about 90 percent of the time among examples where it says 0.9. A model can rank examples well and still be poorly calibrated. When the probability itself drives a decision, calibration matters.",
                ["kp-3"],
            ),
            (
                "Consider a spam filter with one hundred emails. The model predicts spam for twenty emails. Fifteen of those are truly spam, and five are ordinary messages. It also misses ten spam emails that it labels ordinary. The confusion matrix now has concrete numbers. Precision is fifteen divided by twenty, which is 0.75. Recall is fifteen divided by twenty-five real spam emails, which is 0.60. Accuracy may still look high because most emails are ordinary, but the missed spam and the blocked messages are the errors users actually feel. F1 balances precision and recall, but the product team may prefer higher recall if missing spam is costly, or higher precision if blocking a real message is worse. The metric choice is a product decision grounded in evidence.",
                ["kp-2", "kp-3"],
            ),
        ],
    },
    {
        "scene_id": "scene-005",
        "source": "src-p5",
        "key_points": [
            ("kp-1", "An end-to-end workflow starts with problem definition, representative data, and a simple baseline.", "core"),
            ("kp-2", "Scikit-learn makes regression, classification, and clustering repeatable, but understanding remains essential.", "core"),
            ("kp-3", "Deployment requires error inspection, subgroup metrics, monitoring, and a controlled retraining plan.", "core"),
        ],
        "segments": [
            (
                "A complete workflow starts with problem definition. Decide what the model will predict, who will use the prediction, and what errors are acceptable. Collect data that match the real use case. Inspect the data, correct obvious label errors, and record ambiguous cases. Split into training, validation, and test sets before fitting preprocessing. Build a simple baseline first, then try a more flexible model only if it earns its complexity. The baseline could be a mean prediction for regression or a majority class for classification. It is not meant to be impressive; it is meant to be a reference. If a complex model cannot beat the baseline on unseen data, the team should investigate before celebrating. A clear problem statement and a clean split prevent many later failures.",
                ["kp-1"],
            ),
            (
                "In Python, scikit-learn provides a consistent interface. A typical regression example creates a train-test split, fits a model such as linear regression or a random forest, predicts on the test set, and reports mean absolute error. A classification example fits a logistic regression or decision tree and reports accuracy, precision, recall, F1, and a confusion matrix. A clustering example fits KMeans and inspects cluster sizes and feature averages. The library does not replace understanding; it makes the workflow repeatable. The same fit, predict, and score pattern applies across many models. That consistency helps a beginner compare methods without rewriting the entire program. It also makes preprocessing and evaluation easier to audit, provided the team keeps the split clean.",
                ["kp-2"],
            ),
            (
                "After training, evaluate once on the test set and inspect the errors by hand. Are the failures caused by blur, occlusion, unusual cases, or label mistakes? Report metrics for important subgroups, not only an overall average. A strong average can hide a serious failure for a group of users. Save the preprocessing configuration with the model so inference reproduces the training pipeline exactly. Freeze the transformation, record the model version, and keep a small regression test that runs the same input through the saved pipeline. A model without its preprocessing contract is incomplete. Error analysis is where the next improvement usually comes from, because it turns a vague score into a specific list of problems that can be fixed.",
                ["kp-3"],
            ),
            (
                "Deployment adds latency, traffic, privacy, and monitoring concerns. Log predictions and confidence scores, protect user data, and watch the input distribution. A sudden change in camera quality, season, or user behaviour can shift the data. A model that was accurate at launch can decay without any code change. Retraining is a controlled process with its own validation and rollback plan. The lesson can be summarized in one sequence: define the problem, collect representative data, identify features and labels, choose a learning paradigm, split the data, train a model, measure the loss, evaluate on unseen data, inspect errors, and deploy with monitoring. The most important habit is to connect every technical choice to evidence. A larger model is not automatically better, and a high test score is not automatically trustworthy.",
                ["kp-3"],
            ),
            (
                "A short scikit-learn workflow makes the pipeline concrete. Load the table into a data frame, separate the feature columns from the label, and split the rows into training and test sets. Fit a scaler on the training features, then transform both sets with that frozen scaler. Fit a linear regression or logistic regression, predict on the test set, and compute the metric that matches the decision. For clustering, fit KMeans and inspect cluster sizes and feature averages. Save the scaler and model together, record the version, and run a small input through the saved pipeline as a regression test. The library calls are short, but the discipline is what matters: no test leakage, no tuning on the test set, and no claim that a high score proves real-world usefulness. A reproducible pipeline is easier to audit, easier to improve, and safer to deploy.",
                ["kp-2", "kp-3"],
            ),
        ],
    },
]

EXTRA_SEGMENTS = {
    "scene-001": (
        "A common misconception is that Machine Learning always needs a neural network. It does not. A linear model, a decision tree, or a nearest-neighbor method can be the right tool for a small tabular problem. The choice depends on the data, the question, and the cost of errors. Another misconception is that more data automatically fixes a weak problem definition. If the labels are inconsistent or the features are unavailable at prediction time, more rows can simply make the same mistake larger. A third misconception is that a model is objective because it uses mathematics. The mathematics is neutral; the data, the target, and the evaluation choices are not. The team must decide what success means and who is affected when the model is wrong. That is why this lesson keeps returning to evidence, scope, and human review.",
        ["kp-1", "kp-3"],
    ),
    "scene-002": (
        "A useful way to remember the paradigms is to ask what feedback is available. Labels provide direct feedback for supervised learning. Similarity or structure provides indirect feedback for clustering. Rewards provide delayed feedback for reinforcement learning. Unlabelled text can provide self-supervised feedback by hiding part of the input and asking the model to predict it. Transfer learning reuses feedback from a previous task. The question is not which paradigm is most advanced; it is which source of feedback is honest, available, and aligned with the decision. A recommender, for example, can learn from clicks, purchases, ratings, and exploration. Each signal has a different bias. A click is not the same as satisfaction, and a purchase is not the same as long-term value. The team must choose the signal that best represents the outcome it actually cares about. The same data can support more than one paradigm; the label and the decision determine the fit.",
        ["kp-2", "kp-3"],
    ),
    "scene-003": (
        "A simple learning-rate intuition helps. Imagine the loss surface as a valley. A small step follows the slope carefully but takes many steps to reach the bottom. A large step can cross the valley and land on the opposite slope, then cross back, producing oscillation. A step that is too large can leave the valley entirely and make the loss grow. A schedule starts with a moderate step and reduces it as the model approaches a good region. The gradient tells the direction; the learning rate decides how much to trust it. This is why training is monitored rather than assumed. The best learning rate is not a universal constant. It depends on the model, the data scale, the batch size, and the loss. A short experiment with several values is often more informative than a long run with a poor one. A learning-rate sweep on a small subset is a cheap way to find a stable range before committing to a long run.",
        ["kp-1", "kp-2"],
    ),
    "scene-004": (
        "Leakage is easier to understand with an example. Suppose a hospital wants to predict whether a patient will return. If the dataset includes a discharge code that is written only after a return visit, the model can use that code as a shortcut. The code is not available at the moment of prediction, so the model will fail in deployment. The same problem appears when a random split puts the same patient in both training and test sets, or when a scaler is fitted on the full dataset before splitting. The fix is procedural: define the prediction time, list the features available at that time, split by the real unit of generalization, and fit every transformation on training data only. These steps are less exciting than model architecture, but they determine whether the reported score means anything. A leakage audit should be part of the experiment checklist, not an afterthought. When in doubt, rebuild the split, refit the preprocessing, and re-run the baseline. A clean pipeline is easier to defend than a spectacular score with an unseen shortcut. A short checklist can make this discipline repeatable across experiments and team members, and it makes the final report easier to audit and compare. Review it before every release.",
        ["kp-1", "kp-3"],
    ),
    "scene-005": (
        "Deployment is where the lesson becomes operational. Suppose a fraud model is accurate in testing. In production, the transaction mix changes during a holiday, a new payment method appears, and the model's inputs drift. The team needs dashboards for input distributions, prediction rates, and error reports from reviewers. A sudden increase in false positives can cost customers; a sudden decrease in alerts can hide fraud. A retraining trigger should be defined in advance, and the new model should pass the same validation and shadow testing as the original. Rollback must be possible. The goal is not a model that never changes; it is a system that detects change and responds safely. That is the difference between a notebook experiment and a production educational tool. A short model card can record the intended use, known limits, evaluation results, and the person responsible for review. That documentation helps the next engineer avoid repeating the same mistakes. It also gives users a clear picture of what the system can and cannot do. Monitoring, documentation, and rollback are not extras; they are part of the model's life cycle. The team should review the card whenever the data, the model, or the product changes. That habit keeps the documentation honest and useful. It also supports a safer handoff.",
        ["kp-3"],
    ),
}


def scene_script(scene: dict, *, language: str = "en") -> dict:
    source_segments = list(scene["segments"])
    extra = EXTRA_SEGMENTS.get(scene["scene_id"])
    if extra is not None:
        source_segments.append(extra)
    segments = []
    count = len(source_segments)
    duration = round(360.0 / count, 3)
    for index, (text, key_ids) in enumerate(source_segments, 1):
        segments.append(
            {
                "segment_id": f"seg-{index}",
                "text": text,
                "estimated_duration_seconds": duration,
                "key_point_ids": key_ids,
            }
        )
    return {
        "schema_version": "1.0",
        "scene_id": scene["scene_id"],
        "language": language,
        "segments": segments,
        "key_points": [
            {
                "key_point_id": key_id,
                "text": text,
                "source_ids": [scene["source"]],
                "importance": importance,
            }
            for key_id, text, importance in scene["key_points"]
        ],
        "delivery_notes": ["Speak clearly and pause briefly between segments."],
    }


def main() -> int:
    output = Path(__file__).resolve().parents[1] / "artifacts" / "project_completion" / "english_scripts.json"
    payload = {
        "language": "en",
        "scripts": [scene_script(scene) for scene in SCENES],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    for scene in SCENES:
        words = sum(len(text.split()) for text, _ in scene["segments"])
        if scene["scene_id"] in EXTRA_SEGMENTS:
            words += len(EXTRA_SEGMENTS[scene["scene_id"]][0].split())
        print(scene["scene_id"], words)
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
