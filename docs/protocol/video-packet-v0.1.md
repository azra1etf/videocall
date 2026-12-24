# Definicija UDP video paketa i fragmentacije (v0.2)

Ovaj dokument definiše binarni format i pravila direktnog UDP prenosa kodiranih
video frejmova (`codec.frame_format` izlaz) između dva klijenta. Video tok je
odvojen od TCP signalizacije i ne prolazi kroz registrar.

## Arhitektura UDP transportnog modula (`src/transport/`)

- `packet.py` — `VideoPacketHeader`, `DEFAULT_MAX_PAYLOAD = 1400`, `pack_packet()`, `unpack_packet()`, `PacketError`.
- `fragmenter.py` — `fragment_frame()` (dijeli kodirani frejm na pakete do 1400 B).
- `reassembler.py` — `FrameReassembler` (sastavlja fragmente, rješava duplikate, reordering, stare nepotpune frejmove i timeout/TTL).
- `udp.py` — `UdpVideoSender`, `UdpVideoReceiver`, `TransportConfig`, kontrolisana obrada `OSError` i sigurno zatvaranje socketa.

## Binarni format zaglavlja (20 bajtova)

Python `struct` format: **`!2sBBIHHIBBH`** (network byte order / big-endian).

| Polje | Veličina | Tip | Opis |
|---|---:|---|---|
| `magic` | 2 B | `2s` | Identifikator protokola (`b"VP"`). |
| `version` | 1 B | `B` | Verzija paketa (`1`). |
| `flags` | 1 B | `B` | Bit-zastavice (`0` za sada). |
| `frame_id` | 4 B | `I` | Monotoni ID frejma (0..2^32-1). |
| `fragment_id` | 2 B | `H` | Indeks fragmenta (`0 .. total_fragments - 1`). |
| `total_fragments` | 2 B | `H` | Ukupan broj fragmenata (`>= 1`). |
| `timestamp` | 4 B | `I` | Vremenska oznaka u ms (npr. od početka poziva). |
| `quality` | 1 B | `B` | Faktor kvaliteta (`1..100`, usklađeno sa `frame_format.py`). |
| `reserved` | 1 B | `B` | Poravnanje (`0`). |
| `payload_len` | 2 B | `H` | Dužina korisnog sadržaja (`1..1400`). |

Maksimalni UDP datagram: `20 + 1400 = 1420 B` (sigurno ispod standardnog Ethernet MTU 1500 B).

## Pravila fragmentacije i sastavljanja

1. **Podjela:** `total_fragments = ceil(len(encoded_frame) / max_payload)`. Prazan frejm se odbacuje.
2. **Duplikati:** Isti `(frame_id, fragment_id)` se ignoriše ili zamjenjuje (idempotentno; ne povećava brojač jedinstvenih fragmenata).
3. **Van redoslijeda (reordering):** Svaki fragment se upisuje na indeks `fragment_id` u baferu za `frame_id`.
4. **Nedostajući fragmenti / gubitak:** Nema retransmisije. Ako stigne noviji `frame_id` (ili istekne `ttl_ms`), stariji nepotpuni frejmovi se odbacuju. Dok nema novog kompletnog frejma, aplikacija zadržava posljednji uspješno sastavljeni frejm.
5. **Validacija:** Odbacuju se paketi kraći od 20 B, pogrešnog `magic`/`version`, `total_fragments == 0`, `fragment_id >= total_fragments`, `payload_len == 0`, `payload_len > max_payload` ili neslaganja `len(payload) != payload_len`.
