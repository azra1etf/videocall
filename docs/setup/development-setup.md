# Development Setup

## Preduslovi

- Python 3.11 ili noviji
- Git
- VS Code (preporučeno)

## Kloniranje repozitorija

```bash
git clone https://github.com/azra1etf/videocall.git
cd videocall
```

## Kreiranje virtualnog okruženja

```bash
python -m venv .venv
```

Aktivacija na Windowsu (PowerShell):

```powershell
.\.venv\Scripts\Activate.ps1
```

Aktivacija na Linuxu:

```bash
source .venv/bin/activate
```

## Instalacija projekta i testnih zavisnosti

```bash
python -m pip install -e ".[dev]"
```

Instalacija dodatnih biblioteka za video:

```bash
python -m pip install -e ".[video]"
```

## Lokalna konfiguracija

Datoteka `.env.example` sadrži primjer
konfiguracije IP adresa i portova.
Lokalna konfiguracija može se čuvati u `.env`
datoteci koja se ne šalje na GitHub.
Automatsko učitavanje konfiguracije bit će
dodano tokom implementacije.

## Pokretanje registrara

```bash
python -m registrar.server
```

## Pokretanje klijenta

```bash
python -m client.app
```

## Pokretanje testova

```bash
python -m pytest
```

## Trenutno stanje

Registrar i klijent trenutno sadrže osnovne
ulazne tačke bez implementirane mrežne
komunikacije. Funkcionalnosti će biti dodane
tokom daljnjeg razvoja.