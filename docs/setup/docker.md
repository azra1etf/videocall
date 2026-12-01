# Pokretanje registrara u Docker kontejneru

## Preduslovi

- Docker Desktop na Windowsu ili macOS-u, odnosno Docker Engine na Linuxu
- Dostupne komande `docker --version` i `docker compose version`

## Konfiguracija

Registrar sluša TCP port određen varijablom `REGISTRAR_PORT`; podrazumijevana vrijednost je `5000`. U kontejneru je `REGISTRAR_BIND_HOST=0.0.0.0` kako bi registrar bio dostupan izvan kontejnera.

Za promjenu porta kopirati `.env.example` u `.env` i promijeniti `REGISTRAR_PORT`:

```bash
cp .env.example .env
```

Na Windowsu:

```powershell
copy .env.example .env
```

## Docker Compose

Izgradnja i pokretanje registrara:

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

## Čisti Docker

```bash
docker build -t videocall-registrar .
docker run -d --name videocall-registrar -p 5000:5000 videocall-registrar
```

Pokretanje na drugom portu, primjerice `6000`:

```bash
docker run -d --name videocall-registrar -e REGISTRAR_PORT=6000 -p 6000:6000 videocall-registrar
```

## Provjera dostupnosti

U logu registrara očekuje se poruka oblika:

```text
Registrar sluša na 0.0.0.0:5000 (TCP)
```

Na Windowsu se port može provjeriti naredbom:

```powershell
Test-NetConnection localhost -Port 5000
```

Klijenti s drugog računara u lokalnoj mreži koriste IP adresu računara na kojem Docker objavljuje port, a ne internu IP adresu kontejnera. Tu adresu proslijediti klijentu preko `--host` ili varijable `REGISTRAR_HOST`.

Registrar trenutno prima TCP konekcije, obrađuje `REGISTER` poruke i održava memorijski imenik aktivnih korisnika. Planirani pozivni tok koristi isti TCP kanal za prosljeđivanje signalizacije; video ostaje direktni UDP tok između klijenata.
