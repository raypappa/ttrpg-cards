"""Custom PyLaTeX command classes for preamble macros and environments."""

from __future__ import annotations

from pylatex import NoEscape
from pylatex.base_classes.command import CommandBase
from pylatex.base_classes.containers import Environment
from pylatex.package import Package


def _noescape(s: str | NoEscape) -> NoEscape:
    """Wrap a plain str in NoEscape so PyLaTeX does not escape backslashes."""
    return s if isinstance(s, NoEscape) else NoEscape(s)


class ProvideCommand(CommandBase):
    r"""\providecommand{name}[nargs]{definition}

    Arguments containing LaTeX commands (backslashes, braces) are automatically
    wrapped in NoEscape so PyLaTeX does not double-escape them.
    """

    _latex_name = "providecommand"

    def __init__(
        self, name: str, nargs: int | None = None, definition: str = ""
    ) -> None:
        super().__init__(
            arguments=_noescape(name),
            options=nargs,
            extra_arguments=_noescape(definition),
        )


class NewCommand(CommandBase):
    r"""\newcommand{name}[nargs]{definition}"""

    _latex_name = "newcommand"

    def __init__(
        self, name: str, nargs: int | None = None, definition: str = ""
    ) -> None:
        super().__init__(
            arguments=_noescape(name),
            options=nargs,
            extra_arguments=_noescape(definition),
        )


class NewLength(CommandBase):
    r"""\newlength{name}"""

    _latex_name = "newlength"

    def __init__(self, name: str) -> None:
        super().__init__(arguments=_noescape(name))


class SetLength(CommandBase):
    r"""\setlength{name}{value}"""

    _latex_name = "setlength"

    def __init__(self, name: str, value: str) -> None:
        super().__init__(arguments=[_noescape(name), _noescape(value)])


class RenewCommand(CommandBase):
    r"""\renewcommand{name}[nargs]{definition}"""

    _latex_name = "renewcommand"

    def __init__(
        self, name: str, nargs: int | None = None, definition: str = ""
    ) -> None:
        super().__init__(
            arguments=_noescape(name),
            options=nargs,
            extra_arguments=_noescape(definition),
        )


class TColorBox(Environment):
    r"""\begin{tcolorbox}[...] ... \end{tcolorbox}"""

    _latex_name = "tcolorbox"
    packages = [Package("tcolorbox")]
