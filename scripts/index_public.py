"""Incrementally encode only current public title/abstract metadata."""
import json
from sqlalchemy.orm import Session
from astropaperhub.db import engine
from astropaperhub.retrieval import index_public

with Session(engine) as session:
    print(json.dumps(index_public(session)))
