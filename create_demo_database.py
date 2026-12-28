"""Build a shareable SQLite database from sample data only."""
import os
import runpy
import shutil
import tempfile
from pathlib import Path

from app import app, init_db

destination = Path(__file__).resolve().parent / 'database' / 'demo.sqlite3'
if destination.exists():
    raise SystemExit('database/demo.sqlite3 already exists. Move it elsewhere before rebuilding.')

with tempfile.TemporaryDirectory() as directory:
    app.config['DATABASE'] = os.path.join(directory, 'demo.sqlite3')
    with app.app_context():
        init_db()
    runpy.run_module('seed_workers', run_name='__main__')
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(app.config['DATABASE'], destination)

print('Created database/demo.sqlite3 with sample data only.')
