# Specifikacija video codeca i formata framea

Ovaj dokument definiše verziju 0.1 vlastitog JPEG-like video codeca. Codec kodira svaki RGB frame nezavisno; nema međufrejmsku predikciju, zajedničko stanje encodera i decodera niti zavisnost od mrežnog transporta.

Javni interfejs verzije 0.1 podržava isključivo RGB frame rezolucije 320 × 240.

## 1. Arhitektura video codeca

Codec proizvodi jedan samostalan niz `bytes` po ulaznom frameu. Taj niz je **kompresovani frame**. UDP fragmentacija može taj niz prenijeti, ali nije dio codeca niti mijenja njegov format.

```text
RGB uint8
  → validacija
  → RGB → YCbCr
  → 4:2:0 subsampling
  → blokovi 8 × 8
  → level shift -128
  → DCT
  → kvantizacija
  → zigzag i ravnanje blokova
  → VDCF serijalizacija i zlib
  → kompresovani frame: bytes

kompresovani frame: bytes
  → VDCF validacija i zlib
  → ravni zigzag koeficijenti
  → inverse zigzag i blokovi
  → dekvantizacija
  → IDCT
  → level shift +128
  → sastavljanje kanala
  → 4:2:0 upsampling
  → YCbCr → RGB uint8
```

`decode_frame` mora upotrijebiti `quality` iz zaglavlja primljenog framea. Ne smije zavisiti od prethodnog poziva `encode_frame`, prethodnih frameova niti vanjskog/globalnog quality stanja.

## 2. Odgovornosti modula

| Modul | Odgovornost |
|---|---|
| `colorspace.py` | BT.601 RGB ↔ YCbCr konverzija te 4:2:0 subsampling i upsampling. |
| `blocks.py` | Podjela 2D kanala u blokove 8 × 8 i njihovo sastavljanje redoslijedom po redovima. |
| `dct.py` | Čista 2D DCT-II i IDCT nad blokovima s ortogonalnom normalizacijom. Ne primjenjuje level shift. |
| `quantization.py` | Osnovne JPEG tabele, quality skaliranje, kvantizacija i dekvantizacija. |
| `zigzag.py` | Precizna zigzag permutacija unutar bloka te ravnanje/vraćanje redoslijeda blokova. |
| `frame_format.py` | VDCF zaglavlje, serijalizacija `int16` koeficijenata, zlib i validacija binarnog formata. |
| `jpeg_like.py` | Javni encoder/decoder, validacija javnih ulaza, level shift i povezivanje svih modula. |
| `metrics.py` | MSE i PSNR nad originalnim i rekonstruisanim slikama. |

## 3. Proces kodiranja

`encode_frame(rgb, quality=75) -> bytes` mora izvršiti sljedeće korake:

1. Validira da je `rgb` NumPy niz `uint8` oblika `(240, 320, 3)` i da je `quality` cijeli broj od 1 do 100.
2. Poziva `rgb_to_ycbcr(rgb)` i dobija pune Y, Cb i Cr kanale.
3. Poziva `subsample_420(y, cb, cr)`; Y ostaje pune rezolucije, a Cb i Cr postaju polovične rezolucije.
4. Za svaki kanal poziva `split_into_blocks`.
5. Prije DCT-a oduzima `128.0` od svakog elementa bloka.
6. Poziva `dct2` nad svim blokovima kanala.
7. Izračunava skaliranu kvantizacionu tabelu za Y odnosno chroma komponentu i kvantizuje DCT koeficijente.
8. Poziva `zigzag_scan`; rezultat je ravni niz blokova koji `frame_format.py` očekuje.
9. Poziva `pack_frame(y, cb, cr, quality)` i vraća njegov rezultat.

Kodiranje pojedinačnog framea nema bočne efekte na naredne frameove.

## 4. Proces dekodiranja

`decode_frame(data) -> np.ndarray` mora izvršiti sljedeće korake:

1. Poziva `unpack_frame(data)`. Modul validira VDCF zaglavlje i vraća zigzag nizove te `FrameMetadata`.
2. Iz metapodataka čita `quality` i izračunava iste skalirane kvantizacione tabele kao encoder.
3. Za svaki kanal poziva `inverse_zigzag` s normativnim brojem redova i kolona blokova.
4. Dekvantizuje blokove i poziva `idct2`.
5. Dodaje `128.0` svakom rekonstruisanom bloku.
6. Poziva `merge_blocks` za dimenzije svakog kanala.
7. Poziva `upsample_420(y, cb, cr)`.
8. Poziva `ycbcr_to_rgb(y, cb, cr)`; ono završno zaokružuje i ograničava RGB na `[0, 255]`, pa vraća `uint8` frame.

