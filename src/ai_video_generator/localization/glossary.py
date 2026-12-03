"""Shared technical glossary and English pronunciation forms for Arabic TTS."""

from __future__ import annotations

import re
from dataclasses import dataclass

GLOSSARY_VERSION = "1.0"

ARABIC_VOICE = "ar-EG-ShakirNeural"
ENGLISH_TECH_VOICE = "en-US-GuyNeural"


@dataclass(frozen=True, slots=True)
class GlossaryEntry:
    term: str
    classification: str
    spoken: str
    context: str

    def to_dict(self) -> dict[str, str]:
        return {
            "term": self.term,
            "classification": self.classification,
            "spoken": self.spoken,
            "context": self.context,
        }


_ENTRIES = (
    ("Artificial Intelligence", "phrase", "Artificial Intelligence", "field"),
    ("Machine Learning", "phrase", "Machine Learning", "field"),
    ("Deep Learning", "phrase", "Deep Learning", "field"),
    ("Neural Network", "phrase", "Neural Network", "model"),
    ("Neuron", "word", "Neuron", "component"),
    ("Layer", "word", "Layer", "component"),
    ("Weights", "word", "Weights", "parameter"),
    ("Bias", "word", "Bias", "parameter"),
    ("Activation", "word", "Activation", "function"),
    ("ReLU", "acronym", "Ree Loo", "activation"),
    ("Sigmoid", "word", "Sigmoid", "activation"),
    ("Tanh", "word", "tanch", "activation"),
    ("Forward Pass", "phrase", "Forward Pass", "training"),
    ("Backpropagation", "word", "Backpropagation", "training"),
    ("Gradient Descent", "phrase", "Gradient Descent", "optimizer"),
    ("Loss Function", "phrase", "Loss Function", "training"),
    ("Mean Squared Error", "phrase", "Mean Squared Error", "loss"),
    ("Optimizer", "word", "Optimizer", "training"),
    ("Adam", "model", "Adam", "optimizer"),
    ("AdamW", "model", "Adam W", "optimizer"),
    ("SGD", "acronym", "S G D", "optimizer"),
    ("RMSprop", "model", "R M S prop", "optimizer"),
    ("Learning Rate", "phrase", "Learning Rate", "hyperparameter"),
    ("Epoch", "word", "Epoch", "training"),
    ("Batch", "word", "Batch", "training"),
    ("Overfitting", "word", "Overfitting", "generalization"),
    ("Underfitting", "word", "Underfitting", "generalization"),
    ("Regularization", "word", "Regularization", "generalization"),
    ("Dropout", "word", "Dropout", "regularization"),
    ("Weight Decay", "phrase", "Weight Decay", "regularization"),
    ("CNN", "acronym", "C N N", "architecture"),
    ("RNN", "acronym", "R N N", "architecture"),
    ("LSTM", "acronym", "L S T M", "architecture"),
    ("GRU", "acronym", "G R U", "architecture"),
    ("Convolution", "word", "Convolution", "operation"),
    ("Kernel", "word", "Kernel", "operation"),
    ("Feature Map", "phrase", "Feature Map", "representation"),
    ("Pooling", "word", "Pooling", "operation"),
    ("Transformer", "model", "Transformer", "architecture"),
    ("Attention", "word", "Attention", "mechanism"),
    ("Self-Attention", "phrase", "Self Attention", "mechanism"),
    ("Multi-Head", "phrase", "Multi Head", "mechanism"),
    ("Query", "word", "Query", "attention"),
    ("Key", "word", "Key", "attention"),
    ("Value", "word", "Value", "attention"),
    ("Positional Encoding", "phrase", "Positional Encoding", "transformer"),
    ("Autoencoder", "model", "Autoencoder", "architecture"),
    ("VAE", "acronym", "V A E", "architecture"),
    ("GAN", "acronym", "G A N", "architecture"),
    ("Diffusion", "word", "Diffusion", "architecture"),
    ("GNN", "acronym", "G N N", "architecture"),
    ("Message Passing", "phrase", "Message Passing", "gnn"),
    ("Embedding", "word", "Embedding", "representation"),
    ("Fine-tuning", "phrase", "Fine tuning", "training"),
    ("RAG", "acronym", "R A G", "retrieval"),
    ("Retrieval", "word", "Retrieval", "retrieval"),
    ("API", "acronym", "A P I", "engineering"),
    ("GPU", "acronym", "G P U", "hardware"),
    ("TPU", "acronym", "T P U", "hardware"),
    ("BLEU", "acronym", "blue", "metric"),
    ("ROUGE", "acronym", "rooge", "metric"),
    ("chrF", "acronym", "C H R F", "metric"),
    ("IoU", "acronym", "I O U", "metric"),
    ("Precision", "word", "Precision", "metric"),
    ("Recall", "word", "Recall", "metric"),
    ("F1", "acronym", "F one", "metric"),
    ("Perplexity", "word", "Perplexity", "metric"),
    ("LLM", "acronym", "L L M", "model"),
    ("NLP", "acronym", "N L P", "field"),
    ("MLP", "acronym", "M L P", "architecture"),
    ("SVM", "acronym", "S V M", "classical model"),
    ("PCA", "acronym", "P C A", "classical model"),
    ("BERT", "model", "Bert", "transformer"),
    ("GPT", "acronym", "G P T", "transformer"),
)

