"""Format handlers.  Importing a module registers its handler(s).

To add a format, create a module here and import it below.  Order matters only
for content sniffing: more specific signatures first.
"""
from . import png, jpeg, pdf, ooxml, text  # noqa: F401
