---
document_id: COR-PRIV
package_version: commercial-2026-12-25
version: commercial-2026-12-25
language: ro
status: ACTIVE
publication_date: 2026-12-25
effective_date: 2026-12-25
public_route: /legal/ro/privacy
---

# Coresome — Politica de confidențialitate

## 1. Operator, domeniu și contact

**ZECE LA GRILE S.R.L.**, număr Registrul Comerțului `J2025100876005`, cod de
identificare fiscală `53193948`, cu sediul în Str. Împăratul Traian nr. 27, Mun.
Bistrița, Județul Bistrița-Năsăud, România, este operatorul datelor folosite
pentru conturile Coresome, site, facturare, asistență, securitate și serviciu.

Cererile se trimit la `support@coresome.eu` cu subiectul „Cerere privind
protecția datelor”; cererile de facturare pot fi trimise și la
`billing@coresome.eu`. Coresome nu afirmă că a numit un responsabil cu protecția
datelor atunci când nu există un astfel de act.

Pentru datele personale pe care clientul le stochează ori prelucrează în
Spațiul său de lucru pentru activitatea proprie, clientul este, în principiu,
operator, iar Coresome este persoană împuternicită atunci când le prelucrează
conform instrucțiunilor documentate. Se aplică DPA pentru clienții profesioniști,
iar pentru alți operatori poate fi pus la dispoziție la cerere.

## 2. Date prelucrate

Coresome poate prelucra:

- date de cont și identitate: nume, e-mail, rol, stare, verificarea e-mailului,
  hash de parolă, preferințe, aprobare, sesiune și comunicare;
- date de autentificare și securitate: hash-uri de sesiune și token, perioade,
  revocări, încercări de acces, adrese IP transformate prin hash, agent de
  utilizator, limitări de rată, audit administrativ și semnale de abuz. Parolele
  și tokenurile de sesiune nu sunt păstrate în clar;
- date SSH și acces: chei publice, amprente, etichete, amprentele cheii gazdei,
  metadate de conexiune și granturi scurte. Cheile private nu sunt cerute;
- date de facturare: contact, tip de client, firmă, CUI/TVA, adresă, țară,
  ordine, plată, monedă, taxă, credit, rambursare, dispută și referințe ale
  procesatorului. Datele cardului rămân la Revolut;
- date despre resurse: GPU, model și UUID, CPU/RAM/stocare, ciclu de viață,
  intervale, consum, sold estimat și stare;
- corespondență și atașamente trimise intenționat pentru asistență;
- fișiere și date ale workload-ului: Conținutul din `/workspace` și metadatele
  strict necesare montării, transferului, cotei, protecției și recuperării.
  Coresome nu examinează în mod curent conținutul și nu înregistrează
  intrarea/ieșirea terminalului pentru analiză;
- dovezi de incident și securitate: jurnale limitate, sănătatea gazdei,
  decizii de acces și diagnostice necesare.

Coresome nu solicită date din categorii speciale pentru conturile obișnuite.
Clientul nu introduce date sensibile, penale, confidențiale reglementate sau
medicale într-o Instanță fără a stabili independent temeiul, securitatea și
necesitatea. Criptarea stocării și granița containerului actual nu fac serviciul
potrivit pentru astfel de date prin ele însele.

## 3. Scopuri și temeiuri

