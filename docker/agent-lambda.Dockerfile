FROM public.ecr.aws/lambda/python:3.12

# Built for linux/amd64 in CI. Dependencies come from the lockfile (exported to
# build/requirements-agent.txt by the deploy workflow), the project is copied as-is so
# the git-ignored ephemeris kernel (fetched by scripts/fetch_ephemeris.py) ships too.
COPY build/requirements-agent.txt ./requirements.txt
RUN pip install --no-cache-dir uv && \
    uv pip install --system --no-cache -r requirements.txt

COPY src/astrolocator ${LAMBDA_TASK_ROOT}/astrolocator

CMD ["astrolocator.servers.agent.main.handler"]
