---
document_id: COR-PAY
package_version: commercial-2026-12-25-phase17-2
version: commercial-2026-12-25-phase17-2
language: ro
status: ACTIVE
publication_date: 2026-12-25
effective_date: 2026-12-25
public_route: /legal/ro/payment-billing-credit-policy
---

# Coresome — Politica de plată, facturare și credite de serviciu

Această politică face parte din Termeni și explică achiziția, evidența,
consumul, corectarea și inversarea creditelor USD. Oferta acceptată și
instantaneul de preț fix guvernează suma și resursele tranzacției.

## Resurse incluse pentru noile instanțe

Politica resurselor incluse se aplică noilor instanțe ofertate de la data și ora UTC afișate pentru politica de preț aplicabilă. Fiecare GPU închiriat include până la 8 vCPU, în funcție de capacitatea utilizabilă și rezervată a gazdei, și memorie RAM de sistem egală cu VRAM nominală, cu excepția cazului în care oferta indică un alt pachet pentru locația respectivă. Locația actuală cu RTX 4090 include 8 vCPU și 20 GiB RAM de sistem pentru fiecare GPU, cu 24 GB de VRAM pe fiecare GPU. Oferta acceptată arată alocarea exactă, iar instanțele existente își păstrează resursele. Coresome alocă SSD local criptat în funcție de capacitatea măsurată a gazdei, după scăderea rezervărilor, necesarului de infrastructură și a unei rezerve de minimum 20% din sistemul de fișiere. Cota acceptată se păstrează la Stop și Start. Metadatele de criptare și ale sistemului de fișiere reduc spațiul utilizabil din cotă. Se facturează numai calculul GPU după confirmarea stării READY și până la oprirea confirmată. Spațiul păstrat după Stop nu generează o taxă continuă și rămâne supus regulilor de păstrare și ștergere publicate. Ofertele anterioare și sumele deja înregistrate își păstrează termenii inițiali.


## 1. Natura creditelor

Clienții Coresome cumpără credite prepătite exprimate în USD pentru calcul și
stocare eligibile. Soldul plătit este o evidență internă de serviciu. Nu este
depozit bancar, cont de monedă electronică, produs de investiții, titlu de
valoare, sold purtător de dobândă sau instrument de plată cu scop general.
Coresome nu plătește dobândă și nu oferă o funcție generală de retragere în
numerar.

Creditele plătite sunt personale contului și nu pot fi transferate, tranzacționate,
revândute, cesionate sau schimbate între clienți, cu excepția unei succesiuni
legale valabile aprobate de Coresome și permisă de lege.

Soldurile plătite și promoționale sunt separate. Creditele plătite provin dintr-o
plată verificată sau dintr-o corecție documentată. Creditele promoționale provin
dintr-o invitație ori campanie aprobată și păstrează expirarea și restricțiile
campaniei. Acestea nu sunt bani plătiți de client și nu sunt rambursabile în
numerar doar pentru că rămân neutilizate.

## 2. Cumpărarea creditelor

Înainte de checkout, Coresome afișează suma solicitată în USD, moneda și suma
finală, subtotalul și taxa ori tratamentul fiscal, cursul USD/RON, data și
sursa, informațiile profilului de facturare, limitele de credit, metoda de plată
și versiunile pe care clientul le acceptă.

Profilurile din România plătesc în RON folosind referința oficială BNR USD/RON
din oferta imuabilă. Este un curs oficial folosit pentru conversia afișată, nu
un curs estimat al băncii emitente a cardului. Profilurile din afara României
plătesc direct în USD. Rezidența fiscală nu este dedusă din adresa IP sau din
limba browserului. Clientul furnizează informații fiscale exacte.

Oferta fixează suma, moneda, subtotalul, taxa, tratamentul fiscal, valoarea
finală și expirarea. Un curs ori tratament fiscal modificat ulterior nu schimbă
oferta acceptată. O ofertă expirată trebuie recalculată și revizuită.

Datele cardului sunt introduse numai pe pagina Revolut Hosted Checkout.
Coresome nu colectează și nu păstrează numărul cardului, codul de securitate
sau datele de autentificare Revolut. Revenirea pe site, mesajul de succes al
browserului sau deschiderea unui alt tab nu dovedesc plata și nu creează credit.

