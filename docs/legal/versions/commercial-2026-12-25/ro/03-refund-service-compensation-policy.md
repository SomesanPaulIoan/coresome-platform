---
document_id: COR-REF
package_version: commercial-2026-12-25
version: commercial-2026-12-25
language: ro
status: ACTIVE
publication_date: 2026-12-25
effective_date: 2026-12-25
public_route: /legal/ro/refund-service-compensation-policy
---

# Coresome — Politica de rambursare și despăgubire pentru serviciu

## 1. Abordare comercială

Coresome nu oferă rambursări nelimitate și nici retragerea la cerere a
creditelor în numerar. Serviciile cumpărate corect și consumate în mod
corespunzător sunt, în principiu, definitive și nerambursabile. Creditele plătite
neutilizate rămân, în mod obișnuit, disponibile pentru utilizare viitoare și nu
devin bani doar pentru că clientul își schimbă decizia.

Această regulă comercială nu limitează drepturile imperative ale consumatorului,
rambursarea impusă de lege, inversarea unei plăți neautorizate sau frauduloase,
corectarea unei erori și nici alte remedii obligatorii. Coresome distinge:

- rambursarea sau corecția obligatorie, cerută de lege, o autoritate,
  regulile de plată sau o eroare verificată;
- restaurarea creditului de serviciu atunci când valoarea prepătită neutilizată
  revine în soldul USD eligibil; și
- rambursarea comercială voluntară, aprobată în scris de un reprezentant
  autorizat Coresome atunci când nu există obligație legală de plată în numerar.

Cele trei categorii sunt evidențiate separat. O singură pierdere nu produce
dublarea remediului.

## 2. Alegerea clientului și credit neutilizat

Dacă clientul nu mai dorește să folosească platforma, poate opri consumul,
termina Instanțele și cere închiderea contului. Oprirea utilizării nu transformă
automat creditul plătit în bani. Creditul poate rămâne pentru o utilizare
eligibilă viitoare, sub rezerva stării contului și a unei rețineri legale.

Dacă clientul a cumpărat prea multe credite, a uitat să oprească o Instanță, a
lăsat calculul inactiv, a ales o configurație nepotrivită ori a copiat o comandă
greșită, Coresome verifică transparent evidența, dar nu rambursează automat în
numerar. Resursele sunt rezervate și pot fi facturate cât aplicația este inactivă.
O schimbare de decizie, un sold neutilizat sau o alegere controlată de client nu
sunt prin ele însele erori de facturare. Drepturile legale rămân aplicabile.

## 3. Defecțiuni tehnice controlate de client

Clientul răspunde, în principiu, pentru codul, scripturile, seturile de date,
configurația modelului, mediul Python, compatibilitatea CUDA, licențele
terților, pachetele neacceptate, porturile expuse, conexiunea Internet, browser și
dispozitivul propriu.

Un job eșuat, eroarea CUDA de memorie, eroarea NCCL cauzată de o topologie
neacceptată, descărcarea eșuată de la un furnizor extern, expirarea codului sau
accesul la o rețea controlată de client nu fac singure Coresome cauza eșecului.
Coresome poate ajuta la diagnostic și corectează orice eroare separată a
platformei identificată în același incident.

## 4. Defecțiuni ale platformei și infrastructurii

Pentru o defecțiune atribuibilă infrastructurii Coresome, Coresome va:

1. identifica Instanța, resursele și intervalele de facturare;
2. examina evenimentele de ciclu de viață, containerele, rețeaua, telemetria
   gazdei, erorile măsurate și informațiile sigure ale clientului, cu acces minim
   la Conținut;
3. separa eroarea platformei de aplicația clientului și de rețeaua externă;
4. stabili perioada reală și dacă există o taxă pentru serviciu nefurnizat;
5. corecta taxa sau restaura creditul plătit eligibil;
6. returna bani unde legea o cere ori aprobarea expresă există; și
7. explica rezultatul fără date confidențiale.

Pregătirea eșuată înainte de `READY` nu se facturează. O pornire eșuată nu
deschide interval GPU. Stop-ul confirmat închide GPU, CPU și RAM. Dacă o pană,
defecțiune GPU, rețea sau pană de control împiedică serviciul după `READY`,
Coresome exclude perioada nefurnizată în măsura în care a fost facturată.
Consumatorul nu trebuie să demonstreze un profit pierdut speculativ.

Serviciul furnizat corect înainte de incident nu se rambursează automat. Un
workload separat reușit nu elimină dreptul la compensație pentru resursa afectată,
iar compensația nu se extinde la utilizarea reușită fără legătură.

## 5. Matricea decizională