## 5. Interfejsi i formati podataka

### Javni interfejs

```python
from codec.jpeg_like import decode_frame, encode_frame

encoded = encode_frame(rgb, quality=75)
decoded = decode_frame(encoded)
```

| Funkcija | Ulaz | Izlaz |
|---|---|---|
| `encode_frame(rgb, quality=75)` | RGB `np.ndarray`, `(240, 320, 3)`, `uint8`; `quality: int` | `bytes` |
| `decode_frame(data)` | `bytes`, `bytearray` ili `memoryview` | RGB `np.ndarray`, `(240, 320, 3)`, `uint8` |

### Postojeći interfejsi

| Funkcija | Ulaz | Izlaz |
|---|---|---|
| `rgb_to_ycbcr(rgb)` | RGB `(H, W, 3)` | `y, cb, cr`, svaki `(H, W)`, `float32` za podržani RGB `uint8` ulaz |
| `ycbcr_to_rgb(y, cb, cr)` | tri jednaka 2D kanala | RGB `(H, W, 3)`, `uint8` |
| `subsample_420(y, cb, cr)` | puni, parni 2D kanali | `y`, `(H, W)`; `cb`, `cr`, `(H/2, W/2)` |
| `upsample_420(y, cb, cr)` | Y `(H, W)`, Cb/Cr `(H/2, W/2)` | tri kanala `(H, W)` |
| `split_into_blocks(channel)` | 2D kanal `(H, W)` | `(ceil(H/8), ceil(W/8), 8, 8)`; padding ruba po potrebi |
| `merge_blocks(blocks, height, width)` | blokovi propisanog oblika | 2D kanal `(height, width)` |
| `dct2(blocks)` / `idct2(coefficients)` | `(..., 8, 8)` | `float64`, istog oblika |
| `pack_frame(y, cb, cr, quality, *, compression_level=6)` | `int16` Y `(1200,64)`, Cb/Cr `(300,64)`, quality; opcionalni zlib nivo | `bytes` |
| `unpack_frame(data)` | bytes-like VDCF frame | `y, cb, cr, metadata` |
| `mse(original, reconstructed)` | nizovi istog nepraznog oblika | `float` |
| `psnr(...)`, `psnr_from_mse(...)` | slike odnosno MSE | `float` u dB ili `math.inf` |

### Normativni interfejsi za kvantizaciju

```python
scaled_quantization_table(component: str, quality: int) -> np.ndarray
quantize(coefficients: np.ndarray, table: np.ndarray) -> np.ndarray
dequantize(coefficients: np.ndarray, table: np.ndarray) -> np.ndarray
```

- `component` je isključivo `"Y"` ili `"C"`; `"C"` se koristi i za Cb i za Cr.
- `scaled_quantization_table` vraća tabelu oblika `(8, 8)` s pozitivnim cjelobrojnim vrijednostima u rasponu `[1, 255]`.
- `quantize` prima DCT koeficijente oblika `(..., 8, 8)` i tabelu `(8, 8)`, dijeli element-po-element, zaokružuje s `np.rint`, provjerava raspon i vraća `int16` istog oblika.
- `dequantize` prima `int16` koeficijente oblika `(..., 8, 8)` i vraća `float64` množenjem element-po-element s tabelom.

### Normativni interfejsi za zigzag

```python
zigzag_scan(blocks: np.ndarray) -> np.ndarray
inverse_zigzag(coefficients: np.ndarray, block_rows: int, block_cols: int) -> np.ndarray
```

- `zigzag_scan` prima blokove oblika `(R, C, 8, 8)` i vraća `int16` niz oblika `(R*C, 64)`.
- `inverse_zigzag` prima `int16` niz `(N, 64)`, zahtijeva `N == block_rows * block_cols`, i vraća `(block_rows, block_cols, 8, 8)`.
- Blokovi se ravnaju najprije po redu blokova, zatim po koloni blokova: `n = block_row * C + block_col`.
- Za verziju 0.1 vrijedi: Y koristi `R=30, C=40, N=1200`; Cb i Cr koriste `R=15, C=20, N=300`.

