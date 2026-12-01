# Definicija UDP video paketa i fragmentacije (v0.1)

Ovaj dokument definiše planirani binarni format za direktni prenos kodiranih video frejmova između dva klijenta preko UDP-a. Video tok je odvojen od TCP signalizacije i ne prolazi kroz registrar.

## Struktura UDP paketa

Jedan aplikacijski video paket sastoji se od zaglavlja od 20 bajtova i korisnog sadržaja (`payload`) od najviše 1400 bajtova. Ukupna veličina jednog UDP datagrama je zato najviše 1420 bajtova.

```text
 0                   1                   2                   3
 0 1 2 3 4 5 6 7 8 9 0 1 2 3 4 5 6 7 8 9 0 1 2 3 4 5 6 7 8 9 0 1
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|          Magic (2B)           |  Ver (1B)     |  Flags (1B)   |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|                        Frame ID (4B)                          |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|       Fragment ID (2B)        |      Total Fragments (2B)     |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|                        Timestamp (4B)                         |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
| Quality (1B)  | Reserved (1B) |      Payload Length (2B)      |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|                                                               |
|                 Payload (najviše 1400 B)                     |
|                                                               |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
```

### Polja zaglavlja

Python `struct` format: **`!2sBBIHHIBBH`**

| Polje | Veličina | Tip (`struct`) | Opis |
|---|---:|---|---|
| `magic` | 2 B | `2s` | Magični bajtovi za identifikaciju protokola. |
| `version` | 1 B | `B` | Verzija formata paketa. |
| `flags` | 1 B | `B` | Rezervisano za bit-zastavice. |
| `frame_id` | 4 B | `I` | Redni broj video frejma. |
| `fragment_id` | 2 B | `H` | Indeks fragmenta unutar frejma. |
| `total_fragments` | 2 B | `H` | Ukupan broj fragmenata frejma. |
| `timestamp` | 4 B | `I` | Vrijeme kreiranja frejma u milisekundama od početka poziva. |
| `quality` | 1 B | `B` | Faktor kvaliteta korišten pri kodiranju frejma. |
| `reserved` | 1 B | `B` | Poravnanje zaglavlja na 20 bajtova. |
| `payload_len` | 2 B | `H` | Dužina korisnog sadržaja u bajtovima. |
| `payload` | 1–1400 B | `bytes` | Dio kodiranog frejma. |

## Fragmentacija na predajnoj strani

1. Kamera predaje frejm vlastitom kodeku, koji proizvodi niz bajtova `encoded_frame`.
2. Predajna strana dijeli taj niz na uzastopne dijelove od najviše 1400 bajtova.
3. Broj fragmenata je `ceil(dužina encoded_frame / 1400)`.
4. Svaki fragment dobija isto `frame_id`, `timestamp`, `quality` i `total_fragments`, a vlastito `fragment_id`.
5. Svaki fragment se šalje kao zaseban UDP datagram na IP adresu i port druge strane dogovorene signalizacijom.

## Sastavljanje na prijemnoj strani

1. Prijemnik provjerava minimalnu dužinu, `magic`, verziju i podudaranje stvarne dužine sadržaja s `payload_len`.
2. Fragmente čuva po `frame_id` i `fragment_id`.
3. Fragmenti pristigli izvan redoslijeda smještaju se na odgovarajuće indekse.
4. Duplikat istog `frame_id` i `fragment_id` zamjenjuje prethodno spremljeni fragment.
5. Kada su primljeni svi jedinstveni fragmenti od `0` do `total_fragments - 1`, oni se spajaju, dekodiraju i prikazuju.
6. Stariji nepotpuni frejmovi se odbacuju. Video paketi se ne šalju ponovo; dok nema potpunog novog frejma, prikazuje se posljednji uspješno dekodirani frejm.
