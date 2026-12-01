FROM python:3.12-slim

# Bez .pyc fajlova i bez baferovanja izlaza, da se logovi odmah vide u `docker logs`
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    REGISTRAR_BIND_HOST=0.0.0.0 \
    REGISTRAR_PORT=5000

WORKDIR /app

# Registrar koristi samo standardnu biblioteku; video zavisnosti (numpy, opencv...) se ne instaliraju
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir .

# Pokretanje bez root korisnika
RUN useradd --create-home --uid 1000 registrar
USER registrar

EXPOSE 5000/tcp

CMD ["python", "-m", "registrar.server"]
