\# Specifikacija signalizacijskog protokola (v0.1)



Ovaj dokument definiše signalizacijski protokol za registraciju korisnika i upravljanje 1-na-1 video pozivom.



\\---



\## Transport i uokvirivanje poruka



\* Transportni sloj: UDP

\* Serijalizacija: UTF-8 kodirani JSON objekti

\* Razdvajanje poruka: 1 UDP datagram=1 JSON poruka. Svaka signalizacijska poruka šalje se kao jedan samostalan UDP datagram maksimalne veličine do 1400 bajtova, kako bi se izbjegla IP fragmentacija. Nema potrebe za graničnicima jer UDP čuva granice poruka.



\\---



\## Struktura poruke i obavezna polja



Svaka poruka (zahtjev ili odgovor) je JSON objekat sa sljedećim obaveznim poljima zaglavlja:



|Polje|Tip|Opis|

|-|-|-|

|`version`|`string`|Verzija protokola|

|`type`|`string`|Tip poruke: `"REQUEST"` ili `"RESPONSE"`.|

|`method`|`string`|Metoda zahtjeva na koju se poruka odnosi (`REGISTER`, `INVITE`, `ACK`, `BYE`).|

|`status\\\_code`|`int \\| null`|Numerički kod statusa za `RESPONSE` poruke, za `REQUEST` je `null`.|

|`status\\\_phrase`|`string \\| null`|Tekstualni opis statusa (`"RINGING"`, `"ACCEPTED"`), za `REQUEST` je `null`.|

|`call\\\_id`|`string`|Jedinstveni identifikator sesije. Za `REGISTER` može biti jedinstveni ID.|

|`sequence`|`int`|Monotono rastući redni broj poruke unutar istog `call\\\_id` (počinje od `1`).|

|`from`|`string`|Korisničko ime pošiljaoca zahtjeva.|

|`to`|`string`|Korisničko ime primaoca zahtjeva.|

|`reply\\\_address`|`string`|IP adresa i UDP port na kojem pošiljalac prima dalju signalizaciju.|

|`media`|`object \\| null`|Opis medijskog toka obaveznog kod `INVITE` i `200 ACCEPTED`, inače `null`.|



\### Struktura `media` toka



```json

{

&#x20; "ip": "192.168.1.10",

&#x20; "port": 6000,

&#x20; "codec": "MJPEG-CUSTOM",

&#x20; "resolution": "320x240",

&#x20; "fps": 15

}



```



\\---



\## Poruke i odgovori



\### Zahtjevi



\* `REGISTER`: Klijent prijavljuje svoje korisničko ime i `reply\\\_address`.

\* `INVITE`: Pozivalac inicira video poziv i šalje svoje parametre za prijem videa (`media`).

\* `ACK`: Pozivalac potvrđuje prijem na `INVITE` i pokreće slanje videa.

\* `BYE`: Bilo koja strana prekida uspostavljeni poziv.



\### Kodovi odgovora (po SIP standardu)



|Kod|Naziv (`status\\\_phrase`)|Značenje|

|-|-|-|

|`180`|`RINGING`|Pozvani klijent je primio `INVITE` i obavještava korisnika o pozivu.|

|`200`|`ACCEPTED`|Kod `REGISTER` prijava se potvrđuje, a kod `INVITE` se prihvata poziv.|

|`603`|`REJECTED`|Pozvani korisnik je odbio poziv.|

|`404`|`USER\\\_NOT\\\_FOUND`|Traženi korisnik nije registrovan.|

|`486`|`BUSY`|Pozvani korisnik je trenutno u drugom aktivnom pozivu.|



\\---



\## Primjeri poruka (JSON)



\### Registracija (`REGISTER` -> `200 ACCEPTED`)



```json

{"version": "0.1", "type": "REQUEST", "method": "REGISTER", "status\\\_code": null, "status\\\_phrase": null, "call\\\_id": "reg-001", "sequence": 1, "from": "alice", "to": "registrar", "reply\\\_address": "192.168.1.10:5060", "media": null}

{"version": "0.1", "type": "RESPONSE", "method": "REGISTER", "status\\\_code": 200, "status\\\_phrase": "OK", "call\\\_id": "reg-001", "sequence": 1, "from": "registrar", "to": "alice", "reply\\\_address": "192.168.1.1:5000", "media": null}

```



\### Uspostava poziva (`INVITE` -> `180 RINGING` -> `200 ACCEPTED` -> `ACK`)



