---
document_id: COR-TOS
package_version: commercial-2026-12-25-phase17-2
version: commercial-2026-12-25-phase17-2
language: ro
status: ACTIVE
publication_date: 2026-12-25
effective_date: 2026-12-25
public_route: /legal/ro/terms
---

# Coresome — Termeni și condiții de utilizare

Acești Termeni și condiții („Termenii”) reglementează accesul la serviciul
Coresome disponibil la `https://coresome.eu`, documentația aferentă și mediile
clienților operate de **ZECE LA GRILE S.R.L.**, număr de înregistrare la
Registrul Comerțului `J2025100876005`, cod de identificare fiscală `53193948`,
cu sediul social în Str. Împăratul Traian nr. 27, Mun. Bistrița, Județul
Bistrița-Năsăud, România („Coresome”, „noi”).

Termenii se aplică atât clienților persoane juridice sau care acționează în
exercitarea activității lor („client profesionist”), cât și consumatorilor.
**Consumator** este persoana fizică ce acționează în scopuri care nu se
încadrează în activitatea sa comercială, industrială, artizanală sau
profesională. Drepturile imperative ale consumatorului se aplică tranzacției
consumatorului și nu pot fi înlăturate prin interpretare comercială.

## Resurse incluse pentru noile instanțe

Politica resurselor incluse se aplică noilor instanțe ofertate de la data și ora UTC afișate pentru politica de preț aplicabilă. Fiecare GPU închiriat include până la 8 vCPU, în funcție de capacitatea utilizabilă și rezervată a gazdei, și memorie RAM de sistem egală cu VRAM nominală, cu excepția cazului în care oferta indică un alt pachet pentru locația respectivă. Locația actuală cu RTX 4090 include 8 vCPU și 20 GiB RAM de sistem pentru fiecare GPU, cu 24 GB de VRAM pe fiecare GPU. Oferta acceptată arată alocarea exactă, iar instanțele existente își păstrează resursele. Coresome alocă SSD local criptat în funcție de capacitatea măsurată a gazdei, după scăderea rezervărilor, necesarului de infrastructură și a unei rezerve de minimum 20% din sistemul de fișiere. Cota acceptată se păstrează la Stop și Start. Metadatele de criptare și ale sistemului de fișiere reduc spațiul utilizabil din cotă. Se facturează numai calculul GPU după confirmarea stării READY și până la oprirea confirmată. Spațiul păstrat după Stop nu generează o taxă continuă și rămâne supus regulilor de păstrare și ștergere publicate. Ofertele anterioare și sumele deja înregistrate își păstrează termenii inițiali.


## 1. Documentele contractuale

Contractul cuprinde acești Termeni și politicile încorporate: Politica de plată,
facturare și credite; Politica de rambursare și despăgubire; Politica de
utilizare acceptabilă; Politica de confidențialitate și Politica privind
cookie-urile; Politica de stocare, păstrare și ștergere; Politica de
disponibilitate și asistență; Politica privind responsabilitatea comună și
securitatea; Politica privind proprietatea intelectuală și datele clientului;
Termenii de credit promoțional, dacă se aplică o invitație; și Politica privind
suspendarea și încetarea contului. Pentru prelucrarea de date personale în
numele unui client profesionist se aplică Acordul de prelucrare a datelor
(„DPA”).

O ofertă acceptată, confirmarea la checkout sau un ordin scris pot adăuga
condiții specifice. În caz de conflict se aplică, în ordine: legea imperativă;
un ordin scris semnat de Coresome pentru tranzacția respectivă; condițiile
specifice; DPA pentru aspectele de protecția datelor; acești Termeni; apoi
celelalte politici. O clauză comercială nu diminuează un drept imperativ al
consumatorului.

## 2. Definiții

**Cont** — înregistrarea autentificată administrată prin Coresome.

**Serviciu** — platforma și infrastructura fizică de GPU puse la dispoziție,
inclusiv calcul, aplicații calificate, stocare locală criptată, SSH, acces din
browser, programare, monitorizare și controlul ciclului de viață.

**Instanță** sau **implementare** — un mediu controlat de client, creat dintr-o
configurație acceptată, incluzând GPU-urile, CPU, memoria, stocarea, rețeaua și
accesul alocate.