### Oblici kroz pipeline

| Faza | Y | Cb / Cr | Dtype |
|---|---|---|---|
| RGB ulaz | — | — | `(240,320,3)`, `uint8` |
| nakon YCbCr | `(240,320)` | `(240,320)` | `float32` |
| nakon 4:2:0 | `(240,320)` | `(120,160)` | `float32` |
| blokovi | `(30,40,8,8)` | `(15,20,8,8)` | float tokom codec obrade |
| DCT | isti oblik | isti oblik | `float64` |
| kvantizovano | isti oblik | isti oblik | `int16` |
| zigzag | `(1200,64)` | `(300,64)` | `int16` |

## 6. Numeričke konvencije

### Boje i chroma uzorkovanje

Konverzija koristi BT.601 puni 8-bitni raspon:

```text
Y  = 0.299 R + 0.587 G + 0.114 B
Cb = 128 + (B - Y) / 1.772
Cr = 128 + (R - Y) / 1.402
```

Cb i Cr su centrirani na 128. Subsampling 4:2:0 računa aritmetički prosjek svakog 2 × 2 chroma područja. Upsampling ponavlja svaki chroma uzorak po dva puta vertikalno i horizontalno. Završna RGB konverzija koristi zaokruživanje na najbliži cijeli broj i `clip` na `[0, 255]`.

### Blokovi, DCT i level shift

Blokovi su raspoređeni redom po redovima slike. Za blok na položaju `(r, c)` elementi `(i, j)` predstavljaju piksele kanala na `(8r+i, 8c+j)`. Za javnu rezoluciju nije potreban padding; opšta funkcija `split_into_blocks` ipak koristi ponavljanje rubnog piksela kada dimenzije nisu djeljive s 8.

`dct2` i `idct2` koriste DCT-II/IDCT s `norm="ortho"`. Oni ne mijenjaju nulti nivo piksela. Level shift je odgovornost isključivo `jpeg_like.py`:

```python
coefficients = dct2(blocks - 128.0)
blocks = idct2(coefficients) + 128.0
```

Numerička obrada prije završne RGB konverzije koristi floating-point tipove. Nema dodatnog level shifta unutar `dct2` ili `idct2`.

### Zigzag redoslijed

Za svaki 8 × 8 blok zigzag posjećuje koeficijente po rastućim anti-dijagonalama `s = row + column`, počevši od `(0, 0)`. Za parni `s` kolona opada, a red raste; za neparni `s` red opada, a kolona raste. Precizan indeksni niz `(row, column)` je:

```text
(0,0),
(0,1),(1,0),
(2,0),(1,1),(0,2),
(0,3),(1,2),(2,1),(3,0),
(4,0),(3,1),(2,2),(1,3),(0,4),
(0,5),(1,4),(2,3),(3,2),(4,1),(5,0),
(6,0),(5,1),(4,2),(3,3),(2,4),(1,5),(0,6),
(0,7),(1,6),(2,5),(3,4),(4,3),(5,2),(6,1),(7,0),
(7,1),(6,2),(5,3),(4,4),(3,5),(2,6),(1,7),
(2,7),(3,6),(4,5),(5,4),(6,3),(7,2),
(7,3),(6,4),(5,5),(4,6),(3,7),
(4,7),(5,6),(6,5),(7,4),
(7,5),(6,6),(5,7),
(6,7),(7,6),
(7,7)
```

`inverse_zigzag` primjenjuje strogo inverznu permutaciju. Zato su encoder i decoder kompatibilni i ako su implementirani nezavisno.

## 7. Kvantizacija i faktor kvaliteta

Osnovne tabele su preporučene JPEG tabele iz ITU-T Recommendation T.81, Annex K, Table K.1 (luminancija) i Table K.2 (chrominancija):

```text
Y = [[16,11,10,16,24,40,51,61],
     [12,12,14,19,26,58,60,55],
     [14,13,16,24,40,57,69,56],
     [14,17,22,29,51,87,80,62],
     [18,22,37,56,68,109,103,77],
     [24,35,55,64,81,104,113,92],
     [49,64,78,87,103,121,120,101],
     [72,92,95,98,112,100,103,99]]

C = [[17,18,24,47,99,99,99,99],
     [18,21,26,66,99,99,99,99],
     [24,26,56,99,99,99,99,99],
     [47,66,99,99,99,99,99,99],
     [99,99,99,99,99,99,99,99],
     [99,99,99,99,99,99,99,99],
     [99,99,99,99,99,99,99,99],
     [99,99,99,99,99,99,99,99]]
```

