# bash completion for imprint.
#
# To load it for one session:    eval "$(imprint completion bash)"
# To load it every time, add that line to ~/.bashrc, or save this text as
# ~/.local/share/bash-completion/completions/imprint

_imprint_complete() {
    local line=${COMP_LINE:0:COMP_POINT} reply
    COMPREPLY=()
    while IFS= read -r reply; do
        COMPREPLY+=("$reply")
    done < <(imprint complete --bash-line "$line" "$COMP_WORDBREAKS" 2>/dev/null)
    # A key ends in "=" and its value follows at once, so no space is added.
    if [[ ${COMPREPLY[0]-} == *= ]] && type compopt >/dev/null 2>&1; then
        compopt -o nospace
    fi
}

# With nothing offered, bash completes file names as usual.
complete -o default -F _imprint_complete imprint
