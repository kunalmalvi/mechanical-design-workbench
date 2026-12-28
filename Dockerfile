FROM python:3.12.16-slim-bookworm AS core
ENV PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENMDAO_REPORTS=0
WORKDIR /opt/machine
COPY requirements.lock engineering.lock .
RUN python -m pip install --no-cache-dir --require-hashes -r requirements.lock && python -m pip check
COPY LICENSE AGENTS.md CLAUDE.md SKILL.md README.md CHANGELOG.md CONTRIBUTING.md SECURITY.md ./
COPY docs docs
COPY tools/suite.py tools/test-plan.txt tools/install_skill.py tools/skill-files.txt tools/
COPY scripts scripts
COPY assets assets
COPY agents agents
COPY references references
COPY tests tests
RUN useradd --create-home --uid 10001 engineering && mkdir /work && chown engineering /work
USER engineering
CMD ["python", "tools/suite.py", "core"]
