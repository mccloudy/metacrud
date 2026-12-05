"""imprint - embed key-value metadata inside files, in each format's native slot.

Public API:
    from imprint import read, write, handler_for, Metadata
    from imprint import load_template, Template, TemplateField
"""
from .model import Metadata, Entry, ImprintError, parse_key, format_key
from .registry import handler_for, read, write, supported_formats
from .template import Template, TemplateField, load_template

__version__ = "1.2.0"
__all__ = [
    "Metadata", "Entry", "ImprintError", "parse_key", "format_key",
    "handler_for", "read", "write", "supported_formats",
    "Template", "TemplateField", "load_template", "__version__",
]
