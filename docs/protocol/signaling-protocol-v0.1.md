# Specifikacija signalizacijskog protokola (v0.1)

Ovaj dokument definiše signalizacijski protokol za registraciju korisnika i upravljanje pozivom jedan-na-jedan. Signalizacija ide preko TCP-a između svakog klijenta i registrara; video je zaseban, direktni UDP tok između klijenata.

## Transport i uokvirivanje poruka

- Transportni sloj signalizacije: TCP.
- Serijalizacija: jedan UTF-8 JSON objekat.
- Razgraničavanje: svaka poruka završava znakom novog reda (`\n`).
- Najveća dozvoljena kodirana poruka je 4096 bajtova, uključujući završni novi red.

`signaling.message.encode()` serijalizuje JSON bez dodatnih razmaka, kodira ga u UTF-8, dodaje `\n` i odbija poruku dužu od 4096 bajtova. `decode()` odbija primljeni niz duži od istog ograničenja prije JSON parsiranja.

Klijentski prijem čita najviše 4097 bajtova, nakon čega `decode()` odbija predugu poruku. Registrarov `asyncio` čitač ima limit od 4096 bajtova; preduga linija izaziva grešku čitanja, registrar vraća `400 BAD_REQUEST` i zatvara tu vezu. Ograničenje se odnosi na bajtove, ne na broj Unicode znakova.

## Struktura poruke

Svaka poruka je JSON objekat.

| Polje | Tip | Pravilo validacije |
|---|---|---|
| `version` | `string` | Mora biti `"0.1"`. |
| `type` | `string` | Mora biti `"REQUEST"` ili `"RESPONSE"`. |
| `method` | `string` | Mora biti `"REGISTER"`, `"INVITE"`, `"ACK"` ili `"BYE"`. |
| `call_id` | `string` | Obavezno; identifikuje registraciju ili poziv. |
| `sequence` | `int` | Obavezno; mora biti najmanje `1`. Logička vrijednost nije dozvoljena. |
| `from` | `string` | Obavezno; korisničko ime pošiljaoca. |
| `to` | `string` | Obavezno; korisničko ime primaoca. |
| `status_code` | `int` | Obavezno za `RESPONSE`; logička vrijednost nije dozvoljena. |
| `status_phrase` | `string` | Obavezno za `RESPONSE`. |
| `reply_address` | dodatno polje | Konstruktor ga šalje kada je poznata adresa za odgovor; trenutna opšta validacija ne provjerava tip ni obaveznost. |
| `media` | dodatno polje | Koristi se za opis planiranog video toka; trenutna opšta validacija ne provjerava tip ni obaveznost. |

Zahtjevi koje proizvodi `make_request()` sadrže `status_code: null`, `status_phrase: null`, `reply_address` i `media`, ali validacija zahtjeva strogo samo prvih sedam obaveznih polja iz tabele. Dodatna, nepoznata polja trenutno nisu zabranjena.

`call_id` i `sequence` povezuju odgovor s odgovarajućim zahtjevom. `make_response()` zadržava njihovu vrijednost, mijenja smjer polja `from` i `to`, te postavlja status odgovora.

## Metode i odgovori

| Metoda | Namjena |
|---|---|
| `REGISTER` | Klijent prijavljuje korisničko ime i aktivnu vezu registraru. |
| `INVITE` | Pozivalac započinje uspostavu poziva. |
| `ACK` | Pozivalac potvrđuje prihvaćeni poziv na aplikacijskom nivou. |
| `BYE` | Učesnik prekida poziv. |

| Kod | Fraza | Značenje |
|---|---|---|
| `180` | `RINGING` | Pozvani klijent je primio `INVITE`. |
| `200` | `OK` | Uspješna registracija ili potvrda prekida, zavisno od metode. |
| `200` | `ACCEPTED` | Pozvani klijent je prihvatio poziv. |
| `400` | `BAD_REQUEST` | Poruka nije ispravna prema formatu ili pravilima. |
| `404` | `USER_NOT_FOUND` | Pozvani korisnik nije registrovan. |
| `409` | `USERNAME_TAKEN` | Korisničko ime je vezano za drugu aktivnu vezu. |
| `486` | `BUSY` | Pozvani korisnik je zauzet drugim pozivom. |
| `501` | `NOT_IMPLEMENTED` | Metoda još nije podržana implementacijom. |
| `603` | `REJECTED` | Pozvani korisnik je odbio poziv. |

