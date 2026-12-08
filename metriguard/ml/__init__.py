"""Custom self-made ML models for MetriGuard AI.

Contains:
* ``char_features`` — glyph normalization and feature extraction.
* ``char_ocr`` — custom-trained MLP character recognition & CV line segmenter.
* ``field_retriever`` — custom-trained TF-IDF + LogisticRegression field & value retriever.
* ``train`` — synthetic dataset generation and training script for both models.
"""