**Alocare GPU** — atribuirea temporară și exclusivă a unuia sau mai multor GPU
fizice NVIDIA identificate prin UUID stabil, pe durata rezervării, condiționat
de finalizarea pregătirii și a verificărilor de securitate.

**Spațiu de lucru** — sistemul de fișiere local criptat, cu cota impusă,
montat la `/workspace`.

**Conținutul clientului** — cod, seturi de date, ponderi, modele adaptate,
fișiere, solicitări, rezultate și alte materiale introduse sau generate de
client ori de utilizatorii săi autorizați.

**Credit de serviciu** — dreptul prepătit sau promoțional, exprimat în USD, de
a consuma servicii eligibile Coresome.

**Stop** — oprirea confirmată a calculului, eliberarea GPU-urilor, CPU, memoriei
și porturilor de calcul, păstrând Spațiul de lucru pe gazda inițială.

**Terminare** — ștergerea definitivă și ireversibilă a Instanței și a Spațiului
său de lucru.

## 3. Eligibilitate și cont

Înregistrarea este posibilă pe bază de invitație. Invitația permite crearea
contului, dar nu aprobă automat accesul la calcul. Coresome poate solicita
verificarea e-mailului, date exacte, un profil de facturare verificat și
aprobarea operatorului înainte de implementare sau cumpărare.

Clientul trebuie să aibă capacitatea juridică de a încheia contractul. Persoana
care acceptă pentru o organizație declară că are autoritatea necesară.
Informațiile de contact, facturare, fiscale și de identitate trebuie păstrate
exacte și actualizate. Contul este personal clientului sau organizației
identificate. Datele de autentificare și codurile de invitație nu pot fi
vândute, publicate sau folosite de persoane fără autorizație pentru același
client.

## 4. Încheierea contractului și acceptarea electronică

Documentația publică are caracter informativ. Înregistrarea, aprobarea
contului, acceptarea unei oferte și deschiderea checkout-ului se realizează
printr-un pas electronic înregistrat. Coresome păstrează identificatorul,
versiunea și momentul acceptării documentelor aplicabile.

Solicitarea unei implementări devine obligatorie când programatorul
autoritativ acceptă configurația și oferta exacte. Cumpărarea de credite devine
obligatorie când Coresome înregistrează acceptarea ofertei și a versiunilor
contractuale afișate înainte de redirecționarea către procesatorul de plăți.
Afișarea unei capacități, deschiderea formularului sau revenirea din checkout
nu creează singure un ordin.

Înainte de comanda unui consumator, Coresome prezintă clar: caracteristicile
serviciului, prețul total, moneda, taxele, obligația de plată, durata și
Necesitatea de a opri resursele, dreptul de retragere și excepțiile aplicabile,
contactul și remediile legale. Dacă se solicită executarea imediată în perioada
de retragere, Coresome cere o solicitare expresă separată numai pentru serviciul
respectiv. Aceasta nu renunță automat la dreptul de retragere pentru creditele
neutilizate fără legătură.

## 5. Obiectul serviciului

Coresome oferă capacitate temporară de calcul pe infrastructură GPU fizică
deținută și operată direct. Serviciul cuprinde panoul de control, mediile
calificate, stocarea locală criptată și instrumentele de acces documentate.
Caracteristicile, modelul și numărul GPU, limitele și compatibilitatea sunt cele
acceptate în ofertă și în instantaneul implementării.

Rezervarea unui GPU alocă resurse de calcul pentru o perioadă determinată. Ea
nu vinde, nu închiriază și nu transferă proprietatea asupra GPU-ului fizic,
gazdei, rețelei, sistemului de fișiere al gazdei, infrastructurii sau
software-ului Coresome. Clientul primește numai dreptul limitat de utilizare pe
durata rezervării și în condițiile contractului.

Disponibilitatea din catalog reprezintă o invitație de a solicita o ofertă. Un
număr afișat de GPU nu garantează alocarea până când programatorul nu
înregistrează atomic UUID-urile exacte și celelalte resurse. Coresome nu promite
un anumit randament, viteză de antrenare, latență, rezultat de referință sau
succes al unui serviciu extern.

## 6. Securitatea contului

