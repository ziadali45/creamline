"""Shell completion: generated from the live registry, never stale."""

from __future__ import annotations

import pytest
from conftest import Cli

from creamline.cli_generic import ACTIONS, cli_name
from creamline.commands import load_commands
from creamline.completion import command_words, render_bash, render_completion, render_zsh
from creamline.errors import ValidationError
from creamline.registry import load_all


def test_command_words_cover_entities_and_specials() -> None:
    registry = load_all()
    words = command_words(registry)
    assert set(words) >= set(registry.groups)
    for entity in registry.entities.values():
        assert cli_name(entity.name) in words[entity.group]
    for command in load_commands():
        assert command.name in words[command.group]
    assert "summary" in words["dairy"]
    assert "completion" in words["system"]


def test_bash_completion_shape() -> None:
    script = render_bash()
    assert script.startswith("# creamline bash completion")
    assert "complete -F _creamline creamline" in script
    for action in ACTIONS:
        assert action in script
    for group in load_all().groups:
        assert group in script
    # Balanced braces in the generated function.
    assert script.count("{") == script.count("}")


def test_zsh_completion_shape() -> None:
    script = render_zsh()
    assert script.startswith("#compdef creamline")
    assert "_creamline" in script
    assert "gift-card" in script
    assert "pay-instalment" in script


def test_unknown_shell_refused() -> None:
    with pytest.raises(ValidationError, match="unsupported shell") as caught:
        render_completion("fish")
    assert caught.value.code == "unsupported_shell"
    assert caught.value.exit_status == 2


def test_completion_cli(cli_admin: Cli) -> None:
    system_cli = cli_admin.group("system")
    result = system_cli.ok("completion", "bash")
    assert "complete -F _creamline creamline" in result.out
    result = system_cli.ok("completion", "zsh")
    assert result.out.startswith("#compdef creamline")
    refused = system_cli.run("completion", "fish")
    assert refused.code == 2


def test_invalid_arguments_use_typed_error_contract(cli_admin: Cli) -> None:
    refused = cli_admin.run("system", "completion", "fish")
    assert refused.code == 2
    assert "invalid_arguments" in refused.err
    refused = cli_admin.run("dairy", "gift-card", "add", "--bogus-flag")
    assert refused.code == 2
    payload = cli_admin.run("system", "completion", "fish", json_output=True)
    assert payload.code == 2
    assert '"invalid_arguments"' in payload.out