TECH_GLOSSARY: tuple[GlossaryEntry, ...] = tuple(
    GlossaryEntry(term, classification, spoken, context)
    for term, classification, spoken, context in _ENTRIES
)

_TERM_BY_LOWER = {entry.term.lower(): entry for entry in TECH_GLOSSARY}
_SORTED_TERMS = sorted(TECH_GLOSSARY, key=lambda entry: len(entry.term), reverse=True)


def glossary_for_prompt(limit: int = 40) -> str:
    """Return a compact term list for the localization prompt."""
    lines = [
        "- Keep the Latin spelling and pronounce in English: "
        + ", ".join(entry.term for entry in TECH_GLOSSARY[:limit])
    ]
    lines.append(
        "- Acronyms are spoken as English letter names: "
        + ", ".join(
            f"{entry.term} = {entry.spoken}"
            for entry in TECH_GLOSSARY
            if entry.classification == "acronym"
        )
    )
    return "\n".join(lines)


def terms_in_text(text: str) -> tuple[GlossaryEntry, ...]:
    """Return glossary terms present as whole tokens, longest phrase first."""
    return tuple(
        entry
        for entry in _SORTED_TERMS
        if re.search(
            r"(?<![A-Za-z0-9])"
            + re.escape(entry.term)
            + r"(?![A-Za-z0-9])",
            text,
            re.IGNORECASE,
        )
    )


def spoken_english_text(text: str) -> str:
    """Replace acronym/model tokens with their English pronunciation form."""
    result = text
    for entry in _SORTED_TERMS:
        pattern = re.compile(
            r"(?<![A-Za-z0-9])" + re.escape(entry.term) + r"(?![A-Za-z0-9])",
            re.IGNORECASE,
        )
        result = pattern.sub(entry.spoken, result)
    # Spoken narration frequently pluralizes acronyms (CNNs, GANs, LLMs).
    # Spell the letters and keep the plural sound instead of letting the voice
    # read the whole token as an unknown word.
    for entry in _SORTED_TERMS:
        if entry.classification != "acronym":
            continue
        pattern = re.compile(
            r"(?<![A-Za-z0-9])" + re.escape(entry.term) + r"s(?![A-Za-z0-9])",
            re.IGNORECASE,
        )
        result = pattern.sub(f"{entry.spoken}s", result)
    return result


__all__ = [
    "ARABIC_VOICE",
    "ENGLISH_TECH_VOICE",
    "GLOSSARY_VERSION",
    "GlossaryEntry",
    "TECH_GLOSSARY",
    "glossary_for_prompt",
    "spoken_english_text",
    "terms_in_text",
]