| Scop | Date | Temei GDPR |
| --- | --- | --- |
| Crearea, verificarea, aprobarea și securitatea contului | Cont și autentificare | Pași precontractuali și executarea contractului, art. 6(1)(b) |
| Alocarea, pornirea, măsurarea, oprirea și terminarea | Resurse și consum | Contract, art. 6(1)(b) |
| Plata, creditele, facturile, rambursările și disputele | Facturare și ordine | Contract, art. 6(1)(b); obligație legală, art. 6(1)(c) |
| Evidențe contabile, fiscale și legale | Facturi și corecții | Obligație legală, art. 6(1)(c) |
| Prevenirea fraudei, abuzului de plată și promoții | Cont, dispozitiv și securitate | Interes legitim echilibrat, art. 6(1)(f) |
| Monitorizarea și protejarea fiabilității | Resurse și audit limitat | Interes legitim, art. 6(1)(f) |
| Asistență, cereri privind datele și cereri legale | Cont și corespondență | Contract, lege, interes legitim sau consimțământ când este necesar |
| Notificări esențiale de serviciu, securitate și facturare | Contact | Contract, interes legitim sau lege |
| Mesaje comerciale opționale | Contact și preferințe | Consimțământ, art. 6(1)(a), dacă este necesar |
| Sancțiuni, exporturi, autorități și apărarea drepturilor | Identitate și tranzacție | Obligație legală și cereri legale |

La interesul legitim se analizează necesitatea, proporționalitatea și drepturile
persoanei. Conținutul clientului nu este folosit pentru publicitate, antrenarea
modelelor sau dezvoltare fără legătură. Decizii automatizate cu efect juridic
important nu sunt luate exclusiv automat fără temei și garanții legale; semnalele
obișnuite de fraudă sunt analizate în context.

## 4. Cookie-uri și stocare în browser

Politica privind cookie-urile descrie tehnologiile actual observate. Site-ul
public folosește cookie-uri proprii de securitate, de sesiune și preferințe și nu
încarcă servicii identificate de analiză, publicitate, rețele sociale sau
înregistrare a sesiunii aparținând terților. Nu se afișează un banner doar pentru
a ascunde un tracker. Înainte de activarea oricărei tehnologii neesențiale,
Coresome implementează consimțământul și blochează tehnologia până la acordul
valabil.

## 5. Destinatari

Datele pot fi comunicate, în limita rolului și scopului din registrul DPA, către:

- **Revolut**, pentru checkout și plăți, cu rol de persoană împuternicită pentru
  funcții configurate și operator independent pentru unele obligații de plată,
  AML și reglementare;
- **SmartBill**, pentru facturare și PDF-ul original;
- **Purelymail**, pentru e-mailurile oficiale și cutiile de suport, facturare,
  verificare și operațiuni;
- **Hostinger**, pentru VPS-ul planului de control. Spațiile criptate ale
  clienților rămân pe gazdele GPU operate direct și nu sunt de obicei pe VPS;
- **Tailscale**, pentru rețeaua privată a administrației și agenților, nu pentru
  accesul public al clienților;
- rezolvatoare publice de DNS și destinațiile cerute de workload, cum sunt, în
  configurația curentă, Google Public DNS și OpenDNS/Cisco pentru anumite
  rezolvări operaționale sau de ieșire;
- consilieri, auditori, asigurători și consultanți, sub obligația de
  confidențialitate;
- autorități și instanțe, când legea o cere;
- un succesor în reorganizare, fuziune sau transfer, cu protecție adecvată.

Coresome nu afirmă că nu prelucrează ori nu comunică informațiile necesare
contului, facturării, securității și asistenței. Nu vinde date personale și nu
folosește Conținutul pentru publicitate.

## 6. Transferuri internaționale

Unii furnizori ori activități de securitate și asistență pot prelucra metadate
de cont, suport, securitate sau furnizor în afara SEE. Transferul se face numai
cu decizie de adecvare art. 45, mecanism art. 46 precum Clauzele Contractuale
Standard ori o excepție concretă art. 49. Registrul DPA trebuie să identifice
vendorul, rolul, locația și mecanismul verificat contractual. Coresome nu se
bazează pe SCC neexecutat, aparentă adecvare sau accesul la distanță al unui
angajat fără analiză.

Un workload conectat la Internet poate determina rezolvarea unor nume și
conexiuni către furnizori din afara SEE. Clientul rămâne operator pentru
transferurile din propria Instanță și nu folosește mediul de bază pentru
transferuri care cer controale neimplementate.

