from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

_ENV = Environment(
    loader=FileSystemLoader(Path(__file__).parent),
    undefined=StrictUndefined,
    autoescape=False,  # noqa: S701  # prompts are plain text, not HTML
    keep_trailing_newline=True,
)


def render_prompt(name: str, **ctx: object) -> str:
    """
    Render a prompt template from this directory.

    :param name: template file name, e.g. ``math_generate.md.j2``.
    :param ctx: template variables; a missing one raises ``UndefinedError``.
    :return: rendered prompt text.
    """
    return _ENV.get_template(name).render(**ctx)
