---
document_id: COR-SEC
package_version: commercial-2026-12-25
version: commercial-2026-12-25
language: ro
status: ACTIVE
publication_date: 2026-12-25
effective_date: 2026-12-25
public_route: /legal/ro/shared-responsibility-security-policy
---

# Coresome — Politica privind responsabilitatea comună și securitatea

## 1. Scop

Securitatea este împărțită între controalele infrastructurii operate de Coresome
și credențialele, aplicațiile, datele și configurațiile controlate de client.
Această politică descrie arhitectura actuală de containere native și limitele
cunoscute. Nu pretinde certificare independentă, izolare absolută, sanitizare
hardware verificată ori potrivire pentru orice workload reglementat.

## 2. Responsabilitățile Coresome

Coresome răspunde de echipamentele fizice și sistemul gazdă; programarea,
alocarea și ciclul de viață; atribuirea NVIDIA exactă după UUID; profilul de
container, seccomp, AppArmor, capabilități, montări, namespace, resurse și
`no-new-privileges`; politica de rețea care separă clienții și blochează serviciile
gazdei, rețelele private, metadata link-local și alte Instanțe; stocarea locală
criptată, cota și ștergerea controlată; accesul de cont, administrativ și de lucru;
hash-urile secretelor, CSRF, revocarea și auditul; identitatea imaginilor și
calificarea catalogului; monitorizarea, răspunsul la incidente, backupul,
cheile și credențialele; comunicarea și compensația pentru o pană confirmată.

Operațiile obișnuite nu repornesc gazda ori driverul, nu întrerup mineritul de pe
GPU nealocate și nu modifică containerele ori puterea străine. Urgențele permit
doar acțiunea proporțională necesară.

## 3. Responsabilitățile clientului

Clientul protejează parola, sesiunea, cheile SSH private, tokenurile și secretele
aplicației; administrează utilizatorii și revocă accesul; alege software, date,
modele și pachete legale și compatibile; actualizează și testează aplicațiile;
configurează autentificarea, criptarea, accesul și copiile proprii; controlează
porturile expuse fără a crea ingress neaprobat; păstrează backupuri independente;
stabilește dacă datele reglementate pot folosi granița actuală; și raportează
imediat o posibilă evadare, compromitere ori abuz.

Izolarea containerului nu ține loc de o cerință legală, de reglementare ori
contractuală care cere o arhitectură mai puternică.

## 4. Arhitectura cu containere native

Fiecare workload rulează într-un container Linux Docker nativ pe o gazdă GPU
fizică. GPU-urile sunt injectate prin nume CDI `nvidia.com/gpu` pentru UUID-ul
calificat exact. Containerul nu primește selectorul `all` și nu partajează un
container de minerit. Pentru fiecare GPU nealocat există cel mult un container
independent de minerit.

Clientul primește numai CPU, memoria, swap-ul, PID-urile și stocarea acceptate.
Rădăcina și căile platformei sunt read-only; fișierele durabile sunt în `/workspace`,
cu cotă. Se aplică lista minimă de capabilități, profilul seccomp integrat Docker,
AppArmor `docker-default` și `no-new-privileges`. Montările, namespace-urile,
prioritatea OOM, tmpfs, rețeaua, shim-ul SSH, wrapper-ul forțat și interdicțiile
de forwarding sunt verificate înainte de `READY` și de repornire.

Gateway-ul browserului, SSH public, puntea Jupyter și File Manager folosesc
autorizare limitată la implementare și instrument. Granturile sunt scurte și
consumate o dată. Sesiunile se revocă la ieșire, suspendare, Stop, Repornire,
Terminare, expirare și defect. Jupyter rulează în container pe loopback, cu
autentificare și origine separată; secretul nu ajunge în JavaScript, URL, jurnal
sau captură.

## 5. Granița comună nucleu–NVIDIA

Containerul folosește nucleul Linux și driverul NVIDIA al gazdei. Toate
containerele depind de securitatea nucleului, runtime-ului, driverului,
Runtime-ului CUDA/NVIDIA și administrării gazdei. O evadare, vulnerabilitate de
nucleu ori driver sau escaladare poate încălca izolarea deși controalele
configurate funcționează.

