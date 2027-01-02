"""Keep a front-matter value consisting of one bare address as template data."""
import re

# Markdown reads an entity as the character, without recognising the scheme
# (or a GFM `www.` / `@` autolink inside the URL) as an autolink. Leave
# explicit links, prose and indented block scalars alone.
ADDRESS = re.compile(
    r"^(?P<head>[\w.-]+:[ \t]+(?P<quote>['\"]?)https?):"
    r"(?P<rest>//[^\s'\"<>]+)(?=(?P=quote)[ \t]*(?:#[^\r\n]*)?\r?$)", re.M | re.I)

_WWW = re.compile(r"(?i)(www)\.")


def _escape(match):
    rest = _WWW.sub(r"\1&#46;", match.group("rest")).replace("@", "&#64;")
    return f"{match.group('head')}&#58;{rest}"


def plain_addresses(text, front_matter):
    front = front_matter.match(text)
    if not front:
        return text
    start, end = front.span("yaml")
    return text[:start] + ADDRESS.sub(_escape, text[start:end]) + text[end:]
