# Copyright 2026 John A. McCloud
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Format handlers.  Importing a module registers its handler(s).

To add a format, create a module here and import it below.  Order matters only
for content sniffing: more specific signatures first.
"""
from . import png, jpeg, gif, webp, wav, avi, mp3, flac, ogg, mp4, quicktime, heif, tiff, svg, pdf, ooxml, oleoffice, odf, epub, ziparchive, tar, netcdf, parquet, hdf5, notebook, jsonfile, text  # noqa: F401
