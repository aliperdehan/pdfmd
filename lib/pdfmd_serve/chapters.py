"""An ordered report takes explicit files only, never a folder or a client option."""
from .core import ApiError


def selected(studio, body, names):
    if "outside" in body:
        from .outside import find
        invalid = ApiError(400, "chapters", "Choose different Markdown files and a download.")
        if not isinstance(names, list) or len(names) < 2 or body.get("keep") is not False:
            raise invalid
        paths, uploads = [], []
        for name in names:
            if isinstance(name, str):
                path, _ = studio.resolve(name)
            elif isinstance(name, dict) and name.keys() == {"upload"} and isinstance(name["upload"], str):
                item = find(studio, name["upload"])
                if item.archive:
                    raise invalid
                uploads.append(name["upload"])
                path = item.path
            else:
                raise invalid
            if path.suffix.lower() != ".md" or not path.is_file() or path in paths:
                raise invalid
            paths.append(path)
        if not uploads or uploads[0] != body["outside"]:
            raise invalid
        return paths
    invalid = ApiError(400, "chapters", "Choose two or more different Markdown files from the project.")
    if (not isinstance(names, list) or len(names) < 2 or names[0] != body.get("file") or "format" not in body
            or "outside" in body or "keep" in body or body.get("replace")):
        raise invalid
    paths = []
    for name in names:
        if not isinstance(name, str):
            raise invalid
        path, _ = studio.resolve(name)
        if path.suffix.lower() != ".md" or not path.is_file() or path in paths:
            raise invalid
        paths.append(path)
    return paths[1:]