Clientul trebuie să folosească parole unice și puternice, să protejeze
sesiunile și cheile SSH private și să administreze utilizatorii autorizați.
Coresome nu are nevoie și nu trebuie să primească parole, chei SSH private,
coduri de autentificare pentru plăți sau date complete de card. Clientul
anunță imediat `support@coresome.eu` despre accesul neautorizat sau o suspiciune
de compromitere. Coresome poate revoca sesiuni, chei și granturi pentru a limita
riscul.

## 7. Obligațiile clientului

Clientul răspunde pentru legalitatea și licențierea Conținutului, aplicațiile,
scripturile, modelele, configurația de securitate, licențele terților,
porturile expuse de aplicația sa, copiile de siguranță independente, alegerea
resurselor potrivite și oprirea sau terminarea resurselor de care nu mai are
nevoie. Clientul respectă limitele documentate de compatibilitate și legile
aplicabile privind sancțiunile, controlul exporturilor, protecția datelor și
proprietatea intelectuală.

## 8. Obligațiile platformei

Coresome administrează gazdele fizice, platforma, programatorul, pregătirea,
terminarea, accesul, stocarea și controalele implementate de izolare și
rezolvă defectele raportate conform politicii de disponibilitate și asistență.
GPU-urile sunt identificate prin UUID NVIDIA stabil. Implementarea, repornirea
și terminarea normală nu repornesc gazda, driverul NVIDIA, Docker, containere
străine sau unitățile de minerit de pe GPU nealocate. Coresome poate interveni
imediat pentru a preveni un prejudiciu continuu.

## 9. Disponibilitate și funcționare

Pregătirea începe după acceptarea ofertei de către programator. Instanța devine
`READY` numai după verificările necesare. Facturarea calculului și a stocării
de rulare începe la `READY`. Timpul de pregătire anterior nu este facturat.

O eroare, lipsa capacității, mentenanța sau o repornire nereușită poate
întârzia sau opri serviciul. Coresome depune eforturi rezonabile pentru
restabilire și păstrarea Spațiului. O repornire necesită GPU compatibile și
resurse suficiente pe gazda inițială. Coresome nu promite migrarea pe altă gazdă,
memorie GPU agregată artificial sau capacitate neînregistrată în ofertă.

## 10. Preț, plăți și credite

Toate soldurile și prețurile sunt exprimate în USD. Tariful GPU, pachetul CPU și
RAM, stocarea inclusă, SSD-ul suplimentar, taxa, moneda și cursul sunt
prezentate în ofertă înainte de plată. Profilurile din România plătesc și
primesc factura în RON, folosind referința oficială BNR USD/RON din ofertă.
Profilurile din afara României plătesc și primesc factura în USD. Tratamentul
fiscal depinde de profilul verificat și de politica aprobată la checkout.
Statutul de neplătitor de TVA al operatorului nu creează o înregistrare fiscală
în alt stat.

Creditele plătite sunt drepturi prepătite, netransferabile, pentru servicii
eligibile. Nu sunt depozite bancare, monedă electronică, investiții, valori
mobiliare sau instrumente de plată cu scop general și nu au o funcție generală
de retragere în numerar. Creditele promoționale sunt separate, expiră conform
campaniei și nu reprezintă bani plătiți de client.

Resursele rezervate pot fi facturate și când aplicația este inactivă. Clientul
răspunde pentru Stop sau Terminare. După Stop, calculul încetează la oprirea
confirmată, iar oferta acceptată stabilește tratamentul stocării păstrate.

## 11. Stocare

Instanța are un Spațiu local criptat, cu o cotă maximă. Zona modificabilă de
client este `/workspace`; rădăcina containerului și căile sistemului oferite de
platformă sunt read-only. Detaliile privind stocarea inclusă, suplimentară,
facturarea și ștergerea sunt în Politica de stocare și în oferta acceptată.

Clientul trebuie să păstreze copii independente. Copiile de infrastructură ale
Coresome protejează baze de date și configurații ale platformei; ele nu sunt un
serviciu de backup pentru fișierele clientului și nu garantează recuperarea
unor fișiere individuale. Coresome nu pretinde sanitizare hardware acolo unde
procedura sprijinită și verificată lipsește.

