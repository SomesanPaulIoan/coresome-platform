---
document_id: COR-STOR
package_version: commercial-2026-12-25-phase17-2
version: commercial-2026-12-25-phase17-2
language: ro
status: ACTIVE
publication_date: 2026-12-25
effective_date: 2026-12-25
public_route: /legal/ro/storage-retention-deletion-policy
---

# Coresome — Politica de stocare, păstrare și ștergere a datelor

## Resurse incluse pentru noile instanțe

Politica resurselor incluse se aplică noilor instanțe ofertate de la data și ora UTC afișate pentru politica de preț aplicabilă. Fiecare GPU închiriat include până la 8 vCPU, în funcție de capacitatea utilizabilă și rezervată a gazdei, și memorie RAM de sistem egală cu VRAM nominală, cu excepția cazului în care oferta indică un alt pachet pentru locația respectivă. Locația actuală cu RTX 4090 include 8 vCPU și 20 GiB RAM de sistem pentru fiecare GPU, cu 24 GB de VRAM pe fiecare GPU. Oferta acceptată arată alocarea exactă, iar instanțele existente își păstrează resursele. Coresome alocă SSD local criptat în funcție de capacitatea măsurată a gazdei, după scăderea rezervărilor, necesarului de infrastructură și a unei rezerve de minimum 20% din sistemul de fișiere. Cota acceptată se păstrează la Stop și Start. Metadatele de criptare și ale sistemului de fișiere reduc spațiul utilizabil din cotă. Se facturează numai calculul GPU după confirmarea stării READY și până la oprirea confirmată. Spațiul păstrat după Stop nu generează o taxă continuă și rămâne supus regulilor de păstrare și ștergere publicate. Ofertele anterioare și sumele deja înregistrate își păstrează termenii inițiali.


## 1. Regula de bază

Calculul și stocarea persistentă au cicluri separate. **Stop eliberează calculul,
dar păstrează stocarea; Terminare încheie Instanța și șterge Spațiul de lucru.**
Tariful pentru stocarea păstrată depinde de oferta acceptată. Fișierele nu se șterg automat
doar pentru că calculul este oprit ori creditul ajunge la zero.

## 2. Stocarea în timpul calculului

Zona persistentă modificabilă de client este Spațiul local criptat montat la
`/workspace`, cu o cotă maximă configurabilă. Rădăcina containerului, `/root`,
`/etc` și fișierele imaginii sunt read-only. Cache-urile temporare limitate nu
sunt stocare durabilă.

Programatorul rezervă împreună GPU, CPU, memoria și stocarea. Oferta
acceptată arată capacitatea exactă, iar instanța păstrează cota alocată
pe tot parcursul ciclului de viață.

Cache-ul durabil al modelelor și framework-urilor alese de client aparține
`/workspace` și se deduce din cotă. Cache-ul comun de modele este un activ
read-only controlat prin manifest al infrastructurii, nu un loc pentru modele
private sau credențiale.

## 3. Stop normal și acces la fișiere

La Stop-ul de tip stocare confirmat, Coresome oprește aplicația și containerul
Instanței, închide intervalul de calcul, eliberează numai GPU, CPU, memoria și
portul respectivei Instanțe, demontează Spațiul fără a șterge imaginea ori cheia
iar facturarea, dacă se aplică, urmează oferta acceptată.

Spațiul rămâne pe gazda inițială și nu trece la alt client. File Manager,
descărcarea și accesul aprobat fără GPU pot folosi un container limitat creat
numai pentru grant, fără GPU, rută generală Internet, shell sau comandă arbitrară.

Închiderea tabului, deconectarea ori pierderea browserului nu înlocuiesc Stop.
Clientul verifică starea `STOPPED` când nu mai dorește calcul facturat.

## 4. Pornire și repornire

Pornirea din `STOPPED` cere GPU calificate compatibile și CPU/RAM suficiente pe
gazda originală. Se reverifică imaginea, driverul, topologia, resursele și
calificarea. O pornire eșuată nu deschide un interval de calcul facturabil,
iar Spațiul rămâne păstrat. La `READY` începe un nou interval de calcul.

Repornirea unei Instanțe active închide calculul la oprirea confirmată și începe
alt interval numai la revenirea la `READY`. Spațiul se păstrează. Repornirea nu
aplică silențios alt preț și nu mută Spațiul.

Regimurile vechi păstrează termenii acceptați și nu sunt transformate silențios.

## 5. Fișiere temporare

Fișierele din `/tmp`, cache-urile nelimitate și memoria aplicației nu sunt
stocare durabilă și pot dispărea la repornire sau defect. Descărcările, ZIP-urile,
bucățile de transfer și identificatorii de reluare expiră. Fișierele sunt sub
cotă cât există. Clientul păstrează independent datele importante.

## 6. Terminare definitivă

Terminarea cere confirmarea expresă a pierderii datelor. Coresome oprește accesul
și calculul Instanței alese, elimină numai containerul și rețeaua ei, închide
volumul criptat, distruge cheia de 64 bytes, elimină imaginea criptată și
directorul exact, eliberează stocarea și reia mineritul numai pe GPU aflate încă
în granița acelei Instanțe. Nu afectează alt client, altă Instanță ori mineritul
unui GPU nealocat.

