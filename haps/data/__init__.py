import json, pathlib

def load_reference() -> dict:
    return json.loads((pathlib.Path(__file__).parent / "reference.json").read_text(encoding="utf-8"))