`quality` je cijeli broj od 1 do 100; podrazumijevana vrijednost je 75. Skaliranje je:

```text
ako je Q < 50: S = 5000 / Q
inače:          S = 200 - 2Q

T_scaled = floor((T * S + 50) / 100)
T_scaled = clip(T_scaled, 1, 255)
```

Encoder kvantizuje kao `np.rint(coefficients / T_scaled)`. Prije konverzije u `int16` mora odbiti vrijednosti izvan `[-32768, 32767]`; ne smije ih prelivati ili tiho mijenjati. Decoder dekvantizuje množenjem s istom tabelom dobijenom iz quality vrijednosti zapisanog u zaglavlju.

## 8. Binarni format framea

VDCF format je format kompresovanog framea. Nije UDP paket iz `docs/protocol/video-packet-v0.1.md`: transport po potrebi fragmentira već formirani VDCF niz bajtova.

### Zaglavlje

Python `struct` format je `!4sBHHB`, gdje `!` označava mrežni (big-endian) byte order.

| Polje | Offset | Veličina | Vrijednost / značenje |
|---|---:|---:|---|
| magic | 0 | 4 B | ASCII `VDCF` |
| version | 4 | 1 B | `1` |
| width | 5 | 2 B | `320` |
| height | 7 | 2 B | `240` |
| quality | 9 | 1 B | cijeli broj `[1,100]` |

Zaglavlje je tačno 10 bajtova. Nakon njega slijedi jedan zlib-kompresovani payload.

### Nekompresovani payload

Payload je slijed tri kontinualna niza bez dodatnih separatora:

1. Y zigzag koeficijenti, `(1200,64)`, 153600 B;
2. Cb zigzag koeficijenti, `(300,64)`, 38400 B;
3. Cr zigzag koeficijenti, `(300,64)`, 38400 B.

Svaki element je signed big-endian `int16` (`np.dtype(">i2")`). Ukupna veličina nekompresovanog payload-a je 230400 B. Unutar svakog kanala red `n` odgovara bloku `n = block_row * broj_kolona_blokova + block_col`; kolone `0..63` slijede normativni zigzag niz iz odjeljka 6.

`pack_frame` serijalizuje Y, zatim Cb, zatim Cr i kompresuje cjelinu jednim zlib tokom. `unpack_frame` radi obrnuto te vraća tri `int16` niza istih oblika i `FrameMetadata(width, height, quality, version)`.

## 9. Validacija i obrada grešaka

Javni `jpeg_like.py` validira RGB ulaz prije obrade: ulaz mora biti `np.ndarray`, `dtype=np.uint8`, oblika `(240,320,3)`, a `quality` mora biti `int` (ne `bool`) u `[1,100]`. Nepodržena rezolucija, oblik ili dtype odbijaju se prije poziva internih modula.

Interni moduli validiraju svoj neposredni ugovor: blokovi moraju završavati s `(8,8)`; zigzag niz mora imati 64 koeficijenta po bloku; kvantizaciona tabela mora biti `(8,8)` i pozitivna; kvantizovani rezultat mora stati u `int16`.

`frame_format.py` koristi `TypeError` za pogrešan javni Python tip gdje je to navedeno (`data` koji nije bytes-like, kanal koji nije `np.ndarray`, quality pogrešnog tipa). Za neispravan dtype, oblik ili vrijednost koristi `ValueError`. Neispravan ili oštećen VDCF frame prijavljuje `FrameFormatError`, podklasu `ValueError`.

Decoder mora odbiti najmanje sljedeće slučajeve:

- pogrešan magic, verziju, širinu, visinu ili quality u zaglavlju;
- prekratak frame;
- nepotpun, neispravan ili prevelik zlib tok;
- dekompresovani payload čija veličina nije tačno 230400 B;
- kanale pogrešnog oblika ili dtype-a prije serijalizacije.

`unpack_frame` ograničava dekompresovani sadržaj na očekivanu veličinu i provjerava završetak zlib toka. Tako se neispravan sadržaj ne prosljeđuje inverse zigzag i numeričkom decoderu.
