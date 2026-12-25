---
document_id: COR-AUP
package_version: commercial-2026-12-25
version: commercial-2026-12-25
language: ro
status: ACTIVE
publication_date: 2026-12-25
effective_date: 2026-12-25
public_route: /legal/ro/acceptable-use
---

# Coresome — Politica de utilizare acceptabilă

## 1. Scop

Această politică protejează infrastructura Coresome, clienții, terții și
funcționarea legală a serviciului. Se aplică fiecărui utilizator, instrument,
workload, aplicație și conexiune a contului.

Interdicțiile vizează abuzul concret. Nu sunt interzise automat cercetarea
legitimă în inteligență artificială, învățarea automată, antrenarea și adaptarea
modelelor, calculul științific, dezvoltarea open-source, generarea media,
testarea performanței sau cercetarea de securitate autorizată numai pentru că
utilizează resurse mari de GPU, stocare sau rețea.

## 2. Conduită interzisă

Clientul nu poate: accesa fără autorizare un cont, date de autentificare,
container, proces, sistem de fișiere, serviciu, gazdă, rețea sau mediu străin;
perturba Instanța, măsurătorile, rețeaua, stocarea, puterea de calcul, mineritul
ori accesul altui client; evada din granița de izolare sau obține privilegii pe
gazdă; modifica nucleul, driverul NVIDIA, Docker, planul de control,
programatorul, gateway-ul, registrul, baza de date sau controalele de
securitate; consuma intenționat resurse fără autorizare, ocoli cotele, limitele
de port, puterea, traficul sau facturarea ori falsifica măsurarea;

De asemenea, sunt interzise malware, ransomware, botneturi, furtul de date de
autentificare, phishing, infrastructura de spam, atacurile DDoS, scanarea abuzivă,
ghicirea parolelor, frauda, furtul, extorcarea, traficul ilegal, conținutul cu
abuz sexual asupra minorilor, materialul intim neconsimțit, hărțuirea,
amenințările și alte activități ilegale; exploatarea ilegală a datelor personale;
încălcarea drepturilor de autor, mărci, baze de date, brevete sau secretelor
comerciale; generarea ori distribuirea de conținut ilegal; spamul și influența
ilegală automatizată; ocolirea sancțiunilor și controlului exporturilor;
evadarea unei suspendări, revocări, limitări ori măsuri legale; și determinarea
altei persoane la aceste fapte.

Clientul configurează aplicațiile astfel încât să nu expună fără autorizare
interfețe administrative, baze de date, servicii de model, Jupyter sau date
personale. O interfață publică neaprobată nu este ingress autorizat.

## 3. Resurse, rețea și workload

Limitele CPU, memorie, GPU, stocare și PID fac parte din contract. Clientul nu
poate depăși ori dezactiva aceste limite, modifica setările de putere ale GPU,
perturba mineritul de rezervă pentru GPU nealocate ori crea condiții persistente
care afectează alte Instanțe.

Accesul Internet este limitat la politica de rețea aprobată. În implementarea
curentă, traficul TCP/UDP 80 și 443 poate trece prin DNS-ul Docker atunci când
este permis, în timp ce accesul direct la loopback, rețele private și CGNAT,
Tailscale, link-local și servicii de metadata, servicii ale gazdei, multicast și
alte Instanțe este blocat. Clientul nu ocolește aceste controale și nu presupune
că orice protocol sau destinație este disponibil.

## 4. Cercetare de securitate

Cercetarea autorizată este binevenită dacă folosește numai conturile,
implementările și datele cercetătorului; respectă limita de testare; nu reduce
disponibilitatea, nu accesează alt client și nu atacă un terț; limitează testul
la minimul necesar; se oprește imediat la o posibilă expunere; și raportează
privat conform Politicii de divulgare a vulnerabilităților.

Nu pot fi testate consola gazdei, rețeaua administrativă, serviciile
administrative ale planului de control, monitorizarea, alți clienți sau
furnizorii terți ca parte a raportului. Datele altor persoane nu pot fi păstrate
sau divulgate. Conformarea de bună-credință nu creează o imunitate generală,
recompensă sau garanție dincolo de lege.

## 5. Escaladare

Când împrejurările permit, Coresome folosește trepte proporționale:

1. observă și verifică avertizarea, raportul sau notificarea împotriva contului,
   resursei și momentului;
2. notifică ori cere o explicație sigură și o remediere pentru un risc mic sau
   ambiguu;
3. limitează temporar: oprește Instanța, blochează conexiunea, revocă sesiunea,
   amână o implementare sau restricționează funcția, păstrând dovezile;
4. suspendă contul pentru risc continuu, repetare ori încălcare materială, cu
   notificare sau imediat dacă este necesar; și
5. termină contul pentru abuz grav ori repetat, fraudă, interdicție legală sau
   amenințare necontrolată.

Intervenția imediată este permisă la un atac activ, compromitere, material cu
abuz sexual asupra minorilor, malware, sancțiuni, încălcarea datelor, risc fizic
sau amenințare la integritatea platformei. Coresome protejează resursele fără
legătură și păstrează numai dovezile necesare.

## 6. Dovezi și viață privată

Investigația folosește dovada operațională minimă necesară. Coresome nu examinează
în mod obișnuit Conținutul și nu înregistrează intrarea/ieșirea terminalului
browserului. Orice acces special este limitat, auditat și proporțional. Un
workload confidențial sau reglementat nu poate fi folosit pentru abuz. Detectarea
abuzului poate crea avertizări auditate; nu eliberează singură creditul,
resursele sau porturile.

## 7. Revizuire

Clientul poate cere la `support@coresome.eu` revizuirea motivului, dovezii,
proporționalității și remedierii, indicând contul și Instanța fără secrete.
Revizuirea nu suspendă o măsură necesară pentru oprirea prejudiciului continuu
și nu înlătură drepturile legale sau căile externe de reclamație.
