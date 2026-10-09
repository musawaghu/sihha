"""Sihha — clinical NLP middleware.

Converts unstructured clinical text into structured records coded in RxNorm
and ICD-10-CM, and produces explainable 30-day readmission risk predictions.
The two are not linked yet: the risk model trains on structured UCI data.
"""

__version__ = "0.1.0"
