"""Shell completion generation from the live command surface.

The completion script is rendered from the same registry and
command table the dispatcher uses, so it cannot drift from the
real surface: groups, entity names, generic actions, and special
commands all come from declarations. Bash and zsh share one
word-list model; only the shell glue differs.
"""

from __future__ import annotations

from creamline.cli_generic import ACTIONS, cli_name
from creamline.commands import COMMANDS, load_commands
from creamline.errors import ValidationError
from creamline.registry import Registry, load_all

GLOBAL_FLAGS = ("--db", "--actor", "--json", "--help", "--version")


def command_words(registry: Registry) -> dict[str, list[str]]:
    """Second-level words per group: entities plus special commands."""
    load_commands()
    words: dict[str, set[str]] = {}
    for group in registry.groups:
        words[group] = {cli_name(entity.name) for entity in registry.in_group(group)}
    for command in COMMANDS:
        words.setdefault(command.group, set()).add(command.name)
    words.setdefault("system", set())
    return {group: sorted(names) for group, names in sorted(words.items())}


def _case_lines(words: dict[str, list[str]], template: str) -> str:
    """One case arm per command group, in the shell's own syntax."""
    return "\n".join(
        template.format(group=group, joined=" ".join(names)) for group, names in words.items()
    )


def _bash_case(words: dict[str, list[str]]) -> str:
    return _case_lines(
        words, '        {group}) COMPREPLY=( $(compgen -W "{joined}" -- "$cur") ) ;;'
    )


def _shell_words(registry: Registry | None) -> tuple[dict[str, list[str]], str, str, str]:
    """Word lists both shells render: groups, actions, flags."""
    words = command_words(registry or load_all())
    return words, " ".join(words), " ".join(ACTIONS), " ".join(GLOBAL_FLAGS)


def render_bash(registry: Registry | None = None) -> str:
    words, groups, actions, flags = _shell_words(registry)
    return f"""# creamline bash completion — generated from the command registry.
# Install: creamline system completion bash > ~/.local/share/bash-completion/completions/creamline
_creamline() {{
    local cur prev words cword
    _init_completion || return
    if [[ $cword -eq 1 ]]; then
        COMPREPLY=( $(compgen -W "{groups} {flags}" -- "$cur") )
        return
    fi
    if [[ $cword -eq 2 ]]; then
        case "${{words[1]}}" in
{_bash_case(words)}
        esac
        return
    fi
    if [[ $cword -eq 3 ]]; then
        COMPREPLY=( $(compgen -W "{actions}" -- "$cur") )
        return
    fi
    COMPREPLY=( $(compgen -W "{flags}" -- "$cur") )
}}
complete -F _creamline creamline
"""


def _zsh_case(words: dict[str, list[str]]) -> str:
    return _case_lines(words, "        {group}) _values 'command' {joined} ;;")


def render_zsh(registry: Registry | None = None) -> str:
    words, groups, actions, flags = _shell_words(registry)
    return f"""#compdef creamline
# creamline zsh completion — generated from the command registry.
# Install: creamline system completion zsh > "${{fpath[1]}}/_creamline"
_creamline() {{
    local -a groups actions flags
    groups=({groups})
    actions=({actions})
    flags=({flags})
    if (( CURRENT == 2 )); then
        _values 'group' $groups $flags
        return
    fi
    if (( CURRENT == 3 )); then
        case $words[2] in
{_zsh_case(words)}
        esac
        return
    fi
    if (( CURRENT == 4 )); then
        _values 'action' $actions
        return
    fi
    _values 'flag' $flags
}}
_creamline "$@"
"""


def render_completion(shell: str, registry: Registry | None = None) -> str:
    if shell == "bash":
        return render_bash(registry)
    if shell == "zsh":
        return render_zsh(registry)
    raise ValidationError("unsupported_shell", f"unsupported shell {shell!r}; use bash or zsh")