| Situație | Tratament inițial | Remediul după verificare |
| --- | --- | --- |
| Clientul nu mai folosește platforma | Fără rambursare automată | Creditul plătit rămâne eligibil; se explică închiderea |
| Prea multe credite cumpărate | Fără rambursare automată | Se păstrează creditul, dacă nu se aprobă voluntar ori legea cere rambursarea |
| Instanță uitată sau inactivă | Taxele rămân dacă măsurarea este corectă | Corecție pentru eroare verificată, fără pierderi speculative |
| Configurație ori aplicație greșită a clientului | Nu este pană Coresome | Asistență și corecția unei erori separate a platformei |
| Eroare Python, CUDA ori model cauzată de client | Nu se compensează ca pană | Identificarea cauzei și corecția doar pentru partea platformei |
| Internetul clientului | Nu este pană Coresome | Fără credit automat; lucrările rămân dacă platforma funcționează |
| Pregătire eșuată înainte de `READY` | Fără taxă de calcul | Se confirmă absența intervalului și se îndepărtează orice taxă greșită |
| Pană de infrastructură Coresome | Se îngheață sau corectează intervalul | Credit plătit ori rambursare obligatorie/aprobată pentru perioada indisponibilă |
| Defecțiune fizică GPU | Se verifică UUID, perioada și oprirea | Corecție pentru intervalul nefurnizat |
| Rețea platformă | Se separă de codul clientului și internetul public | Corecție pentru intervalul afectat |
| Măsurare sau preț greșit | Se păstrează originalul și se calculează diferența | Inversare, credit și corecție de factură |
| Taxă ori credit dublat | Reconciliere idempotentă | Un singur efect corectiv și corecția fiscală necesară |
| Resursă rezervată indisponibilă | Se verifică alternativa oferită și acceptată | Fără taxă pentru serviciul nefurnizat; remediu legal |
| Neconformitate materială digitală | Se păstrează dovezile | Reparare, reducere proporțională sau încetare/rambursare conform legii |
| Încetare definitivă | Notificare legală și oprirea vânzărilor | Rambursarea valorii plătite neutilizate când legea o cere |
| Încetare de către Coresome fără culpa clientului | Se păstrează dovezi | Restaurare sau rambursare pentru serviciul încetat |
| Retragere legală a consumatorului | Se evaluează contractul concret | Reimbursement legal, ținând cont de serviciul furnizat proporțional |
| Fraudă ori plată neautorizată | Se limitează valoarea afectată | Inversare numai după verificarea procesatorului; cooperare cu autoritatea |
| Chargeback | Se oprește consumul valorii disputate | O singură reconciliere a stării finale |
| Credit promoțional expirat | Nu are valoare în numerar | Se aplică expirarea campaniei |

## 6. Retragere și remedii pentru servicii digitale

Dreptul legal de retragere se analizează pentru contractul la distanță concret.
Consumatorul se poate retrage prin funcția online obligatorie ori printr-o
declarație neechivocă transmisă pe un suport durabil, în termenul aplicabil.
Coresome confirmă primirea fără întârziere nejustificată și nu cere motiv
interzis ori obstacole ascunse.

Dacă executarea imediată este cerută în perioada de retragere, Coresome poate
factura partea proporțională furnizată înainte de retragere când legea permite,
numai după solicitarea expresă și confirmarea cerute. Plata ori pornirea unui GPU
nu renunță la dreptul de retragere pentru toate creditele neutilizate. Nu se cere
renunțare pentru conținut digital decât în excepția legală reală.

Remediile pentru lipsa de conformitate, nefurnizare și serviciu digital
defect rămân intacte. Creditul promoțional nu poate înlocui exclusiv un drept
monetar al consumatorului.

## 7. Procedura de soluționare

Clientul scrie la `billing@coresome.eu`, indicând e-mailul contului, ordinul sau
Instanța, intervalul UTC, suma, dovada concisă și remediul cerut, fără parole,
chei ori date complete de card. Coresome poate solicita diagnostice sigure.

Coresome va: înregistra cererea și perioada; separa faptele de ipoteze; cere
informațiile lipsă; aplica matricea; calcula exact din evidențe; compensa numai
perioada verificată; înregistra decizia, suma, tipul remediului și examinatorul;
emite corecțiile fiscale necesare; și explica pasul de revizuire ori calea
externă.

Coresome nu folosește un termen scurt de reclamație pentru a stinge un drept
legal. Solicitarea rezonabilă de dovezi poate fi prelungită pentru a evita o
decizie injustă.

## 8. Dublă compensare

Un incident se compensează o singură dată. Dacă factura este anulată, creditul
restaurat și tot plata este returnată, Coresome reconciliază suprapunerea și
recuperează numai suma vădit duplicată, printr-o procedură proporțională.
Coresome poate respinge o cerere fabricată sau falsă, fără a confisca automat un
sold plătit real.

## 9. Rambursări voluntare

O rambursare voluntară pentru credite plătite neutilizate necesită aprobarea
scrisă a unui reprezentant Coresome. Sunt înregistrate ordinul, suma, cererea,
motivul comercial, limitele procesatorului, tratamentul facturii/notei de credit
și eventuala rambursare anterioară. Coresome nu promite aprobarea tuturor
cererilor.