## 12. Proprietate intelectuală

Clientul și licențiatorii săi păstrează drepturile asupra Conținutului. Clientul
acordă Coresome o permisiune limitată, neexclusivă și revocabilă de a găzdui,
copia, transmite, prelucra și păstra temporar Conținutul numai pentru furnizarea,
securizarea, asistența și întreținerea serviciului contractat. Coresome nu
devine proprietar și nu antrenează modele cu acest conținut doar pentru că este
găzduit.

Coresome și licențiatorii săi păstrează drepturile asupra platformei,
software-ului, interfețelor, documentației, designului, cunoștințelor și
infrastructurii. Sistemele de operare, bibliotecile, aplicațiile, modelele,
seturile de date și ponderile terților rămân supuse licențelor lor. Clientul
verifică dacă licența permite scopul propus și nu obține o licență doar pentru
că materialul există într-un mediu sau cache.

## 13. Confidențialitate

Fiecare parte protejează informațiile confidențiale cu diligență rezonabilă și
le folosește numai pentru executarea contractului, respectarea legii sau
apărarea unui drept. Nu sunt confidențiale informațiile publice fără încălcare,
cele dezvoltate independent sau primite legal din altă sursă. Divulgarea cerută
de lege sau autoritate este permisă cu notificare rezonabilă, în limitele legii.
Coresome nu înregistrează conținutul fișierelor sau intrarea și ieșirea din
terminalul browserului în scop de analiză.

## 14. Utilizare acceptabilă

Politica de utilizare acceptabilă face parte din contract. Sunt interzise
accesarea altui cont, evadarea din container, perturbarea altui client sau a
gazdei, ocolirea facturării oricontrolului de securitate, distribuirea de
malware, atacurile, exploatarea ilegală a datelor personale și încălcarea
drepturilor terților. Cercetarea legitimă de inteligență artificială,
antrenarea, dezvoltarea open-source și cercetarea de securitate autorizată și
non-distructivă nu sunt interzise numai pentru că solicită resurse mari.

Coresome poate investiga, păstra dovezi minime și lua măsuri proporționale,
inclusiv imediate dacă riscul continuă.

## 15. Întreruperi și mentenanță

Coresome poate efectua mentenanță planificată, reparații de urgență, lucrări
de securitate și ajustări de capacitate. Mentenanța planificată este comunicată
prin panou, pagina de stare sau e-mailul înregistrat când este posibil.
Intervenția de urgență poate fi imediată. Nu există garanție numerică de
disponibilitate, timp de răspuns, timp de recuperare, ștergere hardware sau
recuperare a datelor fără un acord scris separat.

## 16. Suspendare și încetare

Coresome poate limita, suspenda, opri sau termina contul pentru neplată, risc de
securitate, fraudă, abuz, încălcare materială, interdicție legală sau risc
imediat. Cu excepția urgenței sau cazului în care notificarea ar împiedica o
investigație ori o obligație legală, se comunică motivul și se oferă o
posibilitate rezonabilă de remediere.

Terminarea Instanței șterge definitiv Spațiul și cheia sa. Închiderea contului
este condiționată de păstrarea facturilor, probelor de securitate și
înregistrărilor cerute de lege. Coresome nu confiscă soldurile plătite doar
pentru că un cont este închis sau o campanie promoțională se termină.

## 17. Răspundere

Nu se exclude sau limitează răspunderea acolo unde legea nu permite. Sunt
protejate în special decesul, vătămarea corporală, frauda, conduita intenționată
și drepturile imperative ale consumatorului.

În limitele permise de lege, nicio parte nu răspunde pentru pierderea
profitului, oportunității, reputației, economiilor previzionate sau veniturilor,
ori pentru daune indirecte. Pentru un client profesionist, răspunderea agregată a
Coresome pentru Serviciul afectat este limitată la valoarea mai mare dintre
suma plătită sau consumată din credite plătite pentru acel Serviciu în cele 12
luni anterioare evenimentului și 100 USD.

Pentru consumator, Coresome răspunde pentru pierderea rezonabil previzibilă
cauzată de încălcare sau de lipsa diligenței, sub rezerva tuturor remediilor
imperative privind conformitatea serviciului digital. Consumatorul nu trebuie să
demonstreze o pierdere comercială artificială.

