#!/usr/bin/env python
"""Build a deterministic five-section Machine Learning source for long-form video.

This is project-authored test material. It expands the same lesson used by the
3:45 Gemini Arabic narration test into enough source-grounded material for a
30-minute lesson. It contains no third-party text.
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "benchmarks" / "long_form" / "v1" / "source"
TITLE = "Machine Learning: From Examples to Generalization"
SECTIONS: list[tuple[str, list[str]]] = [
    (
        "What Machine Learning Is",
        [
            "Machine Learning is a way of building software that improves from examples instead of relying only on hand-written rules. In a traditional program, a developer writes the steps: if the image has pointed ears, if the fur is short, if the face has whiskers, then classify it as a cat. That approach becomes fragile because every new pose, light condition, and breed adds another rule. A Machine Learning model learns a pattern from many labelled examples, then applies that pattern to examples it has not seen before.",
            "The raw material is data. A dataset is a collection of examples, and each example is described by features. In an image lesson, features might be edges, colours, textures, ear shape, and the distance between the eyes. A label is the answer we want the model to predict, such as cat or dog. The pair of features and label is often called a training example. The goal is not to store the training answers, but to learn a relationship that also works on new data.",
            "A model is the part of the system that turns features into a prediction. Training is the process of adjusting the model so its predictions move closer to the labels. Inference is using the trained model on new input. For a cat and dog classifier, inference receives one image and returns a probability for each class. A probability of 0.92 for cat means the model considers cat likely, not certain. The final decision is usually the class with the higher probability, but the threshold can be changed when false positives and false negatives have different costs.",
            "Supervised learning uses labelled examples, as in the cat and dog lesson. Classification predicts a category, while regression predicts a number such as a price, temperature, or travel time. Unsupervised learning looks for structure without labels, for example grouping customers with similar behaviour. Reinforcement learning trains an agent through rewards and penalties while it interacts with an environment. These families share the same core idea: a model makes a prediction, receives feedback, and changes its internal parameters to improve.",
            "The central test of Machine Learning is generalization. A model that remembers the training set but fails on a new photograph has not learned the concept. A model that captures the useful pattern can handle a different cat, a different camera, or a different background. This is why a model is always evaluated on data it did not train on. Good performance on training data is only a sign that the model had enough capacity to fit the lesson. Good performance on unseen data is the evidence that the lesson transferred.",
            "A complete workflow has several stages. First, define the problem and the decision the model will support. Second, collect representative data and check its quality. Third, split the data so training and evaluation remain separate. Fourth, choose a model and train it. Fifth, measure errors and inspect the failures. Sixth, deploy the model with monitoring, because the world changes and yesterday's data may not represent tomorrow's users. Each stage can fail, and a weak data stage cannot be repaired by a larger model.",
            "It is useful to separate prediction from explanation. A model can predict whether an image contains a cat without telling us which pixels caused the decision. A saliency map or attention view may highlight regions that influenced the output, but it is not a guaranteed explanation of the model's reasoning. For education, the goal is to explain the learning process clearly while being honest about what the model does and does not reveal. A confident prediction is not the same as a justified conclusion.",
            "The first practical question is not which algorithm to use. It is what decision the system will support, what data will be available at that moment, and what happens when the prediction is wrong. If the cost of a false negative is high, the threshold and the evaluation metric must reflect that cost. If the model will be used by beginners, the interface must show uncertainty and allow correction. These product decisions shape the technical work more than the choice between two similar architectures.",
            "Modern Machine Learning accelerated for three reasons: more data, more compute, and better algorithms. Large datasets made it possible to learn flexible models without hand-engineering every feature. Graphics processors made matrix arithmetic fast enough for deep networks. Improvements in optimisation, architecture, and regularisation made those networks trainable. The lesson is not that scale alone solves problems. Scale helps when the data are relevant and the objective is measured honestly; otherwise it amplifies existing weaknesses.",
        ],
    ),
    (
        "Neural Networks: Layers, Weights, and Activations",
        [
            "A neural network is a model built from simple computational units called neurons. Each neuron receives numbers, multiplies them by learned weights, adds a bias, and passes the result through an activation function. A layer is a group of neurons that process the same input. An input layer receives the features, hidden layers transform the representation, and an output layer produces the prediction. The word deep in deep learning means the network has several hidden layers, not that the model is mysterious.",
            "Weights control how strongly one number influences another. A large positive weight means the connected feature pushes the output up; a negative weight pushes it down; a weight near zero means the connection matters little during that stage. Bias shifts the neuron's response so it can activate even when the input is zero. Training changes weights and biases. The architecture, meaning the number and arrangement of layers, is usually chosen before training. Parameters are the values learned inside that architecture.",
            "The activation function gives the network its expressive power. Without a nonlinear activation, stacking many layers is equivalent to one linear transformation, so depth would add cost without adding real capability. ReLU is a common choice: it returns the input when it is positive and zero otherwise. Sigmoid and tanh squash values into a bounded range and are useful in some output and recurrent settings. Softmax turns a vector of scores into probabilities that sum to one, which is convenient for multi-class classification.",
            "A forward pass is the calculation from input to output. In a cat and dog network, the first layers may detect edges and colour boundaries, middle layers may combine them into textures and shapes, and later layers may represent ears, eyes, and snouts. The network is not explicitly programmed with those concepts. The representations emerge because they help reduce the training loss. Visualising filters and activations can show what the network responds to, but those pictures are evidence, not a complete explanation.",
            "Depth allows composition. A shallow model may struggle to represent a concept that is built from simpler concepts; a deep model can reuse intermediate features across many examples. More layers and more parameters increase capacity, but capacity is not the same as quality. A very large network can memorise noise, overfit a small dataset, and become expensive to run. A smaller network with good data and careful evaluation often beats a large network trained on careless labels.",
            "For the cat and dog example, the output layer has two scores. The loss compares those scores with the true label, and backpropagation computes how each weight contributed to the error. The network then updates its weights. After many passes, the same architecture can separate cats from dogs with high accuracy on a clean test set. If the test set contains only cats photographed indoors, the reported accuracy may be misleading. Architecture, data, and evaluation must be considered together.",
            "A tiny numerical example makes the forward pass concrete. Suppose a neuron receives two features, 2 and 3, with weights 0.5 and negative 0.2 and a bias of 0.1. The weighted sum is 2 times 0.5 plus 3 times negative 0.2 plus 0.1, which equals 0.5. A ReLU activation keeps 0.5 because it is positive. A sigmoid activation would map 0.5 to a value near 0.62. The same arithmetic repeats across thousands or millions of neurons, which is why matrix operations and specialised hardware matter.",
            "Capacity must be matched to the amount and quality of data. A network with millions of parameters can fit a small dataset almost perfectly, but that fit may be memorisation. A smaller network with strong features can generalize better. Transfer learning offers a middle path: start from a model trained on a large general dataset, then adapt it to a smaller specialised dataset. The pre-trained features often capture edges, textures, and shapes that are useful beyond the original task.",
            "Convolutional networks are especially useful for images because they reuse the same small filter across many positions. A filter learns to detect a local pattern such as an edge or a patch of fur. Pooling or striding reduces the spatial size and makes the representation less sensitive to small shifts. Parameter sharing means the network does not need a separate detector for every pixel location. The result is a hierarchy: local textures combine into parts, and parts combine into objects.",
        ],
    ),
    (
        "Training: Loss, Gradient Descent, and Learning Rate",
        [
            "Training needs a measurable definition of error. A loss function compares a prediction with the true target and returns a number. For regression, mean squared error penalises large deviations strongly. For classification, cross-entropy rewards a high probability for the correct class and punishes confident wrong answers. The choice of loss encodes what the model is asked to optimise, so it must match the educational or product goal. A model can have a low loss and still produce an unacceptable error distribution.",
            "Gradient descent is the standard way to reduce the loss. The gradient tells us how the loss changes when each parameter changes. The algorithm moves each parameter a small step in the direction that decreases the loss. Imagine standing on a hillside and walking downhill by feeling the slope under your feet. The gradient is that slope in many dimensions at once. Backpropagation is the efficient procedure that computes the gradient through the network using the chain rule.",
            "The learning rate controls step size. If it is too large, the training can jump past a good region, oscillate, or diverge. If it is too small, training is stable but slow and may appear stuck. A learning rate schedule reduces the step size over time so the model can settle into a good region. Adaptive methods adjust per-parameter steps, but they still have a base learning rate and still benefit from monitoring. No single value works for every model and dataset.",
            "Datasets are usually processed in mini-batches. One batch produces one gradient estimate and one parameter update. An epoch is one complete pass through the training set. A batch size that is too small gives noisy updates; a batch size that is too large can reduce the number of useful updates and demand more memory. The number of epochs, the learning rate, and the batch size interact. Training longer is not automatically better, because the model can start fitting noise after it has learned the general pattern.",
            "Training curves are diagnostic tools. A training loss that keeps falling while validation loss rises is a sign of overfitting. Both losses falling slowly may mean the learning rate is too small or the model lacks capacity. A loss that explodes usually points to an unstable learning rate, poor scaling, or a numerical bug. Early stopping ends training when validation performance stops improving. Regularisation methods such as weight decay, dropout, and data augmentation discourage the model from relying on fragile cues.",
            "Convergence does not prove that the model learned the right concept. The optimiser only sees the loss and the data it is given. If the labels are noisy, the model can learn the noise. If the training set is biased, the model can learn the bias efficiently. If the evaluation set is contaminated, the reported score can look excellent while real users fail. Optimization is a necessary engine, but it is not a substitute for careful problem definition and measurement.",
            "Mini-batch training introduces randomness. Two runs with the same data and settings can end at different parameters because the batches are shuffled and some GPU operations are nondeterministic. Reproducibility requires fixed seeds, documented library versions, and a record of the preprocessing. Even then, exact reproducibility may be impossible on some hardware. What matters for review is that the experiment is repeatable enough to distinguish a real improvement from noise.",
            "When training fails, inspect the data and the gradients before changing the architecture. Are the labels aligned with the inputs? Are the features scaled consistently? Is the loss appropriate for the output? Are gradients vanishing or exploding? A learning-rate sweep on a small subset can reveal instability quickly. Debugging one batch end to end is often more informative than starting a long run with a larger model.",
            "Optimisers differ in how they use the gradient. Stochastic gradient descent uses the current batch gradient. Momentum accumulates a moving average of past gradients to move more smoothly through narrow valleys. Adam adapts a separate step size for each parameter using estimates of the first and second moments. Adaptive methods can converge quickly, but they are not automatically better on every task. Regularisation and validation still decide whether the final model generalizes.",
        ],
    ),
    (
        "Evaluation, Overfitting, and Data Quality",
        [
            "Evaluation estimates how a model will behave on data it has not seen. The training set teaches the parameters. The validation set guides choices such as architecture, learning rate, and early stopping. The test set is used once, at the end, to estimate final performance. Reusing the test set to tune the model turns it into another validation set and makes the final estimate optimistic. The separation is not bureaucratic; it is the only way to detect memorisation.",
            "Overfitting happens when a model captures details that are specific to the training examples but not to the underlying concept. Underfitting happens when the model is too simple or training is insufficient, so it misses the pattern in both training and validation data. The gap between training and validation performance is a useful signal. A small gap with poor performance suggests underfitting. A large gap with strong training performance suggests overfitting. The remedy depends on the cause: more data, better labels, simpler models, stronger regularisation, or longer training.",
            "Accuracy is not always the right metric. In a medical screening task, a model can be 99 percent accurate by predicting healthy for everyone when the disease is rare, while missing every sick patient. A confusion matrix separates true positives, true negatives, false positives, and false negatives. Precision measures how many predicted positives are correct. Recall measures how many real positives were found. F1 combines them. The right balance depends on the cost of each mistake, and that cost belongs to the problem owner, not to the optimiser.",
            "Data leakage is a common and serious evaluation bug. Leakage occurs when information from the test set or from the future enters training. Examples include scaling features before splitting, using a patient's later records to predict an earlier outcome, or including an identifier that is correlated with the label. leakage can produce near-perfect validation scores that collapse in production. A clean pipeline splits first, fits preprocessing on training data only, and applies the frozen transformation to validation and test data.",
            "Cross-validation provides a more stable estimate when data are limited. The data are divided into folds; each fold serves once as validation while the others train. The average and spread across folds show how sensitive the result is to a particular split. Cross-validation is not a cure for a biased dataset. If the folds all come from the same hospital, camera, or time period, the estimate still may not transfer to a new setting.",
            "Data quality deserves as much attention as model architecture. Labels can be wrong, ambiguous, or inconsistent. Features can be missing, measured differently across sites, or unavailable at prediction time. The training distribution can differ from the deployment distribution. A model trained on summer photographs may fail in winter. A model trained on one camera may fail on another. Monitoring input distributions and error rates after deployment is part of the model, not an optional maintenance task.",
            "Bias can enter through sampling, labels, features, and objectives. If the cat photos are all white cats and the dog photos are all black dogs, a model may learn colour instead of anatomy. If a hiring dataset reflects past discrimination, a model can reproduce it at scale. Fairness cannot be guaranteed by removing a sensitive column, because correlated features can carry the same information. Teams need domain review, subgroup evaluation, and a clear policy for how the model will and will not be used.",
            "Calibration asks whether predicted probabilities match observed frequencies. A model that says 0.9 should be correct about 90 percent of the time among examples where it says 0.9. A model can rank examples well and still be poorly calibrated. Calibration matters when the probability itself drives a decision, such as triaging a review queue. A reliability diagram and a calibration error can reveal a mismatch that accuracy alone hides.",
            "Small test sets produce uncertain estimates. If a test set has only 40 examples, one mistake changes accuracy by 2.5 percentage points. Reporting a single number without a confidence interval encourages overconfidence. When possible, report the number of examples, the metric definition, and the uncertainty. A difference between two models is meaningful only if it is larger than the noise created by the sample and the evaluation procedure.",
            "Imbalanced data need careful metric choices. If 98 percent of examples are negative, accuracy can look high while the model ignores the minority class. Precision, recall, F1, and the confusion matrix expose that failure. The receiver operating characteristic curve and its area summarize ranking across thresholds, but they can hide poor calibration and unequal subgroup performance. Choose the metric that reflects the decision, then inspect the errors behind it.",
        ],
    ),
    (
        "Worked Example and Responsible Deployment",
        [
            "Return to the cat and dog classifier. The first step is to define the decision: a user uploads a photo and receives the most likely animal, with a confidence score. The second step is to collect images that match the real use case. If users will upload phone photos in poor light, the training set must include phone photos in poor light. If the model will be used only on studio images, that restriction must be explicit. The data collection plan is part of the product specification.",
            "Next, inspect and label the data. Remove duplicates, correct obvious label errors, and record ambiguous cases. Split into training, validation, and test sets before fitting any preprocessing. Resize images consistently, normalise pixel values using training statistics, and apply augmentation only to the training set. A simple baseline, such as logistic regression on colour and texture features, gives a reference point. A neural network should beat the baseline by enough to justify its cost and complexity.",
            "Train the network and watch both training and validation loss. If training loss falls while validation loss rises, stop and investigate. Try more augmentation, weight decay, a smaller model, or more data. If both losses remain high, the model may be underfitting; try a larger model, a better learning rate, or cleaner features. Save the preprocessing configuration with the model so inference reproduces the training pipeline exactly. A model without its preprocessing contract is incomplete.",
            "Evaluate once on the test set. Report accuracy, precision, recall, F1, and the confusion matrix. Inspect false positives and false negatives by hand. Are the errors caused by blur, occlusion, unusual breeds, or label mistakes? A single aggregate score hides the pattern that tells the team what to fix. If the product serves different user groups, report metrics by group. An average that looks strong can conceal a serious failure for a subgroup.",
            "Deployment adds new risks. The model must handle the input formats, latency, and traffic of the real system. Log predictions and confidence scores, but protect user privacy and avoid storing images longer than necessary. Monitor the input distribution and the error rate. A sudden change in camera quality, season, or user behaviour can shift the data. A model that was accurate at launch can decay without any code change. Retraining is a controlled process with its own validation and rollback plan.",
            "Responsible use also requires limits. The classifier should not be presented as a universal animal expert. It should show uncertainty, allow correction, and avoid high-stakes decisions that were never tested. A confidence score is not a guarantee. A model trained on cats and dogs should not be used to diagnose a disease or identify a person. Clear scope, human oversight, and a feedback channel are part of the educational message, not an afterthought.",
            "The complete lesson can now be summarized. Machine Learning learns from examples rather than only from explicit rules. Data, labels, and features define the problem. A model maps features to predictions. Neural networks compose simple transformations into useful representations. Loss functions define error, gradient descent reduces it, and the learning rate controls the step size. Evaluation on unseen data reveals whether the model generalizes. Data quality, bias, and monitoring determine whether that generalization holds in the real world.",
            "The most important habit is to connect every technical choice to evidence. A larger network is not automatically better. A lower training loss is not automatically better. A high test score is not automatically trustworthy. Ask what data the model saw, what metric was optimized, which errors remain, and who bears the cost of those errors. That habit turns Machine Learning from a collection of tools into a responsible educational practice.",
            "A deployment checklist keeps the lesson practical. Freeze the preprocessing, record the model version, test on a holdout set, document the intended use, define a rollback plan, and monitor the input distribution and error rate. Include a way for users to report a bad prediction. Review the logs for privacy and retention. A model is a living component of a system, not a file that can be forgotten after launch.",
            "Several misconceptions are worth correcting. More data does not automatically fix biased data. A high accuracy score does not mean the model is fair. A neural network does not understand a concept the way a person does. A larger model does not guarantee better generalization. An explanation of a prediction is not proof of a causal mechanism. Clear language about these limits helps students use the technology without overtrusting it.",
            "A short glossary helps consolidate the lesson. Features are the input measurements. Labels are the target answers. A model maps features to predictions. Parameters are the learned weights and biases. The loss measures error. The gradient points toward the steepest increase, so gradient descent moves in the opposite direction. An epoch is one pass over the training set. A batch is a subset used for one update. Overfitting is fitting training-specific noise. Generalization is doing well on unseen data.",
        ],
    ),
]


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    pdf_path = OUT / "machine_learning_30min.pdf"
    text_path = OUT / "machine_learning_30min.txt"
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