```json

{"version": "0.1", "type": "REQUEST", "method": "INVITE", "status\\\_code": null, "status\\\_phrase": null, "call\\\_id": "550e8400-e29b-41d4-a716-446655440000", "sequence": 1, "from": "alice", "to": "bob", "reply\\\_address": "192.168.1.10:5060", "media": {"ip": "192.168.1.10", "port": 6000, "codec": "MJPEG-CUSTOM", "resolution": "320x240", "fps": 15}}

{"version": "0.1", "type": "RESPONSE", "method": "INVITE", "status\\\_code": 180, "status\\\_phrase": "RINGING", "call\\\_id": "550e8400-e29b-41d4-a716-446655440000", "sequence": 1, "from": "bob", "to": "alice", "reply\\\_address": "192.168.1.20:5060", "media": null}

{"version": "0.1", "type": "RESPONSE", "method": "INVITE", "status\\\_code": 200, "status\\\_phrase": "ACCEPTED", "call\\\_id": "550e8400-e29b-41d4-a716-446655440000", "sequence": 1, "from": "bob", "to": "alice", "reply\\\_address": "192.168.1.20:5060", "media": {"ip": "192.168.1.20", "port": 6002, "codec": "MJPEG-CUSTOM", "resolution": "320x240", "fps": 15}}

{"version": "0.1", "type": "REQUEST", "method": "ACK", "status\\\_code": null, "status\\\_phrase": null, "call\\\_id": "550e8400-e29b-41d4-a716-446655440000", "sequence": 2, "from": "alice", "to": "bob", "reply\\\_address": "192.168.1.10:5060", "media": null}

```



\### Odbijanje i greške (`603 REJECTED`, `486 BUSY`, `404 USER\\\_NOT\\\_FOUND`)



```json

{"version": "0.1", "type": "RESPONSE", "method": "INVITE", "status\\\_code": 603, "status\\\_phrase": "REJECTED", "call\\\_id": "550e8400-e29b-41d4-a716-446655440000", "sequence": 1, "from": "bob", "to": "alice", "reply\\\_address": "192.168.1.20:5060", "media": null}

{"version": "0.1", "type": "RESPONSE", "method": "INVITE", "status\\\_code": 486, "status\\\_phrase": "BUSY", "call\\\_id": "550e8400-e29b-41d4-a716-446655440000", "sequence": 1, "from": "bob", "to": "alice", "reply\\\_address": "192.168.1.20:5060", "media": null}

{"version": "0.1", "type": "RESPONSE", "method": "INVITE", "status\\\_code": 404, "status\\\_phrase": "USER\\\_NOT\\\_FOUND", "call\\\_id": "550e8400-e29b-41d4-a716-446655440000", "sequence": 1, "from": "registrar", "to": "alice", "reply\\\_address": "192.168.1.1:5000", "media": null}

```



\### Prekid poziva (`BYE` -> `200 ACCEPTED`)



```json

{"version": "0.1", "type": "REQUEST", "method": "BYE", "status\\\_code": null, "status\\\_phrase": null, "call\\\_id": "550e8400-e29b-41d4-a716-446655440000", "sequence": 3, "from": "bob", "to": "alice", "reply\\\_address": "192.168.1.20:5060", "media": null}

{"version": "0.1", "type": "RESPONSE", "method": "BYE", "status\\\_code": 200, "status\\\_phrase": "OK", "call\\\_id": "550e8400-e29b-41d4-a716-446655440000", "sequence": 3, "from": "alice", "to": "bob", "reply\\\_address": "192.168.1.10:5060", "media": null}

```



\\---



\## Tokovi poruka i mašine stanja



\### Dijagram toka (Uspješan poziv i prekid)



```mermaid

sequenceDiagram

&#x20;   participant A as Klijent A (Pozivalac)

&#x20;   participant R as Registrar

&#x20;   participant B as Klijent B (Pozvani)



&#x20;   A->>R: REGISTER (alice)

&#x20;   R-->>A: 200 OK

&#x20;   B->>R: REGISTER (bob)

&#x20;   R-->>B: 200 OK



&#x20;   A->>R: INVITE (to: bob, media\\\_A)

&#x20;   R->>B: INVITE (from: alice, media\\\_A)

&#x20;   B-->>R: 180 RINGING

&#x20;   R-->>A: 180 RINGING

&#x20;   B-->>R: 200 ACCEPTED (media\\\_B)

&#x20;   R-->>A: 200 ACCEPTED (media\\\_B)

&#x20;   A->>R: ACK

&#x20;   R->>B: ACK



&#x20;   Note over A,B: Direktni UDP video tok (A <-> B)



&#x20;   B->>R: BYE

&#x20;   R->>A: BYE

&#x20;   A-->>R: 200 OK

&#x20;   R-->>B: 200 OK

```



\### Mašina stanja — Pozivalac



```mermaid

stateDiagram-v2

&#x20;   \\\[\\\*] --> IDLE : Pokretanje / Registracija

&#x20;   IDLE --> CALLING : Slanje INVITE

&#x20;   CALLING --> RINGING : Primljen 180 RINGING

&#x20;   CALLING --> IDLE : Primljen 404 / 486 / 603 / Timeout

&#x20;   RINGING --> IN\\\_CALL : Primljen 200 ACCEPTED / Slanje ACK

&#x20;   RINGING --> IDLE : Primljen 603 REJECTED / Timeout

&#x20;   IN\\\_CALL --> TERMINATING : Slanje BYE

&#x20;   IN\\\_CALL --> IDLE : Primljen BYE / Slanje 200 OK



\&#x20;   TERMINATING --> TERMINATING : Istek T1 / Ponovno slanje BYE

&#x20;   TERMINATING --> IDLE : Primljen 200 OK (ili timeout)

```