Dacă gazda este indisponibilă ori confirmarea este incertă, resursa rămâne
rezervată până la reconcilierea agentului sau procedura aprobată. Nu se refolosește
stocarea incertă.

## 7. Închiderea contului și inactivitatea

Instanțele pot fi oprite ori terminate din cont. Pentru închiderea contului,
clientul scrie de pe e-mailul înregistrat la `support@coresome.eu`. Implementarea
curentă are stări de aprobare și suspendare, dar nu oferă încă un flux automat
de închidere a contului. Coresome implementează și validează fluxul înainte ca
această politică să fie publicată ca efectivă pentru conturile consumatorilor.

Înainte de închidere, clientul descarcă datele, evidențele și verifică o copie
independentă și termină Instanțele dorite. O cerere de suport nu este considerată
singură confirmare pentru ștergerea unui Spațiu activ. După închidere, Spațiile
selectate urmează calea de Terminare, iar accesul este dezactivat. Facturile,
contabilitatea, corecțiile, securitatea și apărarea drepturilor rămân pentru
perioada legală. Creditul plătit neutilizat nu este confiscat automat.

Coresome nu afirmă o regulă automată de închidere pentru inactivitate. Orice
regulă viitoare trebuie comunicată, să ofere o cale utilă de recuperare și să
respecte legea.

## 8. Credit insuficient sau epuizat

Când creditul disponibil nu susține calculul, Coresome poate cere Stop-ul
controlat și notifică clientul. Stop-ul confirmat păstrează Spațiul și trece la
stocare păstrată conform ofertei acceptate.

Ștergerea automată pentru neplată **nu este activă în prezent**. Coresome nu
afirmă că un Spațiu oprit este șters după șapte zile. Un proces viitor necesită
un termen aprobat, notificări clare în e-mail și panou, o fereastră de descărcare
fără GPU, protecție pentru consumatori și o procedură de operator auditată.

## 9. Copii de infrastructură și copiile clientului

Copiile criptate Coresome protejează baze, configurații și dovezi de recuperare
ale platformei. Nu sunt concepute ca backup arbitrar al Spațiilor și nu garantează
recuperarea unei date șterse, a unui checkpoint ori model. Clientul păstrează și
testează copii independente în afara Coresome.

O copie a clientului făcută pe aceeași gazdă nu este independentă și dispare cu
Spațiul. Termenul copiilor și fereastra de restaurare trebuie documentate din
comportamentul măsurat înainte de publicare. O copie eșuată nu suprascrie ultima
copie bună. Cheile și artefactele decriptate nu intră în Git ori VPS-ul public.

## 10. Rețineri legale

Evidențele pot rămâne pentru perioada contabilă/fiscală, investigarea unui
incident, fraudă, disputa procesatorului, ordonarea instanței/autorității și
apărarea drepturilor. Perioada contabilă estimată este de cel puțin 10 ani de la
închiderea exercițiului financiar, supusă confirmării contabilului și
consilierului.

O reținere judiciară se aplică numai evidenței și perioadei identificate și se
revizuiește. Ea nu justifică păstrarea nelimitată a altor date ori a întregului
Spațiu. La încetare, evidențele se șterg ori se anonimizează fără alt temei legal.

## 11. Jurnale de securitate

Coresome păstrează dovezi limitate de autentificare, autorizare, ciclu de viață,
agent, plată, suport și administrare. Nu păstrează parole, chei private, date
complete de card, secrete de sesiune ori conținutul fișierelor. Jurnalele ajută
la dovada proprietății, închiderea sigură a intervalelor, fraudă și incident.

Nu există încă un termen automat final pentru fiecare clasă de jurnal. Înainte de
publicare trebuie aprobat un program cu termene fixe ori criterii documentate,
aplicată ștergerea/anonimizarea și păstrate doar reținerile legale.

## 12. Ștergerea și limitele sanitizării hardware

Distrugerea cheii LUKS2 per Instanță face imaginea inutilizabilă prin calea
suportată și apoi imaginea/directorul exact sunt eliminate. Aceasta este ștergere
logică, nu dovada suprascrierii fizice a fiecărui bloc SSD.

Memoria GPU, cache-ul și starea dispozitivului nu sunt considerate sanitizate
doar pentru că procesul ori containerul s-a oprit sau un scan cu marker a eșuat.
Workload-urile care cer ștergere hardware verificată rămân interzise până când
NVIDIA aprobă procedura, ea este validată pe hardware canary și evaluată
independent. Gazdele de producție nu sunt resetate pentru experimente.

## 13. Listă pentru client

Înainte de Terminare ori închidere: exportați codul, datele, modelele,
checkpointurile și rezultatele; verificați o restaurare independentă; opriți ori
terminați Instanțele; verificați condițiile de stocare din oferta acceptată;
verificați consumul, ordinele și facturile; și protejați e-mailul înregistrat
pentru notificările de facturare și ștergere.
