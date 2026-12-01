# Video poziv — vlastiti signalizacijski protokol i video kodek

Studentski projekat razvoja aplikacije za video pozive između dva računara u istoj lokalnoj mreži. Projekat se razvija u Pythonu, uz vlastiti signalizacijski protokol po uzoru na SIP i video kodek po uzoru na JPEG.

Cilj projekta je povezati uspostavu poziva, obradu slike i mrežni prenos u cjelovit komunikacijski sistem, uz primjenu testiranja, dokumentovanja i timskog razvoja softvera.

## Funkcionalnosti

Osnovni obuhvat proizvoda čine:

- Registracija korisnika na registrar i pozivanje sagovornika po korisničkom imenu.
- Prihvatanje i odbijanje dolaznog poziva.
- Obavještavanje o zauzetom ili nepostojećem korisniku.
- Dvosmjerni prenos i prikaz slike s kamere.
- Prekid poziva s bilo koje strane i mogućnost pokretanja novog poziva.
- Obrada nepotpunih video frejmova uz zadržavanje posljednje ispravne slike.

Osnovna verzija namijenjena je pozivima jedan na jedan unutar lokalne mreže. Zvuk i grupni pozivi predstavljaju dodatna proširenja.

## Komponente sistema

**Registrar** vodi evidenciju registrovanih korisnika i učestvuje u njihovom povezivanju.

**Klijenti** upravljaju pozivom, obrađuju sliku s kamere i razmjenjuju video. Video se prenosi direktno između klijenata, bez prolaska kroz registrar.

Detaljan opis nalazi se u [arhitekturi sistema](docs/architecture/system-architecture.md).

## Tehnologije

- Python 3.11 ili noviji.
- NumPy, SciPy i zlib za obradu i kompresiju slike.
- OpenCV za kameru, čitanje video fajlova i prikaz slike.
- pytest za automatizovane testove.
- Docker za pokretanje registrara.

## Pokretanje

Upute za pripremu i aktiviranje Python virtualnog okruženja nalaze se u [uputama za razvojno okruženje](docs/setup/development-setup.md).

Iz korijena repozitorija, uz aktivirano virtualno okruženje, instalirati projekat i razvojne zavisnosti:

```bash
python -m pip install -e ".[dev,video]"
```

Pokrenuti registrar pomoću Dockera:

```bash
docker compose up --build -d
```

U zasebnom terminalu, uz aktivirano virtualno okruženje, pokrenuti prvog klijenta:

```bash
python -m client.app --user alice
```

U drugom terminalu pokrenuti drugog klijenta:

```bash
python -m client.app --user bob
```

Ovi primjeri koriste registrar na istom računaru. Pri radu na različitim računarima klijentu se opcijom `--host` navodi IP adresa računara na kojem je registrar. Korisnička imena moraju biti različita.

Dostupne komande prikazuju se unosom `help` u klijentu.

Detalji konfiguracije i upravljanja kontejnerom nalaze se u [Docker uputama](docs/setup/docker.md).

## Testovi

Iz korijena repozitorija pokrenuti:

```bash
python -m pytest
```

## Dokumentacija

- [Vizija proizvoda](docs/requirements/product-vision.md)
- [Korisničke persone](docs/requirements/user-persona.md)
- [Arhitektura sistema](docs/architecture/system-architecture.md)
- [Signalizacijski protokol](docs/protocol/signaling-protocol-v0.1.md)
- [Format video paketa](docs/protocol/video-packet-v0.1.md)
- [Arhitektonske odluke](docs/adr/)
- [Razvojno okruženje](docs/setup/development-setup.md)
- [Docker](docs/setup/docker.md)

## Rad na projektu

Product Backlog, korisničke priče, kriteriji prihvatanja i planiranje sprintova vode se na GitHub Projects ploči.

Promjene se pripremaju na zasebnim granama i uključuju u `main` kroz pull request uz pregled drugog člana tima. Greške i prijedlozi evidentiraju se kroz GitHub Issues.

## Tim

| Ime i prezime | Uloga |
|---|---|
| Darijo Raca | Product Owner / Developer |
| Azra Kovač | Scrum Master / Developer |
| Semir Jamaković | Developer |
| Ilhana Balić | Developer |
| Nejra Kozica | Developer |
| Bakir Goran | Developer |
| Kerim Đendušić | Developer |