## Registracija

Klijent šalje `REGISTER` registraru. Registrar provjerava korisničko ime i vraća `200 OK` ili odgovarajuću grešku. Registracija predstavlja privremeni zapis korisničkog imena, prijavljene adrese i aktivne TCP veze u memorijskom imeniku; nije trajni korisnički račun i ne uključuje autentifikaciju.

```json
{"version":"0.1","type":"REQUEST","method":"REGISTER","status_code":null,"status_phrase":null,"call_id":"reg-001","sequence":1,"from":"alice","to":"registrar","reply_address":"192.168.1.10:5000","media":null}
{"version":"0.1","type":"RESPONSE","method":"REGISTER","status_code":200,"status_phrase":"OK","call_id":"reg-001","sequence":1,"from":"registrar","to":"alice","reply_address":null,"media":null}
```

## Planirani tok poziva

Sljedeći tok je ugovor za PB-12. Postojeći kod trenutno obrađuje `REGISTER`; prosljeđivanje `INVITE`, odgovora, `ACK` i `BYE` implementira se u PB-12.

```mermaid
sequenceDiagram
    participant A as Klijent A
    participant R as Registrar
    participant B as Klijent B
    A->>R: INVITE (to: bob, media_A)
    R->>B: INVITE
    B-->>R: 180 RINGING
    R-->>A: 180 RINGING
    B-->>R: 200 ACCEPTED (media_B)
    R-->>A: 200 ACCEPTED (media_B)
    A->>R: ACK
    R->>B: ACK
    Note over A,B: Direktni UDP video tok
    A->>R: BYE
    R->>B: BYE
    B-->>R: 200 OK
    R-->>A: 200 OK
```

Ako pozvani korisnik ne postoji, registrar vraća `404 USER_NOT_FOUND` pozivaocu. Ako je zauzet, registrar vraća `486 BUSY`. Pozvani korisnik može vratiti `603 REJECTED`.

`ACK` potvrđuje da je pozivalac primio prihvatanje poziva i omogućava pozvanom klijentu prelazak u aktivan poziv. To je signalizacijska potvrda u aplikacijskom protokolu, a ne TCP potvrda dostave.

## Stanja poziva i prekid

Pozivalac prelazi iz `IDLE` u `CALLING` slanjem `INVITE`, u `RINGING` prijemom `180 RINGING`, a u `IN_CALL` prijemom `200 ACCEPTED` i slanjem `ACK`. Kod `404`, `486` ili `603` vraća se u `IDLE`.

Pozvani klijent u stanju `IDLE` prijemom `INVITE` prelazi u `INCOMING_RINGING` i šalje `180 RINGING`. Odbijanje ga vraća u `IDLE`; prihvatanje ga vodi u `WAIT_ACK`, a prijem `ACK` u `IN_CALL`.

Bilo koji učesnik iz `IN_CALL` šalje `BYE`. Druga strana vraća `200 OK`, obje strane oslobađaju stanje poziva i vraćaju se u `IDLE`, tako da je moguć naredni poziv bez ponovnog pokretanja aplikacije.

Klijent mora ograničiti čekanje odgovora korisnika i reagovati na zatvaranje TCP veze. Ovaj dokument ne propisuje konkretne vrijednosti vremenskih ograničenja; one nisu implementirane niti dogovorene. Registrar pri zatvaranju veze već uklanja registraciju vezanu za tu vezu. PB-12 treba definisati i implementirati čišćenje aktivnog stanja poziva pri prekidu veze.

## Pouzdanost

TCP osigurava uređenu i pouzdanu dostavu bajtova dok je veza aktivna. Zato signalizacijski protokol ne uvodi UDP retransmisijske tajmere, aplikacijsko ponovno slanje niti periodičnu registraciju. Aplikacija i dalje mora obraditi neispravne poruke, odbijanje poziva, vremenska ograničenja korisničkog odgovora i zatvaranje veze.

## Literatura

- RFC 3261: *SIP: Session Initiation Protocol*
- RFC 3264: *An Offer/Answer Model with SDP*
- RFC 3550: *RTP: A Transport Protocol for Real-Time Applications*
- RFC 2435: *RTP Payload Format for JPEG-compressed Video*
- G. K. Wallace, *The JPEG Still Picture Compression Standard*, 1991
- ITU-T T.81: *JPEG*
