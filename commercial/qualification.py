"""Compatibility import for the shared template qualification evaluator."""

from coresome.template_qualification import (
    TemplateQualificationDecision,
    evaluate_template_qualification,
    version_in_range,
    version_tuple,
)

__all__ = [
    "TemplateQualificationDecision",
    "evaluate_template_qualification",
    "version_in_range",
    "version_tuple",
]
