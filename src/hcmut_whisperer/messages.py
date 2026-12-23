import json
from functools import cache
from importlib.resources import files


@cache
def _messages(language: str) -> dict[str, str]:
    path = files("hcmut_whisperer").joinpath(f"{language}.json")
    return json.loads(path.read_text(encoding="utf-8"))


def message(key: str, language: str = "en", **values: object) -> str:
    return _messages(language)[key].format(**values)
