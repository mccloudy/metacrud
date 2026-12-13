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

# bash completion for metacrud and its short name, mcrud.
#
# To load it for one session:    eval "$(metacrud completion bash)"
# To load it every time, add that line to ~/.bashrc, or save this text as
# ~/.local/share/bash-completion/completions/metacrud

_metacrud_complete() {
    local line=${COMP_LINE:0:COMP_POINT} reply
    COMPREPLY=()
    while IFS= read -r reply; do
        COMPREPLY+=("$reply")
    done < <(metacrud complete --bash-line "$line" "$COMP_WORDBREAKS" 2>/dev/null)
    # A key ends in "=" and its value follows at once, so no space is added.
    if [[ ${COMPREPLY[0]-} == *= ]] && type compopt >/dev/null 2>&1; then
        compopt -o nospace
    fi
}

# With nothing offered, bash completes file names as usual.
complete -o default -F _metacrud_complete metacrud mcrud