## 18. Despăgubire

Un client profesionist despăgubește Coresome pentru pretențiile terților cauzate
de Conținutul ilegal, utilizarea nelegală, atacul intenționat asupra altui
sistem, încălcarea licențelor sau a Termenilor. Coresome notifică prompt,
permite apărarea rezonabilă și cooperează. Clauza nu se aplică în măsura în care
pretenția provine din culpa, neglijența sau ilegalitatea Coresome.

Coresome apără clientul profesionist împotriva unei pretenții că software-ul
propriu al platformei, livrat și folosit conform contractului, încalcă drepturi
de proprietate intelectuală. Aceasta nu acoperă Conținutul, software-ul ori
modelul terților, modificările clientului, folosirea neautorizată sau continuarea
după avertizare. Coresome poate asigura continuarea, modifica funcția sau înceta
serviciul afectat cu returnarea creditului neutilizat aferent.

## 19. Forță majoră

Nicio parte nu răspunde pentru întârzierea cauzată de un eveniment în afara
controlului rezonabil, imposibil de evitat sau redus în mod rezonabil, cum ar fi
dezastru natural, război, conflict armat, tulburare civilă, act guvernamental,
defecțiune majoră de utilitate ori telecomunicații sau incident cibernetic pe
scară largă fără defect de securitate al părții. Lipsa de bani sau defectul
aplicației clientului nu sunt forță majoră pentru client. Partea afectată
notifică și depune eforturi rezonabile de reluare.

## 20. Soluționarea litigiilor

Părțile discută mai întâi cu cealaltă parte, fără a împiedica remediul urgent
sau termenul imperativ. Termenii sunt guvernați de legea română. Clientul
profesionist acceptă instanțele competente din România, sub rezerva normelor
imperative. Consumatorul păstrează protecția legii reședinței sale obișnuite și
poate sesiza instanța competentă de la domiciliu sau altă instanță competentă
conform legii.

Contractul nu conține arbitraj obligatoriu, renunțare la acțiuni colective sau
renunțare la juriu. Platforma europeană online de soluționare a litigiilor a
fost închisă la 20 iulie 2025 și nu este prezentată drept mecanism activ.

## 21. Modificarea contractului

Coresome poate publica o versiune nouă pentru motive legale, de securitate,
operaționale sau comerciale. Fiecare versiune are identificator și dată. Versiunea
acceptată pentru un ordin existent continuă să guverneze ordinul, cu excepția
modificării impuse de lege sau acceptate expres.

O modificare materială se notifică rezonabil și necesită o acceptare
afirmativă nouă când legea o cere. Simpla continuare a vizitei după schimbarea
datei din subsol nu este folosită drept singurul temei pentru o modificare
materială. Dacă nu acceptă o schimbare permisă, clientul poate opri noile
achiziții și înceta resursele afectate, păstrând drepturile acumulate.

## 22. Notificări și contact

Notificările legale către Coresome se trimit la `contact@coresome.eu` și
identifică contul, expeditorul, ordinul afectat și remediul cerut. Notificările
de cont, confidențialitate, facturare și securitate folosesc adresele din
Notificarea legală. Coresome poate notifica prin contul autentificat, e-mailul de
facturare sau de cont ori alt suport durabil permis. O notificare produce efecte
când poate fi rezonabil așteptat să fie primită.

## 23. Drepturi imperative și dispoziții generale

Acești Termeni nu exclud drepturile consumatorului prevăzute de legea română
sau europeană imperativă, inclusiv informarea precontractuală, retragerea,
conformitatea, remediile, clauzele abuzive, protecția datelor, reclamațiile și
accesul la justiție. O clauză nevalidă se reduce în măsura minimă necesară, iar
restul continuă să producă efecte.

Neexercitarea unui drept nu este renunțare. Clientul nu poate cesiona contractul
fără acordul scris prealabil al Coresome, cu excepția efectului legii. Coresome
poate cesiona contractul într-o reorganizare, fuziune sau transfer al
serviciului care nu reduce drepturile imperative. Versiunile engleză și română au
aceeași semnificație. O dispoziție imperativă mai favorabilă consumatorului
prevalează în măsura cerută de lege.
