import json
import logging
import os

DATA_PATH = os.getenv("DATA_PATH", "data.json")


def load_data() -> dict:
    try:
        with open(DATA_PATH, "r", encoding="utf-8") as data_file:
            data = json.load(data_file)
        if isinstance(data, dict):
            data.setdefault("settings", {})
            data.setdefault("giveaways", {})
            return data
    except FileNotFoundError:
        pass
    except (OSError, json.JSONDecodeError):
        logging.exception("Não consegui ler %s; vou iniciar com dados demo vazios", DATA_PATH)
    return {"settings": {}, "giveaways": {}}


DATA = load_data()


def save_data() -> bool:
    """Write JSON atomically so an interrupted save does not truncate the data file."""
    temp_path = f"{DATA_PATH}.tmp"
    try:
        parent = os.path.dirname(os.path.abspath(DATA_PATH))
        os.makedirs(parent, exist_ok=True)
        with open(temp_path, "w", encoding="utf-8") as data_file:
            json.dump(DATA, data_file, ensure_ascii=False, indent=2)
        os.replace(temp_path, DATA_PATH)
        return True
    except OSError:
        logging.exception("Não consegui salvar os dados demo em %s", DATA_PATH)
        return False
