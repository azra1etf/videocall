# ADR-001: Transport signalizacije

* **Status:** Prihvaćeno
* **Datum:** 2026-11-30
* **Kontekst:** Video poziv — signalizacijski protokol

## Kontekst i problem

Registrar i klijenti razmjenjuju signalizacijske poruke za registraciju i upravljanje pozivom. Signalizacijski kanal mora omogućiti razmjenu JSON poruka između dva klijenta i centralnog registrara unutar lokalne mreže.

Razmatrani su TCP i UDP. UDP bi zahtijevao da aplikacija samostalno rješava pouzdanu dostavu, redoslijed poruka, ponovna slanja i duplikate signalizacijskih poruka.

## Odluka

Za signalizaciju se koristi TCP.

Svaki klijent održava TCP vezu prema registraru. Signalizacijska poruka je UTF-8 JSON objekat završen znakom novog reda. Registrar koristi te veze za odgovor na registraciju i za planirano prosljeđivanje signalizacije između učesnika poziva.

UDP ostaje namijenjen isključivo direktnom prenosu video paketa između klijenata.

## Obrazloženje i posljedice

- TCP osigurava pouzdanu i uređenu dostavu bajtova, pa aplikacija ne implementira UDP retransmisije signalizacijskih poruka.
- TCP je jednostavniji za mali razvojni tim i odgovara postojećoj implementaciji registrara i klijenta.
- Pošto je TCP tok bajtova, aplikacija razgraničava poruke znakom novog reda i ograničava njihovu veličinu.
- Klijent i registrar održavaju trajnu vezu tokom registracije. Zatvaranje veze mora ukloniti registraciju i osloboditi stanje povezano s pozivom.
- Aplikacijske poruke, uključujući `ACK`, i dalje imaju semantičku ulogu u upravljanju pozivom. One nisu zamjena za TCP potvrde dostave.
- Aplikacija mora imati pravila za čekanje korisničkog odgovora, prekid veze i čišćenje stanja poziva. Konkretne vrijednosti vremenskih ograničenja nisu definisane ovom odlukom.
