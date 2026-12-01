\# Definicija UDP video paketa i fragmentacije (v0.1)



Ovaj dokument definiše binarni format paketa za direktni prenos kodiranih video frame-ova između dva klijenta preko UDP protokola.



\\---



\## Struktura UDP paketa



Ukupna veličina jednog UDP datagrama ograničena je na najviše 1420 bajtova, kako bi se izbjegla IP fragmentacija na standardnom Ethernet MTU od 1500 bajtova.



```

&#x20;0                   1                   2                   3

&#x20;0 1 2 3 4 5 6 7 8 9 0 1 2 3 4 5 6 7 8 9 0 1 2 3 4 5 6 7 8 9 0 1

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

|                 Payload (do 1400 bajtova)                     |

|                                                               |

+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+

```



\### Opis polja zaglavlja (ukupno 20 bajtova, Big-Endian / Network Byte Order)



Python `struct` format string: \*\*`!2sBB I HH I BBH`\*\*



|Polje|Veličina|Tip (`struct`)|Opis|

|-|-|-|-|

|`magic`|2 B|`2s`|Magični bajtovi za identifikaciju protokola.|

|`version`|1 B|`B`|Verzija formata paketa.|

|`flags`|1 B|`B`|Rezervisano za bit-zastavice.|

|`frame\\\_id`|4 B|`I`|Redni broj video frame-a.|

|`fragment\\\_id`|2 B|`H`|Indeks trenutnog fragmenta unutar frame-a.|

|`total\\\_fragments`|2 B|`H`|Ukupan broj fragmenata na koje je trenutni frame podjeljen.|

|`timestamp`|4 B|`I`|Vremenska oznaka kreiranja frame-a u milisekundama od početka poziva.|

|`quality`|1 B|`B`|Faktor kvaliteta kodeka korišten za kodiranje tog frame-a.|

|`reserved`|1 B|`B`|Poravnanje zaglavlja na 20 bajtova.|

|`payload\\\_len`|2 B|`H`|Dužina korisnog sadržaja u bajtovima.|

|`payload`|1–1400 B|`bytes`|Dio bajt-niza komprimovanog frame-a.|



\\---



\## Pravila fragmentacije (Predajna strana)



1\. Kamera hvata frame i vlastiti kodek ga kodira u niz bajtova `encoded\\\_frame`.

2\. Definiše se maksimalna veličina korisnog tereta od 1400 bajta.

3\. Računa se ukupan broj fragmenata:

$$\\\\text{total\\\_fragments} = \\\\lceil L / 1400 \\\\rceil$$

4\. `encoded\\\_frame` se dijeli na uzastopne odsječke od po 1400 bajtova.

5\. Za svaki odsječak $i \\\\in \\\[0, \\\\text{total\\\_fragments} - 1]$ pakuje se 20-bajtno zaglavlje sa istim `frame\\\_id`, `timestamp` i `quality`, te šalje kao zaseban UDP datagram na IP i port iz `media` objekta druge strane.



\\---



\## 3\\. Pravila sastavljanja frame-a (Prijemna strana)



1\. Validacija: Svaki primljeni datagram se provjerava (dužina >= 20 bajtova, `magic == b"VP"`, `version == 1`, `len(payload) == payload\\\_len`). Neispravni paketi se odbacuju.

2\. Baferovanje po `frame\\\_id`: Prijemnik održava strukturu za sastavljanje aktivnih frame-ova, gdje se fragmenti spremaju po ključu `fragment\\\_id`.

3\. Vanredni redoslijed i duplikati:



&#x20;  \* Ako fragmenti stignu izvan redoslijeda, smještaju se na svoje tačne indekse.

&#x20;  \* Ako stigne duplikat istog `frame\\\_id` i `fragment\\\_id`, prepisuje postojeći unos.

4\. Kompletiranje frame-a:



&#x20;  \* Kada broj primljenih jedinstvenih fragmenata za `frame\\\_id` postane jednak `total\\\_fragments`, fragmenti se spajaju, prosljeđuju dekoderu i prikazuju u prozoru.

&#x20;  \* Svi stariji nepotpuni frame-ovi sa `id < frame\\\_id` odmah se brišu iz bafera.

5\. Gubitak paketa i zastarjeli frame-ovi:



&#x20;  \* Nema ponovnog slanja izgubljenih video paketa.

&#x20;  \* Ako frame ne bude kompletiran dok ne stigne noviji kompletan frame ili dok ne istekne kratak prozor čekanja, nepotpuni frame se odbacuje, a na ekranu ostaje posljednji uspješno dekodirani frame.





