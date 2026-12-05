import json
from pathlib import Path
from astropaperhub.api import app

Path("docs/openapi.json").write_text(json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n")
