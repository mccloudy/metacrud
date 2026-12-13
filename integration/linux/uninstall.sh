#!/bin/sh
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

set -eu
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
rm -f "$HOME/.local/bin/imprint" "$DATA/nautilus/scripts/Show metadata" \
      "$DATA/nemo/actions/imprint.nemo_action" "$DATA/kio/servicemenus/imprint.desktop" \
      "$DATA/bash-completion/completions/imprint" "$DATA/zsh/site-functions/_imprint" \
      "$DATA/man/man1/imprint.1" "$DATA/man/man7/imprint-guide.7" \
      "$DATA/man/man7/imprint-examples.7" "$DATA/man/man7/imprint-licenses.7"
rm -rf "$DATA/imprint"
# Take the removed manual pages out of the whatis index as well.
if [ -d "$DATA/man" ] && command -v mandb >/dev/null; then
    mandb -q "$DATA/man" || echo "Note: mandb could not update the index in $DATA/man." >&2
fi
echo "Removed."
