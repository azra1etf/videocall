# Pokretanje registrara u Docker kontejneru

## Preduslovi

- Docker Desktop (Windows/Mac) ili Docker Engine (Linux)
- Provjera: `docker --version` i `docker compose version`

## Konfiguracija

Port registrara se podešava varijablom `REGISTRAR_PORT` (default `5000`).
Za promjenu porta kopirati `.env.example` u `.env` i izmijeniti vrijednost:

```bash
cp .env.example .env        # Windows: copy .env.example .env
```

U kontejneru registrar uvijek sluša na `0.0.0.0`, kako bi bio dostupan izvan kontejnera.

## Varijanta 1: Docker Compose (preporučeno)

Izgradnja i pokretanje:

```bash
docker compose up --build -d
```

Pregled logova:

```bash
docker compose logs -f registrar
```

Zaustavljanje:

```bash
docker compose down
```

## Varijanta 2: čisti Docker

Izgradnja image-a:

```bash
docker build -t videocall-registrar .
```

Pokretanje kontejnera:

```bash
docker run -d --name videocall-registrar -p 5000:5000 videocall-registrar
```

Pokretanje na drugom portu (npr. 6000):

```bash
docker run -d --name videocall-registrar -e REGISTRAR_PORT=6000 -p 6000:6000 videocall-registrar
```

Logovi i zaustavljanje:

```bash
docker logs -f videocall-registrar
docker stop videocall-registrar
docker rm videocall-registrar
```

## Provjera da je port dostupan klijentima

U logu treba stajati:

```
Registrar sluša na 0.0.0.0:5000 (TCP)
```

Provjera s istog računara (Windows PowerShell):

```powershell
Test-NetConnection localhost -Port 5000
```

Linux/Mac:

```bash
nc -vz localhost 5000
```

Nakon spajanja u logu registrara pojavljuje se red `TCP konekcija od ...`.

Klijenti s drugog računara u istoj LAN mreži koriste IP adresu računara na kojem
radi Docker (npr. `192.168.1.10`), a ne IP adresu kontejnera. Tu adresu treba
upisati u `REGISTRAR_HOST` na klijentu. Na Windowsu je potrebno dozvoliti port
kroz firewall ako se klijenti ne mogu spojiti.

## Napomena

Signalizacija ide preko TCP-a. Registrar trenutno samo prima TCP konekcije i
ispisuje primljene podatke u log. Obrada poruka `REGISTER`, `INVITE`, `ACK` i
`BYE` dodaje se u zasebnoj priči.
