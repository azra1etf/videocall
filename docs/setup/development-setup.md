# Razvojno okruženje

## Preduslovi

- Python 3.11 ili noviji
- Git
- VS Code ili drugi editor po izboru

## Kloniranje i virtualno okruženje

```bash
git clone https://github.com/azra1etf/videocall.git
cd videocall
python -m venv .venv
```

Aktivacija na Windowsu:

```powershell
.\.venv\Scripts\Activate.ps1
```

Aktivacija na Linuxu ili macOS-u:

```bash
source .venv/bin/activate
```

## Instalacija

Za projekat i testne zavisnosti:

```bash
python -m pip install -e ".[dev]"
```

Za planirane video zavisnosti:

```bash
python -m pip install -e ".[video]"
```

## Konfiguracija

Klijent čita `REGISTRAR_HOST` i `REGISTRAR_PORT` iz okruženja, a registrar `REGISTRAR_BIND_HOST` i `REGISTRAR_PORT`. Argumenti komandne linije imaju prednost nad varijablama okruženja.

`.env.example` je primjer vrijednosti. Python klijent i registrar trenutno ne učitavaju `.env` automatski; vrijednosti za lokalno pokretanje treba postaviti u shellu ili proslijediti argumentima. Docker Compose učitava `.env` prema vlastitim pravilima.

## Pokretanje registrara

```bash
python -m registrar.server
```

Registrar sluša TCP veze i obrađuje registraciju korisnika.

## Pokretanje klijenta

```bash
python -m client.app
```

Za neposrednu registraciju pri pokretanju:

```bash
python -m client.app --user alice
```

Postojeći terminalski klijent podržava `register <ime>`, `help` i `quit`. Dodatne radnje poziva definirane su u arhitekturi i protokolu kao cilj PB-12.

## Testovi

Iz korijena repozitorija pokrenuti:

```bash
python -m pytest
```

Repozitorij sadrži testove za strukturu projekta, format signalizacijskih poruka, registry i TCP registrar. Ova uputa ne potvrđuje njihov rezultat izvršavanja.