## 3. Verificarea plății și protecția împotriva dublării

Coresome adaugă credit numai după ce starea autoritativă a procesatorului,
verificată pe server, confirmă ordinul, moneda și suma exacte și evidențele au
fost reconciliate. Webhook-urile sunt autentificate, iar redirecționarea
clientului nu este sursă financiară.

Ordinele folosesc referințe unice și chei de idempotență. O rejucare, un webhook
repetat, reîncărcarea browserului sau o cerere retrimisă nu creează credite
duble. O plată corect finalizată creează un singur efect de credit, o singură
evidență de factură și, când este activată, o singură factură. Un răspuns ambiguu
este oprit pentru reconciliere și nu este tratat simultan ca eșec și succes.

## 4. Consum și ordinea aplicării (oferte anterioare)

Consumul se deduce conform evidenței de măsurare și prețului acceptat. Prețul
GPU include pachetul CPU și RAM și stocarea inclusă, astfel cum apare în ofertă.
Acestea nu se facturează suplimentar separat oră cu oră. Componentele curente
sunt:

| Componentă | Cât timp Instanța rulează | După Stop confirmat |
| --- | --- | --- |
| GPU | Tarif USD pentru secunde facturabile de GPU | Fără tarif GPU, CPU sau RAM |
| CPU și RAM | Incluse în pachetul GPU | Eliberate, fără tarif |
| SSD inclus | Inclus cât timp rezervarea GPU este activă | Alocarea inclusă nu se mai aplică |
| SSD suplimentar | Se facturează capacitatea peste alocarea inclusă, proporțional | Intră în capacitatea totală păstrată |
| Tot SSD-ul păstrat | Nu se mai adaugă un tarif separat pentru întreaga capacitate | Se facturează întreaga capacitate rezervată la tariful de stocare oprită |

Tariful de 0,03 USD/GiB pentru o lună documentată de 720 de ore se aplică numai
când apare în oferta acceptată și nu este o promisiune de preț permanent.
Stocarea se măsoară în bytes la evidență și se facturează pe capacitate
rezervată, nu doar pe bytes folosiți. Coresome nu supra-alocă stocarea peste
capacitatea calificată și marja infrastructurii.

Creditele promoționale active se aplică înaintea celor plătite când regulile
campaniei o permit, iar cele cu expirarea validă cea mai apropiată se consumă
primele. Creditul expirat sau revocat nu este disponibil. Corecțiile respectă
sursa inițială și nu transformă valoarea promoțională în credit plătit.

## 5. Facturare pe stări (oferte anterioare)

| Stare / eveniment | Facturare calcul și stocare de rulare | Stocare păstrată |
| --- | --- | --- |
| Cont, ofertă, plată respinsă | Niciuna | Niciuna |
| Pregătire înainte de `READY` | Niciuna | Numai un Spațiu preexistent, conform politicii |
| `READY` | Tarif GPU plus SSD suplimentar | Fără tarif separat de stocare oprită |
| `STOPPING` până la oprirea confirmată | Continuă numai până la confirmarea opririi | Începe tariful pentru întreg SSD la Stop confirmat |
| `STOPPED` cu stocare păstrată | Niciuna | Întreg SSD-ul rezervat la tariful acceptat |
| Pornire eșuată din `STOPPED` | Niciuna | Continuă numai stocarea; nu se deschide interval GPU |
| Pornire ajunsă la `READY` | Începe interval nou | Intervalul oprit se închide fără gol sau dublare |
| `RESTARTING` / tranziția de repornire a unei Instanțe active | Intervalul curent se închide la oprire confirmată; altul începe la `READY` | Se aplică stocarea în faza oprită confirmată |
| `TERMINATED` | Închise | Nu mai există tarif; Spațiul selectat este șters |

Instantaneiele vechi păstrează termenii de Stop și facturare acceptați și nu
sunt transformate silențios. Resursele pot fi facturate când aplicația este
inactivă, blocată în codul clientului sau așteaptă datele. Clientul trebuie să
folosească Stop când nu mai dorește calculul. Stop nu șterge stocarea.

