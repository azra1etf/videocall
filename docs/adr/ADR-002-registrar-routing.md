# ADR-002: Usmjeravanje signalizacije preko registrara

* **Status:** Prihvaćeno
* **Datum:** 2026-11-30
* **Kontekst:** Video poziv — uspostava poziva

## Kontekst i problem

Korisnik poziva sagovornika po korisničkom imenu, a ne po ručno unesenoj mrežnoj adresi. Potrebno je odabrati da li registrar samo vrati adresu pozvanog korisnika ili ostane posrednik u signalizaciji.

## Odluka

Registrar prosljeđuje signalizacijske poruke preko TCP veza klijenata.

Nakon `REGISTER` poruke registrar u memorijskom imeniku povezuje korisničko ime s prijavljenom adresom i aktivnom TCP vezom. Za poziv, registrar pronalazi aktivnu vezu pozvanog korisnika i preko nje prosljeđuje signalizacijske poruke, uključujući `INVITE`, odgovore na poziv, `ACK` i `BYE`.

Video ne prolazi kroz registrar. Nakon razmjene parametara medija, klijenti video pakete šalju direktno jedan drugome preko UDP-a.

## Životni ciklus registracije

- Klijent šalje `REGISTER` preko svoje TCP veze.
- Registrar provjerava korisničko ime i upisuje ga ili osvježava u memorijskom imeniku.
- Isto korisničko ime nije dostupno drugoj aktivnoj vezi.
- Ponovna registracija na istoj vezi može osvježiti prijavljenu adresu.
- Kada server otkrije zatvaranje TCP veze, uklanja korisnika vezanog za tu vezu iz imenika.

Postojeći kod implementira registraciju i uklanjanje registracije pri zatvaranju veze. Prosljeđivanje poruka poziva je odabrani model za PB-12 i implementira se zasebno.

## Posljedice

- Klijenti održavaju jednu poznatu TCP vezu prema registraru za signalizaciju.
- Registrar mora čuvati aktivnu vezu korisnika i stanje poziva potrebno za provjeru primaoca, zauzetosti i pripadnosti poruka pozivu.
- Kvar ili zatvaranje veze jednog učesnika mora osloboditi njegovo stanje registracije i stanje poziva povezano s tom vezom.
- Kontrolna ravan ostaje centralizovana, dok podatkovna ravan za video ostaje direktna između klijenata.
