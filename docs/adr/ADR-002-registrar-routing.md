\# ADR-002: Način prosljeđivanja poziva preko registrara



\* \*\*Status:\*\* Prihvaćeno

\* \*\*Datum:\*\* 2026-11-30

\* \*\*Kontekst:\*\* Projekat 2 – Video poziv (Arhitektura registrara)



\## Kontekst i problem



Klijenti se prijavljuju na registrar koji pamti mapiranje `korisničko\\\\\\\_ime -> (IP, port)`. Kada Klijent A želi pozvati Klijenta B po imenu, postoje dva obrasca kako registrar može omogućiti uspostavu poziva:



1\. Redirect model: Klijent A pita registrar za adresu Klijenta B, registrar vraća IP i port Klijenta B, nakon čega Klijent A šalje `INVITE`, `ACK` i `BYE` direktno Klijentu B.

2\. Proxy model: Sve signalizacijske poruke idu preko registrara koji ih prosljeđuje drugoj strani.



\## Odluka



Registrar će koristit Proxy model.



\## Obrazloženje i posljedice



\* Jedan signalizacijski UDP socket po klijentu: Svaki klijent komunicira samo sa poznatom IP adresom i portom registrara za svu signalizaciju, što pojednostavljuje rukovanje dolaznim porukama i filtriranje nepoznatih izvora.

\* Centralizovano praćenje stanja: Registrar ima uvid u aktivne pozive i može odbiti pozive prema zauzetom korisniku ili očistiti sesiju ako klijent prestane slati `REGISTER` poruke.

\* Jasna razdvojenost kontrolne i podatkovne ravni: Registrar posreduje isključivo u signalizaciji, dok se UDP video paketi i dalje šalju direktno između Klijenta A i Klijenta B na adrese razmijenjene u `media` objektu.

\* Problem Proxy modela: Registrar mora pamtiti aktivne transakcije i prosljeđivati retransmisije dok se ne završi razmjena poruka.





