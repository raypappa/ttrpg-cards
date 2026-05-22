"""Custom PyLaTeX command classes for preamble macros and environments."""

from __future__ import annotations

from pylatex.base_classes.command import CommandBase
from pylatex.base_classes.containers import Environment
from pylatex.package import Package


class ProvideCommand(CommandBase):
    """\\providecommand{name}[nargs]{definition}"""

    _latex_name = "providecommand"

    def __init__(
        self, name: str, nargs: int | None = None, definition: str = ""
    ) -> None:
        super().__init__(arguments=name, options=nargs, extra_arguments=definition)


class NewCommand(CommandBase):
    """\\newcommand{name}[nargs]{definition}"""

    _latex_name = "newcommand"

    def __init__(
        self, name: str, nargs: int | None = None, definition: str = ""
    ) -> None:
        super().__init__(arguments=name, options=nargs, extra_arguments=definition)


class NewLength(CommandBase):
    """\\newlength{name}"""

    _latex_name = "newlength"

    def __init__(self, name: str) -> None:
        super().__init__(arguments=name)


class SetLength(CommandBase):
    """\\setlength{name}{value}"""

    _latex_name = "setlength"

    def __init__(self, name: str, value: str) -> None:
        super().__init__(arguments=[name, value])


class RenewCommand(CommandBase):
    """\\renewcommand{name}[nargs]{definition}"""

    _latex_name = "renewcommand"

    def __init__(
        self, name: str, nargs: int | None = None, definition: str = ""
    ) -> None:
        super().__init__(arguments=name, options=nargs, extra_arguments=definition)


class TColorBox(Environment):
    """\\begin{tcolorbox}[...] ... \\end{tcolorbox}"""

    _latex_name = "tcolorbox"
    packages = [Package("tcolorbox")]
