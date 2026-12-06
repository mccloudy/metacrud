"""imprint - embed key-value metadata inside files, in each format's native slot.

Public API:
    from imprint import read, write, handler_for, Metadata
    from imprint import load_template, Template, TemplateField
    from imprint import load_vocabulary, vocabulary_names, find_term, Vocabulary, Term
    from imprint import help_text, help_topics
"""
from .model import Metadata, Entry, ImprintError, parse_key, format_key
from .registry import handler_for, read, write, supported_formats
from .template import Template, TemplateField, load_template
from .vocabulary import Term, Vocabulary, find_term, load_vocabulary, vocabulary_names
from .guide import help_text, help_topics

__version__ = "1.2.0"
__all__ = [
    "Metadata", "Entry", "ImprintError", "parse_key", "format_key",
    "handler_for", "read", "write", "supported_formats",
    "Template", "TemplateField", "load_template",
    "Term", "Vocabulary", "find_term", "load_vocabulary", "vocabulary_names",
    "help_text", "help_topics", "__version__",
]
