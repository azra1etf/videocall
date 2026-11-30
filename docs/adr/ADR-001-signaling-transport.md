\# ADR-001: Transport signalizacije



\* \*\*Status:\*\* Prihvaćeno

\* \*\*Datum:\*\* 2026-11-30

\* \*\*Kontekst:\*\* Projekat 2 – Video poziv (Signalizacijski protokol)



\## Kontekst i problem



Sistem se sastoji od centralnog registrara i dva klijenta koji razmjenjuju kontrolne poruke (`REGISTER`, `INVITE`, `RINGING`, `ACCEPTED`, `ACK`, `BYE` i odgovore o greškama). Potrebno je odabrati transportni protokol (UDP ili TCP) za signalizacijski kanal.



\## UDP vs TCP



1\. UDP: Bespojni protokol orijentisan na datagrame, identičan standardnom SIP pristupu, gdje jedan datagram prirodno predstavlja jednu kompletnu signalizacijsku poruku.

2\. TCP: Pruža pouzdanu isporuku na nivou OS-a, ali zahtijeva uspostavu i održavanje trajnih konekcija (handshake), troši resurse po otvorenom socket-u na registraru i zahtijeva ručno uokvirivanje poruka jer je protokol toka.



\## Odluka



Za signalizacijski kanal biramo UDP uz implementaciju aplikativnog mehanizma pouzdanosti.



\## Obrazloženje i posljedice



\* Framing: Jedan UDP datagram odgovara tačno jednoj JSON poruci, čime se izbjegava problem spajanja paketa u TCP toku.

\* Jedinstven mrežni model:I signalizacija i video prenos koriste UDP sockete, što pojednostavljuje mrežnu arhitekturu i rad bez održavanja otvorenih TCP sesija na registraru.

\* Usklađenost sa SIP standardom:Projekat je rađen po uzoru na SIP, koji primarno koristi UDP zbog niske latencije i jednostavnog skaliranja.

\* Problem UDP:Pošto UDP može izgubiti ili duplirati datagram, u aplikativnom sloju se implementira eksponencijalna retransmisija i obrada dupliranih poruka.





