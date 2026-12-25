---
document_id: COR-AVAIL
package_version: commercial-2026-12-25
version: commercial-2026-12-25
language: ro
status: ACTIVE
publication_date: 2026-12-25
effective_date: 2026-12-25
public_route: /legal/ro/service-availability-support-policy
---

# Coresome — Politica de disponibilitate și asistență

## 1. Obiective și caracter contractual

Coresome urmărește operarea fiabilă, sigură și transparentă a site-ului, panoului,
programatorului, căii administrative private și infrastructurii GPU calificate.
Acestea sunt obiective de serviciu. Ele nu creează o garanție numerică de
disponibilitate, răspuns ori recuperare.

Nu se oferă un angajament de tip `99,99%` sau `99,9%` decât printr-un acord scris
separat, aprobat, care definește domeniul, calculul, excepțiile, compensația și
procedura. Coresome nu promovează în prezent un astfel de angajament.
Capacitatea publicată este o ofertă, nu o promisiune de disponibilitate continuă.

Nu se garantează asistență umană 24/7. Automatizările și monitorizarea pot
funcționa și în afara orelor de personal, dar răspunsul uman imediat nu este
garantat. Intervenția de urgență poate fi necesară în orice moment.

## 2. Domeniul disponibilității

Disponibilitatea depinde de serviciul acceptat: gazdă, model și număr GPU,
topologie, driver, imagine, CPU, RAM, stocare și calificare de rețea. Numărul de
GPU compatibile nu garantează implementarea fără memoria, stocarea, NUMA și
șablonul cerute.

Repornirea este disponibilă numai pe resurse compatibile pe gazda inițială.
Coresome nu promite migrare între gazde, capacitate necalificată ori memorie GPU
agregată pentru un workload care cere un singur spațiu de adrese.

Aplicația clientului, serverul unui model, Internetul, registrele de pachete,
descărcarea modelului și API-urile terților nu sunt sub controlul direct al
Coresome. Politica de rețea poate limita deliberat un protocol ori destinație.

## 3. Mentenanță planificată

Coresome poate programa lucrări la gazde, stocare, rețea, planul de control,
securitate, drivere, imagini de rulare și capacitate. Când este posibil,
notificarea include capabilitatea afectată și fereastra. Clientul păstrează lucrările
importante și copii independente.

Mentenanța nu autorizează actualizarea silențioasă a driverelor, nucleului,
Docker, NVIDIA Container Toolkit, imaginilor de minerit ori imaginilor clientului
în timpul unei operații obișnuite de ciclu de viață. Versiunile validate rămân
fixe și revizuite. Operațiile obișnuite păstrează containerele de minerit fără
legătură și setările de putere, în afara unei lucrări aprobate care cere scuze
temporare.

## 4. Întreruperi neplanificate și defecte hardware

Un incident poate afecta un GPU, o gazdă, stocarea, rețeaua, planul de control
ori furnizorul. Coresome poate izola dispozitivul, opri alocarea nouă, opri
Instanța afectată, păstra granița resursei incerte și reconcilia curățarea înainte
de reutilizare.

Pentru un defect de calcul, starea autoritativă a planului de control și a
facturării arată dacă intervalul a fost furnizat. Un GPU nu este declarat curat sau
sănătos doar pentru că serviciul este activ. Repornirea se oferă numai după
verificările necesare.

Defectele repetate de Xid, memorie, putere, temperatură, PCIe, stocare ori
stabilitate pot duce la carantină. GPU-ul revine după calificarea măsurată. Un
scan de metrice ori experiencia de resetare/marker nu dovedește sanitizare
hardware.

## 5. Comunicarea incidentelor

La un incident material confirmat, Coresome comunică proporțional prin pagina de
stare, panou ori e-mail: capabilitatea afectată, impactul observat, acțiunea și
următoarea actualizare cunoscută. Nu se fac afirmații tehnice speculative,
estimări neconfirmate și nu se divulgă secrete.

Nu se garantează o notificare individuală pentru fiecare eveniment mic. Clientul
raportează problema suspectă, deoarece Coresome poate să nu știe că workload-ul
său este afectat. În securitate, detaliul poate fi limitat pentru a proteja dovezi
și a reduce pericolul.

## 6. Asistență

Adresele oficiale sunt:

- `support@coresome.eu` — cont, implementare, GPU, SSH, browser, aplicații,
  stocare și raportare de securitate;
- `billing@coresome.eu` — plăți, credite, facturi, rambursări, dispute și sold;
- `contact@coresome.eu` — întrebări generale și comerciale.

Clientul autentificat poate folosi și asistența din panou, când există. Coresome
nu garantează un termen de răspuns. Prioritatea rezonabilă ține cont de
securitate, impact asupra datelor/serviciului, prejudiciu financiar continuu și
informațiile disponibile.

Asistența poate cere e-mailul contului, identificatorul sigur al Instanței sau
ordinului, momentul UTC, starea exactă, mesajul sigur, configurația și pașii
încercați. Nu se trimit parole, cookie-uri de sesiune, chei SSH private, tokenuri,
număr complet de card, cod de securitate ori datele altor persoane.

## 7. Diagnosticare

Clientul folosește mai întâi ghidurile publicate și separă: pregătirea anterioară
`READY`; implementarea eșuată, nefacturată pentru calcul; `READY` cu eroare de
aplicație; `STOPPING`, `STOPPED` ori pornire eșuată cu stocare; `TERMINATED`; și
pagina, calea autentificată, gateway-ul ori gazda indisponibilă.

Clientul răspunde de cod, Python/CUDA, modele, date, licențe, client SSH, rețeaua
proprie, firewall și copii. Coresome răspunde de gazdă, programator, container,
stocare, rețeaua platformei și controlul accesului. Un diagnostic care arată o
cauză a clientului nu elimină o datorie separată a Coresome.

## 8. Restabilire

Coresome poate reporni același container, recrea numai containerul afectat cu
Spațiul păstrat ori aloca o resursă calificată compatibilă, conform serviciului
acceptat. Nu va termina Instanța pentru o actualizare obișnuită când o repornire
suportată poate păstra Spațiul și cerințele.

O acțiune care poate cauza pierderea datelor este comunicată și cere confirmare.
Intervenția urgentă pentru a opri un prejudiciu între clienți poate fi imediată,
urmată de notificare și revizuire.

## 9. Compensație

Se aplică Politica de rambursare și despăgubire. Coresome examinează resursa și
perioada afectată, corectează taxele pentru serviciul nefurnizat, restaurează
creditul plătit eligibil și rambursează bani când legea cere ori aprobarea există.

Compensația privește serviciul real eșuat. Nu se calculează din utilizarea reușită
fără legătură, profit speculativ, pierderea unui proiect de cercetare, economii
previzionate ori consumul total istoric. Creditul promoțional nu înlocuiește
exclusiv un remediu monetar obligatoriu.

## 10. Angajamente viitoare

Un viitor acord de nivel de serviciu trebuie să aibă versiune și să fie acceptat
pentru un serviciu eligibil. El definește măsurarea autoritativă, excepțiile,
mentenanța, calculul creditului, remediul monetar și cererea. Această politică
generală nu transformă o măsurare, alertă ori obiectiv intern într-o garanție
contractuală.