## 6. Aritmetică și evidența ledgerului

Creditele folosesc aritmetică zecimală exactă sau unități întregi. Calculul
pornește de la intervale verificate și secunde GPU. Stocarea de rulare și cea
oprită au intervale separate. Consumul deschis este o estimare până la închidere;
închiderea este idempotentă și nu poate fi postată de două ori pentru același
interval.

Istoricul distinge achiziții, consum GPU și stocare, granturi promoționale,
consum promoțional, expirare, ajustări, rambursări, chargeback, corecții și
inversări. Originalul și corecția sunt corelate. Evidențele fiscale, de fraudă sau
de litigiu nu se șterg doar pentru că un cont se închide.

## 7. Protecția soldului și notificări

Înainte de pornire, Coresome verifică rezerva minimă configurată după consumul
deschis. Aceasta este o protecție operațională și nu garantează o durată de
funcționare. Pentru consum activ, Coresome poate notifica soldul scăzut, durata
estimată apropiată de un prag și epuizarea creditului. Un sold inactiv nu este
tratat drept consum.

Când creditul nu susține resursa, reconciliatorul poate cere un Stop controlat.
Stop-ul eliberează calculul numai după confirmare și păstrează Spațiul. Soldul
zero nu creează gratuit calcul și nu șterge singur fișierele. Ștergerea automată
pentru neplată nu este activată; orice proces viitor trebuie aprobat, comunicat
și să ofere un termen util de descărcare.

## 8. Facturi și taxe

Coresome folosește SmartBill și seria dedicată `CORE` când facturarea este
activă. Factura conține clientul, vânzătorul, ordinul, moneda, suma, tratamentul
fiscal și numărul cerut de politica aprobată. Coresome nu pretinde o înregistrare
fiscală pe care nu o deține.

În verificarea din 20 decembrie 2026, confirmată de proprietar la 24 decembrie
2026, ZECE LA GRILE S.R.L. nu era înregistrată pentru TVA standard în România.
Formularea facturii depinde totuși de profilul verificat și de politica fiscală
aprobată. Un client înregistrat în scopuri de TVA furnizează un identificator
valabil când validarea este necesară. Mențiunea de taxare inversă sau de lipsă
a taxei de destinație nu creează o înregistrare fiscală în străinătate.

Dacă factura sau PDF-ul întârzie, plata, factura și e-mailul au stări separate.
Clientul poate descărca originalul disponibil sau cere ajutor.

## 9. Plăți eșuate, anulări și dispute

O plată refuzată, anulată sau expirată nu adaugă credit. Dacă procesatorul
confirmă ulterior succesul pentru un ordin încă valid, Coresome reconciliază o
singură dată.

La un chargeback ori dispută autorizată, Coresome poate bloca sau debita creditul
corespondent pentru a preveni consumul suplimentar. O inversare confirmată creează
un debit proporțional, chiar dacă soldul devine negativ. Instanța afectată este
oprită când continuarea ar majora suma nerecuperată. Creditele plătite fără
legătură cu ordinul disputat nu sunt confiscate automat.

Coresome poate cere informații sigure despre ordin, dar nu număr complet de card,
cod de securitate, parolă sau cod unic.

## 10. Corecții financiare

Erorile verificate de măsurare, preț, taxă, conversie, dublare sau plată se
corectează transparent, păstrând înregistrarea inițială și motivul. Se restaurează
creditul de serviciu când clientul are dreptul la valoarea continuării sau când
politica permite; se face rambursare monetară când legea o cere sau un
reprezentant autorizat o aprobă. Corecția nu este compensație pentru orice
pierdere și nu se dublează cu o rambursare pentru același incident.

## 11. Modificări

Un preț sau o politică nouă se aplică ofertelor și ordinelor noi de la data
efectivă, dacă clientul nu acceptă expres o aplicare mai largă. Instantaneul
acceptat rămâne atașat ordinului. Legea fiscală, contabilă sau altă lege
imperativă se aplică de la data cerută și poate impune corectarea documentului.
