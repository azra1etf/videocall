# Arhitektura sistema — video poziv

Ovaj dokument opisuje ciljnu arhitekturu proizvoda: video poziv jedan-na-jedan između dva računara u istoj lokalnoj mreži.

## Pregled

Sistem ima jedan registrar i dva klijenta. Signalizacija ide preko TCP-a između svakog klijenta i registrara. Registrar prosljeđuje signalizacijske poruke između učesnika. Video se nakon uspostave poziva šalje direktno između klijenata preko UDP-a i ne prolazi kroz registrar.

```mermaid
flowchart TB
    R[Registrar<br/>korisnik → aktivna TCP veza]
    A[Klijent A<br/>CLI · stanje poziva · codec · kamera]
    B[Klijent B<br/>CLI · stanje poziva · codec · kamera]
    A <-->|TCP signalizacija| R
    B <-->|TCP signalizacija| R
    A <-->|UDP video paketi| B
```

## Komponente

### Registrar

Registrar održava memorijski imenik registrovanih korisnika. Zapis povezuje korisničko ime, prijavljenu adresu, aktivnu TCP vezu i stanje dostupnosti. Nema bazu podataka, trajne korisničke račune ni autentifikaciju.

Registrar prima `REGISTER`, validira korisničko ime i vraća odgovor. Ista veza može osvježiti adresu; drugo aktivno povezivanje s istim imenom se odbija. Pri zatvaranju TCP veze registrar uklanja korisnika vezanog za tu vezu.

Za poziv registrar prema odabranom proxy modelu prosljeđuje `INVITE`, odgovore, `ACK` i `BYE` aktivnoj vezi drugog učesnika. Također čuva stanje potrebno za provjeru zauzetosti i oslobađanje resursa pri prekidu veze.

### Klijent

Klijent se registruje, upravlja stanjem poziva i prikazuje poruke korisniku. Ciljne terminalske radnje su `register <ime>`, `call <ime>`, `accept`, `reject`, `hangup`, `help` i `quit`.

Pozivalac prelazi kroz `IDLE`, `CALLING`, `RINGING` i `IN_CALL`. Pozvani klijent prelazi kroz `IDLE`, `INCOMING_RINGING`, `WAIT_ACK` i `IN_CALL`. `BYE` i zatvaranje veze oslobađaju poziv i vraćaju klijenta u stanje iz kojeg je moguć novi poziv.

Klijent povezuje signalizaciju, video codec, UDP transport, kameru i prikaz slike. Codec obrađuje frejmove, a transport ih fragmentira i sastavlja bez poznavanja interne strukture kodeka.

### Codec

Codec je zamišljen po uzoru na JPEG. Prvi implementirani koraci obrade su podjela kanala slike na blokove 8 × 8 i dvodimenzionalna DCT.

Modul `codec.blocks` dijeli kanal visine `H` i širine `W` na blokove i sastavlja ih natrag. Dimenzije koje nisu djeljive s 8 dopunjavaju se ponavljanjem rubnih piksela, a pri sastavljanju se dopuna odbacuje, pa se vraća kanal originalnih dimenzija. Blokovi se čuvaju u nizu oblika `(redovi blokova, kolone blokova, 8, 8)`.

Modul `codec.dct` računa DCT-II i inverznu DCT pomoću funkcija `scipy.fft.dct` i `scipy.fft.idct` s ortogonalnom normalizacijom (`norm="ortho"`), po redovima, a zatim po kolonama svakog bloka. Podjela, sastavljanje i transformacije rade nad cijelim nizom blokova odjednom, bez petlji po pojedinačnim blokovima. Bez kvantizacije je rekonstrukcija tačna do numeričke greške računanja s pokretnim zarezom.

## Tok poziva

```mermaid
sequenceDiagram
    participant A as Klijent A
    participant R as Registrar
    participant B as Klijent B
    A->>R: REGISTER
    R-->>A: 200 OK
    B->>R: REGISTER
    R-->>B: 200 OK
    A->>R: INVITE
    R->>B: INVITE
    B-->>R: 180 RINGING
    R-->>A: 180 RINGING
    B-->>R: 200 ACCEPTED
    R-->>A: 200 ACCEPTED
    A->>R: ACK
    R->>B: ACK
    A-->>B: UDP video
    A->>R: BYE
    R->>B: BYE
    B-->>R: 200 OK
    R-->>A: 200 OK
```

`404 USER_NOT_FOUND`, `486 BUSY` i `603 REJECTED` prekidaju neuspjeli pokušaj poziva bez uspostave video toka.

## Moduli i zavisnosti

| Modul | Odgovornost |
|---|---|
| `signaling` | JSON format poruka, validacija i pomoćne funkcije za zahtjeve i odgovore. |
| `registrar` | TCP server, memorijski imenik i obrada signalizacije. |
| `client` | Terminalski interfejs, TCP veza prema registraru i mašina stanja poziva. |
| `codec` | Kodiranje i dekodiranje slike: blokovi 8 × 8 i DCT. |
| `transport` | UDP video paketi, fragmentacija i sastavljanje frejmova. |

`registrar` koristi samo `signaling`; ne obrađuje video. `codec` ne zna ništa o mreži, a `transport` radi s kodiranim bajtovima. `client` povezuje te module.

## Konfiguracija

| Varijabla ili argument | Koristi je | Značenje |
|---|---|---|
| `REGISTRAR_HOST` ili `--host` | klijent | Adresa registrara; podrazumijevano `127.0.0.1`. |
| `REGISTRAR_PORT` ili `--port` | klijent i registrar | TCP port registrara; podrazumijevano `5000`. |
| `REGISTRAR_BIND_HOST` ili `--host` | registrar | Adresa na kojoj registrar sluša; podrazumijevano `0.0.0.0`. |
| `VIDEO_PORT` | `.env.example` | Rezervisana vrijednost; trenutni klijentski kod je ne čita. |

`REGISTRAR_BIND` nije naziv koji čita postojeći kod. Planirane video varijable, kao što su zasebna IP adresa ili UDP port po klijentu, još nisu implementirani ugovor klijenta i ne treba ih tretirati kao aktivnu konfiguraciju.
