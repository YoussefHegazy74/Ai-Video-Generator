#!/usr/bin/env python
"""Build the five-section Machine Learning source for the dual-language videos."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "benchmarks" / "long_form" / "v1" / "source"
TITLE = "Machine Learning: Concepts, Methods, and Workflow"
SECTIONS = [
    (
        "Artificial Intelligence and Machine Learning",
        [
            "Artificial Intelligence is the broad goal of building systems that can perform tasks that normally require human intelligence: recognizing an image, understanding language, planning a route, or recommending a product. Machine Learning is one approach to that goal. Instead of writing every decision rule by hand, we give a program many examples and let it learn a pattern. The program is still software, but its behavior is shaped by data rather than only by explicit instructions.",
            "Traditional programming follows a direct path: a developer writes rules, the program receives input, and it produces an answer. A rule might say that an email containing a known prize scam phrase is spam. That works until the scammers change the wording. Machine Learning reverses part of the process: we provide inputs and the desired answers, and the training algorithm finds a mapping that can generalize to new inputs. The mapping is called a model.",
            "A dataset is a collection of examples. Each example is a sample, and each sample is described by features. A feature is a measurable property, such as a house's size, age, and distance to the city center. A label is the answer we want to predict, such as the house price or whether an email is spam. In supervised learning every training sample has a label. The model learns from the relationship between features and labels.",
            "The workflow begins with a question, not an algorithm. What decision will the system support? What data will be available at prediction time? What happens when the prediction is wrong? A model that predicts house prices can be useful for a buyer, but it must not be presented as a guaranteed valuation. Clear scope, good data, and honest evaluation matter more than choosing the most complicated model.",
            "A useful analogy is the difference between a recipe and a apprentice. A recipe lists exact steps; an apprentice learns from many attempts and corrections. Machine Learning is closer to the apprentice: it sees examples, makes predictions, measures the error, and adjusts. The analogy has limits, because the model does not understand the world as a person does. It learns statistical associations. Those associations can be useful, but they can also reflect shortcuts or bias in the data. The teacher must explain both the power and the limits of the method.",
        ],
    ),
    (
        "Learning Paradigms and Task Types",
        [
            "Supervised learning uses labelled examples. Regression predicts a continuous number, such as a house price, temperature, or delivery time. Classification predicts a category, such as spam or not spam, cat or dog, or a disease risk level. The same dataset can support different tasks depending on the label. A price is a regression target; a price band such as low, medium, or high turns the same problem into classification.",
            "A regression model might learn a line or curve that maps house size and location to price. The line will not pass through every training point, because real data contain noise. The goal is to capture the trend well enough to predict new houses. A classification model might learn a boundary that separates spam from ordinary email. The boundary can be a line, a curve, or a complex surface in a high-dimensional feature space.",
            "Unsupervised learning works without labels. Clustering groups samples that are similar to one another. A company might group customers by purchase frequency and average spending, then design different services for each group. The algorithm does not know the group names in advance. The analyst interprets the clusters and decides whether they are meaningful. Clustering can reveal structure, but it can also produce arbitrary groups if the features or distance measure are poorly chosen.",
            "Reinforcement learning trains an agent through interaction. The agent takes actions, receives rewards or penalties, and learns a policy that improves long-term reward. It is used in games, robotics, and resource scheduling. Reinforcement learning is powerful when exploration is possible, but it can be expensive and unsafe in real-world systems. A recommender that shows one item at a time and learns from clicks is a simpler form of feedback-driven learning.",
            "Practical examples make the paradigms concrete. A house-price model is supervised regression. A spam filter is supervised classification. Customer grouping is unsupervised clustering. A product recommender combines supervised signals such as clicks and purchases with exploration. A game-playing agent may use reinforcement learning. The task, the available labels, and the cost of mistakes determine which paradigm fits.",
            "Semi-supervised learning uses a small labelled set and a large unlabelled set. Self-supervised learning creates training signals from the data itself, for example predicting a masked word or the next token. Transfer learning starts from a model trained on a broad task and adapts it to a narrower one. These approaches are common when labels are expensive but raw data are plentiful. They still require careful evaluation on the target task, because a source domain that looks similar may differ in the details that matter.",
        ],
    ),
    (
        "Training, Inference, and Generalization",
        [
            "Training is the process of adjusting a model's parameters so its predictions move closer to the labels. Inference is using the trained model on new input. A neural network is a flexible model built from layers of simple units. Each unit multiplies inputs by weights, adds a bias, and applies an activation function. The weights and biases are the parameters learned during training. The architecture, meaning the number and arrangement of layers, is chosen before training.",
            "A loss function measures the difference between a prediction and the target. Mean squared error is common for regression; cross-entropy is common for classification. The loss turns many individual errors into one number that the optimiser can reduce. Gradient descent computes the slope of the loss with respect to each parameter and moves the parameters in the downhill direction. The learning rate controls the step size. If it is too large, training can diverge; if it is too small, training is slow.",
            "Data are usually processed in mini-batches. One batch produces one gradient estimate and one parameter update. An epoch is one complete pass through the training set. Training curves reveal problems: training loss falling while validation loss rises suggests overfitting; both losses staying high suggests underfitting; an exploding loss suggests instability. Regularisation, early stopping, dropout, and data augmentation can improve generalization.",
            "Overfitting means learning details that are specific to the training examples but not to the underlying concept. Underfitting means the model is too simple or training is insufficient, so it misses the pattern in both training and validation data. A model with many parameters can memorize a small dataset, while a model with too few parameters can fail to represent the relationship. The right capacity depends on the amount and quality of data.",
            "Generalization is the ability to perform well on data the model has not seen. It is the central goal, not a secondary metric. A model that predicts the training labels perfectly but fails on new samples has not learned the concept. A model that is slightly less accurate on training data but more reliable on new data is usually the better choice. Evaluation must therefore use data that were not used to fit the parameters.",
            "Backpropagation is the algorithm that makes neural-network training practical. It applies the chain rule from the output layer back toward the input, computing how each weight contributed to the loss. The optimiser then updates the weights. A small numerical example can make this concrete: if a weight increases the loss, the update moves it in the opposite direction; if it decreases the loss, the update reinforces it. The size of the update depends on the gradient and the learning rate, not on a human judgement about which feature is important.",
        ],
    ),
    (
        "Evaluation, Metrics, and Data Quality",
        [
            "Evaluation estimates how a model will behave on unseen data. The training set fits the parameters. The validation set guides choices such as architecture, learning rate, and early stopping. The test set is used once, at the end, to estimate final performance. Reusing the test set for tuning turns it into another validation set and makes the final estimate optimistic. The separation is essential.",
            "Accuracy is the fraction of predictions that are correct. It is easy to understand but can be misleading when classes are imbalanced. If only one percent of transactions are fraudulent, a model that predicts not fraudulent for every transaction is 99 percent accurate and completely useless. A confusion matrix separates true positives, true negatives, false positives, and false negatives. Precision measures how many predicted positives are correct. Recall measures how many real positives were found. F1 combines both.",
            "Regression metrics include mean absolute error, mean squared error, and root mean squared error. They answer different questions: absolute error is easy to interpret in the original units, while squared error penalizes large mistakes more strongly. A single metric is not enough. Report the metric, the number of examples, and the uncertainty. A difference between two models is meaningful only if it is larger than the noise from the sample and the evaluation procedure.",
            "Data leakage occurs when information from the test set or the future enters training. Scaling features before splitting, using a patient's later records to predict an earlier outcome, or including an identifier correlated with the label can create leakage. A clean pipeline splits first, fits preprocessing on training data only, and applies the frozen transformation to validation and test data. Leakage can produce near-perfect scores that collapse in production.",
            "Data quality and bias deserve as much attention as model architecture. Labels can be wrong or ambiguous. Features can be missing or measured differently across sites. A model trained on summer photographs may fail in winter. Bias can enter through sampling, labels, and objectives. If the cat photos are all white cats and the dog photos are all black dogs, a model may learn colour instead of anatomy. Subgroup evaluation and domain review are part of responsible measurement.",
            "Cross-validation gives a more stable estimate when data are limited. The data are divided into folds; each fold serves once as validation while the others train. The average and spread across folds show how sensitive the result is to a particular split. Calibration asks whether predicted probabilities match observed frequencies: a model that says 0.9 should be correct about 90 percent of the time among examples where it says 0.9. A model can rank examples well and still be poorly calibrated, which matters when the probability itself drives a decision.",
        ],
    ),
    (
        "End-to-End Workflow and Conclusion",
        [
            "A complete workflow starts with problem definition. Decide what the model will predict, who will use the prediction, and what errors are acceptable. Collect data that match the real use case. Inspect the data, correct obvious label errors, and record ambiguous cases. Split into training, validation, and test sets before fitting preprocessing. Build a simple baseline first, then try a more flexible model only if it earns its complexity.",
            "In Python, scikit-learn provides a consistent interface. A typical regression example creates a train-test split, fits a model such as linear regression or a random forest, predicts on the test set, and reports mean absolute error. A classification example fits a logistic regression or decision tree and reports accuracy, precision, recall, F1, and a confusion matrix. A clustering example fits KMeans and inspects cluster sizes and feature averages. The library does not replace understanding; it makes the workflow repeatable.",
            "After training, evaluate once on the test set and inspect the errors by hand. Are the failures caused by blur, occlusion, unusual cases, or label mistakes? Report metrics for important subgroups, not only an overall average. A strong average can hide a serious failure for a group of users. Save the preprocessing configuration with the model so inference reproduces the training pipeline exactly.",
            "Deployment adds latency, traffic, privacy, and monitoring concerns. Log predictions and confidence scores, protect user data, and watch the input distribution. A sudden change in camera quality, season, or user behaviour can shift the data. A model that was accurate at launch can decay without any code change. Retraining is a controlled process with its own validation and rollback plan.",
            "The lesson can be summarized in one sequence: define the problem, collect representative data, identify features and labels, choose a learning paradigm, split the data, train a model, measure the loss, evaluate on unseen data, inspect errors, and deploy with monitoring. Regression predicts numbers, classification predicts categories, clustering finds groups, and reinforcement learning learns from rewards. Generalization, data quality, and honest metrics determine whether the system is useful.",
            "The most important habit is to connect every technical choice to evidence. A larger model is not automatically better. A lower training loss is not automatically better. A high test score is not automatically trustworthy. Ask what data the model saw, what metric was optimized, which errors remain, and who bears the cost of those errors. That habit turns Machine Learning from a collection of tools into a responsible educational practice.",
            "A short scikit-learn workflow makes the process concrete. Load the data into a table, separate features from the label, split into training and test sets, fit a scaler on the training set, transform both sets, fit a model such as linear regression or logistic regression, predict on the test set, and compute the relevant metric. For clustering, fit KMeans and inspect cluster sizes and feature averages. The exact library call is less important than the discipline: no test leakage, no tuning on the test set, and no claim that a high score proves real-world usefulness.",
        ],
    ),
]


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    pdf_path = OUT / "machine_learning_full_30min.pdf"
    text_path = OUT / "machine_learning_full_30min.txt"
    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=letter,
        leftMargin=0.9 * inch,
        rightMargin=0.9 * inch,
        topMargin=0.8 * inch,
        bottomMargin=0.8 * inch,
        title=TITLE,
        author="AI Educational Video Generator project",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "SectionTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=16,
        leading=20,
        spaceAfter=10,
    )
    body_style = ParagraphStyle(
        "Body",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=10.5,
        leading=15,
        spaceAfter=8,
    )
    story = []
    text_parts = [TITLE + "\n"]
    for index, (title, paragraphs) in enumerate(SECTIONS, 1):
        if index > 1:
            story.append(PageBreak())
        heading = f"Section {index}: {title}"
        story.append(Paragraph(_escape(heading), title_style))
        text_parts.append("\n" + heading + "\n")
        for paragraph in paragraphs:
            story.append(Paragraph(_escape(paragraph), body_style))
            text_parts.append(paragraph + "\n")
        story.append(Spacer(1, 6))
    doc.build(story)
    text_path.write_text("\n".join(text_parts).strip() + "\n", encoding="utf-8")
    words = len(" ".join(p for _, ps in SECTIONS for p in ps).split())
    print(pdf_path)
    print(text_path)
    print(f"words={words} sections={len(SECTIONS)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