\### Mašina stanja — Pozvani



```mermaid

stateDiagram-v2

&#x20;   \\\[\\\*] --> IDLE : Pokretanje / Registracija

&#x20;   IDLE --> INCOMING\\\_RINGING : Primljen INVITE / Slanje 180 RINGING

&#x20;   INCOMING\\\_RINGING --> IDLE : Korisnik odbija / Slanje 603 REJECTED

&#x20;   INCOMING\\\_RINGING --> WAIT\\\_ACK : Korisnik prihvata / Slanje 200 ACCEPTED



\&#x20;   WAIT\\\_ACK --> WAIT\\\_ACK : Istek T1 / Ponovno slanje 200 ACCEPTED

&#x20;   WAIT\\\_ACK --> IN\\\_CALL : Primljen ACK

&#x20;   WAIT\\\_ACK --> IDLE : Max Retries

&#x20;   IN\\\_CALL --> TERMINATING : Slanje BYE

&#x20;   IN\\\_CALL --> IDLE : Primljen BYE / Slanje 200 OK



\&#x20;   TERMINATING --> TERMINATING : Istek T1 / Ponovno slanje BYE

&#x20;   TERMINATING --> IDLE : Primljen 200 OK (ili timeout)

```



\*(Ako klijent primi novi `INVITE` dok nije u stanju `IDLE`, automatski odgovara sa `486 BUSY`).\*



\\---



\## Rukovanje greškama, duplikatima i prekidom konekcije



Pošto UDP ne garantuje isporuku, protokol uvodi aplikativni transakcijski sloj po uzoru na SIP RFC 3261:



1\. Ponovno slanje izgubljenih poruka:



&#x20;  \* Svaki pouzdani zahtjev (REGISTER, INVITE, BYE) kao i konačni odgovor na poziv (ACCEPTED, REJECTED) pokreće tajmer retransmisije.

&#x20;  \* Ako potvrda ne stigne prije isteka T1, pošiljalac ponovo šalje isti datagram i udvostručuje interval čekanja.

&#x20;  \* Nakon maksimalno 5 pokušaja, transakcija se proglašava neuspjelom, resursi se oslobađaju, a klijent prelazi u stanje IDLE.

2\. Detekcija duplikata:



&#x20;  \* Svaki čvor kešira zadnji poslani odgovor po ključu (call\\\_id, sequence, method) u trajanju od 15 sekundi.

&#x20;  \* Ako se izgubi odgovor pa pošiljalac ponovo pošalje isti zahtjev, prijemnik ne izvršava ponovo tranziciju stanja, već samo ponovo šalje keširani odgovor.

3\. Neispravne poruke:



&#x20;  \* Datagrami koji nisu validan UTF-8 JSON ili im nedostaju obavezna polja odbacuju se bez promjene stanja, po mogućnosti uz odgovor 400 BAD\\\_REQUEST.

4\. Otkaz registrara ili druge strane:



&#x20;  \* Pošto UDP nema trajnu konekciju, klijent obnavlja registraciju slanjem REGISTER svakih 30 sekundi. Ako registrar ne primi REGISTER 90 sekundi, briše korisnika iz tabele aktivnih korisnika.

&#x20;  \* Ako tokom poziva prestanu stizati video paketi duže od 10 sekundi i nema odgovora na signalizaciju, klijent lokalno prekida poziv i vraća se u IDLE.



\\---



\## 7\\. Poređenje sa SIP i RTP protokolima



|Karakteristika|Standardni SIP / RTP|Vlastiti protokol (v0.1)|Razlog pojednostavljenja|

|-|-|-|-|

|Transport signalizacije		<br />	|Najčešće UDP sa tajmerima T1 (500 ms) i T2 (4 s).	|UDP sa pojednostavljenim eksponencijalnim T1 tajmerom (max 5 pokušaja).|Zadržana je arhitektura bez stanja konekcije, ali uz kraće i jednostavnije tajmere prilagođene lokalnoj mreži.|

|Sintaksa poruka|Tekstualna, slična HTTP-u (zaglavlja + SDP tijelo).|Kompaktni JSON objekti u jednom UDP datagramu veličine do 1400 B.|Direktno parsiranje u Pythonu (json.loads) bez pisanja složenog parsera.|

|Pregovaranje medija|Odvojeni SDP protokol sa listom kodeka i formata.|Ugrađeni `media` objekat direktno u `INVITE` i `200 ACCEPTED`.|Fiksiran je jedan vlastiti kodek, pa nema potrebe za kompleksnim pregovaranjem.|

|Rutiranje|Višestruka `Via`, `Record-Route` i `Contact` zaglavlja za proxy lance.|Jedan centralni registrar i polje `reply\\\\\\\_address`.|Topologija ima tačno jedan server i dva klijenta u lokalnoj mreži.|

|Video prenos|RTP preko UDP-a sa CSRC/SSRC, ekstenzijama i RTCP kontrolnim kanalom.|Vlastito binarno zaglavlje od 20B preko UDP bez RTCP.|Fokus na fragmentaciju frame-ova u realnom vremenu uz minimalni overhead.|

