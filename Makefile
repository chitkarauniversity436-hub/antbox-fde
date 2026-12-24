PYTHON ?= python
API_URL ?= http://127.0.0.1:8000

.PHONY: setup run replay metrics digest test migrate clean

setup:
	$(PYTHON) -m pip install -r requirements.txt

migrate:
	alembic upgrade head

run:
	uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

replay:
	$(PYTHON) scripts/replay.py --url $(API_URL) --order asc

metrics:
	$(PYTHON) scripts/calculate_metrics.py
	$(PYTHON) scripts/generate_evidence.py

digest:
	$(PYTHON) scripts/generate_digest.py

test:
	$(PYTHON) -m pytest --cov=app --cov-report=term-missing

clean:
	$(PYTHON) -c "import shutil, pathlib; [p.unlink() for p in pathlib.Path('.').glob('*.db*')]; [shutil.rmtree(d, ignore_errors=True) for d in ('.pytest_cache', 'htmlcov')]"