Modelul actual este Docker rootful cu nucleu comun. Nu este o graniță de mașină
virtuală și nu a trecut o revizuire independentă de securitate multi-tenant
publică. Docker rootless a fost testat separat, dar nu este baza flotei deoarece
configurația observată avea o componentă neconstrânsă și nu avea controale de
I/O pe blocuri. gVisor/nvproxy a expus toate GPU-urile gazdei la un test cu
dispozitiv exact și nu este oferit ca strat de securitate ascuns.

Coresome nu promite că un exploit al nucleului ori driverului nu poate ajunge
niciodată în memoria gazdei, alt workload sau alt dispozitiv. Controalele reduc
riscul, dar nu elimină granița. Lansarea publică multi-tenant rămâne condiționată
de revizuire independentă și acceptarea expresă de către proprietar.

## 6. PCIe și IOMMU

GPU-urile fizice pot împărți un grup IOMMU ori un slot PCIe bifurcat. Un workload
Linux nativ poate primi nodurile exacte, gazda păstrând topologia. Partajarea nu
descalifică singură un workload nativ; topologia se înregistrează pentru plasare,
reset și o viitoare izolare prin mașină virtuală.

Capacitatea `FLReset+` ori metoda Linux este dovada unei capabilități, nu garanția
siguranței. Resetarea unui GPU poate afecta un dispozitiv adiacent. Coresome nu
rulează `nvidia-smi --gpu-reset`, reset de magistrală, reset PCIe sysfs ori
descărcarea driverului pe aparatele de producție.

## 7. Memoria GPU și sanitizarea hardware

Ștergerea containerului, o alocare CUDA reușită, oprirea aplicației, un rezultat
`nvidia-smi` curat ori un scan cu marker eșuat nu dovedesc sanitizarea GPU-ului sau
a dispozitivelor adiacente. NVIDIA cere o procedură sprijinită de reset ori
sanitizare înainte de reatribuire într-un mediu sensibil.

Până la implementarea, validarea pe hardware canary și evaluarea independentă,
workload-urile care cer ștergere hardware verificată sunt interzise. Controalele
containerului și LUKS nu sanitizează memoria GPU, starea modelului ori cache-urile
gazdei.

## 8. Rețea și browser

Ieșirea Internet este limitată la TCP/UDP 80 și 443 prin DNS-ul Docker. Accesul
direct la DNS public, loopback, RFC1918, Tailscale/CGNAT, metadata link-local,
multicast, servicii ale gazdei și alte Instanțe este blocat; răspunsurile la
conexiuni stabilite sunt permise. Regulile de trafic per Instanță sunt eliminate
la Stop și Terminare. Evenimentul de abuz nu eliberează singur GPU, stocarea,
CPU, memoria ori portul.

Accesul din browser folosește un grant unic din fragment, o cale explicită a
implementării și instrumentului, cookie HttpOnly limitat și CSRF. Gateway-ul nu
înregistrează intrarea/ieșirea terminalului, traficul Jupyter ori conținutul
fișierelor. Clientul răspunde pentru datele expuse intenționat prin aplicațiile
sau descărcările proprii.

## 9. Securitatea contului și administrarea

Parolele sunt hash-uite ireversibil. Sesiunile, CSRF, invitațiile, resetarea și
verificarea are acces limitat, expirare, revocare și validare pe server.
Administrarea este separată, cu rol, audit și TOTP pentru operații privilegiate.
Clientul folosește parole unice, protejează e-mailul, elimină cheile nefolosite și
raportează orice suspiciune fără secrete.

## 10. Backup și recuperare

Copiile criptate protejează baze, configurații și dovada de recuperare ale
platformei, cu cheia într-o graniță separată, în afara Git și a VPS-ului public.
Restaurarea verifică arhiva, integritatea și pornirea planului de control.

Backupul platformei nu este serviciul de backup al Spațiului clientului. Clientul
păstrează copii independente și știe că Terminarea distruge Spațiul și cheia.

## 11. Raportare și lipsa certificării

Se raportează imediat la `support@coresome.eu`, conform politicii de divulgare,
fără secrete ori datele altor persoane. Coresome poate limita imediat riscul,
păstra dovezi minime și coordona notificarea. Nu promite un termen de răspuns.

Testele, acceptarea în browser, o încercare de penetrare, revizuirea internă și
monitorizarea nu sunt audit independent ori certificare. Coresome nu pretinde
ISO 27001, SOC 2, PCI DSS, HIPAA ori aprobare guvernamentală. O certificare
viitoare va fi descrisă numai după verificarea domeniului, emitentului, datei și
valabilității.
