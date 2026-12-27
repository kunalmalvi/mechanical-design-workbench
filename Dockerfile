FROM python:3.12.16-slim-bookworm AS core
ENV PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENMDAO_REPORTS=0
WORKDIR /opt/machine
COPY requirements.lock .
RUN python -m pip install --no-cache-dir --require-hashes -r requirements.lock && python -m pip check
COPY SKILL.md README.md ./
COPY scripts scripts
COPY assets assets
COPY agents agents
COPY references references
COPY tests tests
RUN useradd --create-home --uid 10001 engineering && mkdir /work && chown engineering /work
USER engineering
CMD ["python", "-m", "unittest", "discover", "-s", "tests", "-v"]
