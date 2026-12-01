# Arhitektura sistema – Video poziv


## 1. Pregled

Sistem se sastoji od tri izvršne komponente:

| Komponenta | Broj instanci | Gdje radi |
|---|---|---|
| Registrar | 1 | Docker kontejner |
| Klijent A | 1 | Računar 1 |
| Klijent B | 1 | Računar 2 (ista LAN mreža) |

Osnovno pravilo: **signalizacija ide preko registrara, video ide direktno između klijenata.** Video nikada ne prolazi kroz registrar.

Obim: dva računara, ista lokalna mreža, poziv jedan-na-jedan. NAT, internet pozivi i zvuk nisu dio obaveznog dijela.

## 2. Dijagram arhitekture

```mermaid
flowchart TB
    R["<b>Registrar</b><br/>korisnik → adresa/veza<br/>(Docker kontejner, TCP)"]
    A["<b>Klijent A</b><br/>CLI komande · mašina stanja<br/>codec · kamera i prozor"]
    B["<b>Klijent B</b><br/>CLI komande · mašina stanja<br/>codec · kamera i prozor"]

    A <-->|"signalizacija (TCP, tekstualne poruke)<br/>REGISTER, INVITE, ACK, BYE"| R
    B <-->|"signalizacija (TCP, tekstualne poruke)<br/>REGISTER, INVITE, ACK, BYE"| R
    A <==>|"video: UDP paketi (fragmenti frejma)<br/>direktno, bez registrara"| B
```

Video tok (podebljana strelica) postoji tek kada je poziv uspostavljen. 

## 3. Komponente i odgovornosti

### 3.1 Registrar

Odgovornosti:
- **Registracija:** prima `REGISTER`, validira poruku, upisuje korisnika.
- **Pamćenje adrese:** u memorijskom rječniku (bez baze) čuva korisničko ime, adresu/vezu i status (npr. `IDLE`, `BUSY`).
- **Pronalaženje:** pretraga korisnika po imenu; ako ne postoji, vraća `USER_NOT_FOUND`.
- **Signalizacijsko povezivanje:** prosljeđuje `INVITE` i odgovore (`RINGING`, `ACCEPTED`, `REJECTED`, `BUSY`), te `ACK` i `BYE` između pozivaoca i pozvanog.
- **Robusnost:** neispravna poruka ili pad jedne konekcije ne smije srušiti registrar. Podržava najmanje dvije istovremene klijentske konekcije.

Registrar ne obrađuje video i ne zna ništa o codecu.


### 3.2 Klijent

Odgovornosti:
- **Komande (terminal):** npr. `register <ime>`, `call <ime>`, `accept`, `reject`, `hangup`, `quit`.
- **Signalizacija:** šalje i prima poruke prema registraru, koristeći zajednički parser/serializer.
- **Mašina stanja poziva:** stanja pozivaoca i pozvanog (npr. `IDLE`, `CALLING`, `RINGING`, `IN_CALL`, `TERMINATING`). Nakon prekida oba klijenta se vraćaju u `IDLE`. Tačna stanja i prijelazi definišu se u `signaling-protocol-v0.1.md`.
- **Codec:** kodiranje frejma s kamere i dekodiranje primljenog frejma (JPEG-like, DCT, kvantizacija, zlib).
- **Video transport:** dijeljenje kodiranog frejma u UDP pakete, slanje, prijem i sastavljanje, uključujući paketne izvan redoslijeda; nepotpun frejm se odbacuje.
- **Kamera i prozor:** OpenCV, samo za snimanje, prikaz i čitanje video fajlova.

## 4. Komunikacija

| Veza | Protokol | Sadržaj | 
|---|---|---| 
| Klijent ↔ Registrar | TCP  | tekstualne poruke zahtjev–odgovor | 
| Klijent ↔ Klijent | UDP | video paketi | 

Tok poziva (sažeto):

```mermaid
sequenceDiagram
    participant A as Klijent A
    participant R as Registrar
    participant B as Klijent B
    A->>R: REGISTER (alice)
    R-->>A: OK
    B->>R: REGISTER (bob)
    R-->>B: OK
    A->>R: INVITE (to=bob, opis video toka)
    R->>B: INVITE
    B-->>R: RINGING
    R-->>A: RINGING
    B-->>R: ACCEPTED
    R-->>A: ACCEPTED
    A->>R: ACK
    R->>B: ACK
    A-)B: video (UDP, direktno)
    B-)A: video (UDP, direktno)
    A->>R: BYE
    R->>B: BYE
```

`INVITE` nosi opis video toka: IP adresu, port, codec, rezoluciju i FPS. Na osnovu toga klijenti znaju kamo direktno slati video.

## 5. Logički moduli


| Modul | Odgovornost | Koriste ga |
|---|---|---|
| `registrar` | server, registry (rječnik korisnika), handleri zahtjeva | samo registrar |
| `client` | terminalske komande (`app.py`), mrežna veza (`connection.py`), glavna petlja | klijent |
| `signaling` | format poruka, parser/serializer, mašina stanja poziva | **registrar i klijent** |
| `codec` | RGB↔YCbCr, 4:2:0, DCT, kvantizacija, cik-cak, zlib; PSNR | klijent |
| `transport` | video paket (zaglavlje), fragmentacija, sastavljanje frejma, UDP slanje/prijem | klijent |

Pravila zavisnosti:
- `signaling` je zajednički modul; parser/serializer se **ne duplicira** u klijentu i registraru.
- `codec` ne zna ništa o mreži, a `transport` ne zna ništa o internoj strukturi codeca (prima bajtove kodiranog frejma).
- `registrar` ne uvozi `codec` ni `transport`.
- `client` povezuje sve module; `registrar` koristi samo `signaling`.

```mermaid
flowchart LR
    client --> signaling
    client --> codec
    client --> transport
    registrar --> signaling
```

## 6. Konfiguracija (IP adrese i portovi)

Ništa se ne fiksira u kodu. Vrijednosti dolaze iz okruženja (`.env`, vidi `.env.example`) ili argumenata komandne linije.

| Varijabla | Značenje | Primjer (samo ilustracija) |
|---|---|---|
| `REGISTRAR_HOST` | adresa na kojoj klijent traži registrar | `192.168.1.10` |
| `REGISTRAR_PORT` | TCP port registrara | `5060` |
| `REGISTRAR_BIND` | adresa slušanja registrara (u kontejneru `0.0.0.0`) | `0.0.0.0` |
| `CLIENT_VIDEO_IP` | IP klijenta koja se šalje u INVITE | automatski ili ručno |
| `CLIENT_VIDEO_PORT` | UDP port za prijem videa | `5004` |

Napomene:
- Registrar u Dockeru mapira konfigurabilan port (`compose.yaml`).
- Dva klijenta na istom računaru (testiranje) moraju imati različite `CLIENT_VIDEO_PORT` vrijednosti.
- Argumenti komandne linije imaju prednost nad `.env`.
