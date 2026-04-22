"""
nlp/pipeline.py
Compatibility shim — redirects to the new core pipeline.
The original BERT-based pipeline has been superseded by the
ChatGPT-bridged multi-stage pipeline in core/pipeline.py.
"""
import warnings
warnings.warn(
    "nlp.pipeline is deprecated. Use core.pipeline.run_pipeline() instead.",
    DeprecationWarning, stacklevel=2
)

from core.pipeline import run_pipeline  # noqa: F401

__all__ = ["run_pipeline"]