## 7. Păstrare

Datele se păstrează numai cât este necesar scopului, legii, securității, fraud
prevenției sau apărării unui drept:

- datele de cont: cât există contul și cât este necesar pentru închidere,
  dispută, abuz și obligații legale;
- autentificare și permisiuni: perioada configurată până la revocare/expirare;
  dovezile expirate rămân numai cât este necesar pentru securitate and
  responsabilitate;
- facturi, plăți, taxe, contabilitate și corecții: cel puțin perioada legală
  română, estimată în prezent la 10 ani de la închiderea exercițiului financiar,
  sau mai mult pentru dispută, audit ori lege. Contabilul și consilierul confirmă
  programul final înainte de publicare;
- corespondență de asistență: cât este necesar rezolvării și perioadei
  rezonabile legate de audit, litigiu și protecția clientului;
- jurnale de securitate, abuz și incident: perioada limitată necesară
  investigării, securității, legii și apărării drepturilor. Implementarea nu are
  încă termene finale pentru fiecare clasă; programul trebuie aprobat înainte de
  publicarea politicii ca efectivă;
- invitații și granturi: administrarea campaniei, expirarea, frauda și dovada
  financiară. Codurile sunt hash-uri și nu se reutilizează;
- Spațiul și Conținutul: până la Terminare ori o măsură aprobată de păstrare,
  plus o copie tehnică necesară ștergerii sigure ori reținerii legale. Stop nu
  șterge Spațiul.

Când nu există un termen fix, criteriile documentate sunt: starea activă,
perioada fiscală/contabilă, termenul de prescripție, ciclul incidentului, nevoia
de securitate a contului și programul de ștergere. Aceasta nu promite păstrare
nelimitată sau recuperare.

## 8. Securitate și responsabilitate comună

Coresome limitează accesul personalului și serviciilor, separă administrarea de
interfața clientului, autentifică și protejează transportul, păstrează secretele
în afara codului sursă, aplică privilegiul minim și auditul și folosește
controalele documentate de container, rețea, stocare și platformă.

Containerele native partajează nucleul Linux și driverul NVIDIA al gazdei. Nu
sunt mașini virtuale și nu oferă izolare absolută. Coresome nu pretinde o
certificare independentă, aprobare a unei autorități, sanitizare hardware
verificată sau imunitate la defecte de nucleu/driver. Clientul protejează
parolele, cheile SSH, aplicațiile, datele, licențele, porturile, copiile și
datele reglementate.

La o încălcare de date, Coresome evaluează riscul și notifică autoritatea și
persoanele când GDPR cere. Un client profesionist notifică Coresome fără
întârziere nejustificată despre o încălcare care afectează date procesate în
numele său.

## 9. Drepturi

În condițiile GDPR, persoana poate cere acces, copie, rectificare, ștergere,
restricționare, portabilitate, opoziție la interes legitim și marketing, retragerea
consimțământului și informații privind transferurile. Coresome verifică
identitatea și poate cere explicații sigure. Cererile privind datele din Spațiu se
adresează, în mod obișnuit, clientului operator; Coresome asistă prin DPA sau
instrumentele tehnice. Unele date nu se șterg cât timp legea, contabilitatea,
securitatea sau un litigiu impune păstrarea.

## 10. Reclamații și modificări

Persoana poate reclama la Autoritatea Națională de Supraveghere a Prelucrării
Datelor cu Caracter Personal (ANSPDCP), la `https://www.dataprotection.ro`, sau
la altă autoritate competentă SEE. Contactarea prealabilă a Coresome nu este
condiție obligatorie pentru reclamație.

O versiune nouă are identificator și dată efectivă, se comunică pentru o
modificare materială și păstrează versiunile istorice pentru dovada acceptării.
Ea nu schimbă retroactiv temeiul, notificarea ori versiunea unei tranzacții
anterioare.
