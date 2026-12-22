"""Punctul de intrare pentru un server WSGI de producție (gunicorn).

    gunicorn --workers 1 --threads 16 --bind 127.0.0.1:5055 wsgi:app

Un singur worker: joburile de scanare și descoperire rulează în fire din proces, iar starea lor și limitele de
cereri sunt ținute în memorie. Cu mai mulți workeri, o cerere de stare ar putea ajunge la alt proces.
Detalii: docs/project/Publicare_server_web.md.
"""
from app import create_app

app = create_app()
