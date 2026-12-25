---
document_id: COR-COOK
package_version: commercial-2026-12-25
version: commercial-2026-12-25
language: ro
status: ACTIVE
publication_date: 2026-12-25
effective_date: 2026-12-25
public_route: /legal/ro/cookie-browser-storage-policy
---

# Coresome — Politica privind cookie-urile și stocarea în browser

## 1. Verificare și domeniu

Această politică descrie cookie-urile și stocarea utilizate efectiv de site-ul
Coresome și panoul autentificat, verificate la 25 decembrie 2026 pe baza
antetelor site-ului publicat și a codului aplicației. Pagina publică aplică o
politică de securitate a conținutului cu sursă proprie, iar aplicația nu conține
servicii identificate de analiză, publicitate, atribuire, widget social ori
înregistrare a sesiunii aparținând terților.

## 2. Tehnologii strict necesare

| Nume | Tip | Scop | Durată / control |
| --- | --- | --- | --- |
| `coresome_session` | Cookie propriu | Menține sesiunea autentificată; tokenul este păstrat ca hash pe server | HttpOnly, Secure pe HTTPS, SameSite=Strict; până la 28.800 s, inactivitate 7.200 s |
| `coresome_csrf` | Cookie propriu | Pereche pentru antetul care protejează cererile care modifică datele împotriva CSRF | Nu este HttpOnly pentru că browserul trebuie să trimită antetul; Secure pe HTTPS, SameSite=Strict; durata sesiunii |
| `coresome_ws_<scope>` | Cookie propriu, limitat la implementare și instrument | Autentifică o conexiune scurtă din browser la o singură Instanță și un instrument aprobat | HttpOnly, Secure, SameSite=Strict; revocat la ieșire, Stop, Repornire, Terminare, suspendare, expirare ori defect |
| `coresome_csrf_<scope>` | Cookie propriu, limitat la implementare și instrument | Pereche CSRF pentru sesiunea Spațiului din browser | Secure, SameSite=Strict; aceeași durată |
| Cookie de sesiune Jupyter/aplicație | Cookie propriu pe originea separată a aplicației | Menține sesiunea Jupyter ori a aplicației aprobate | Creat numai în fluxul instrumentului; nu este folosit pentru publicitate sau analiză între site-uri |

Aceste elemente sunt necesare pentru serviciul autentificat cerut în mod expres,
limitarea sesiunii, protecția CSRF, securitatea gateway-ului și prevenirea
accesului între conturi ori origini. Dezactivarea poate împiedica autentificarea
și instrumentele.

## 3. Preferințe

| Cheie | Stocare | Scop | Durată |
| --- | --- | --- | --- |
| `coresome-theme-preference` | `localStorage` | Reține tema deschisă/închisă | Până la ștergere |
| `coresome-theme` | `localStorage` | Compatibilitate pentru tema aplicată | Până la ștergere |
| `coresome-sidebar-collapsed` | `localStorage` | Reține aspectul barei laterale | Până la ștergere |

Aceste valori nu formează un profil publicitar. Site-ul nu afișează un banner
deoarece nu utilizează tehnologii neesențiale identificate de analiză,
publicitate ori urmărire între site-uri. Înainte de adăugarea unei astfel de
tehnologii, Coresome actualizează politica, implementează consimțământul și o
blochează până la acordul valabil.

## 4. Reluarea încărcării fișierelor

File Manager poate păstra în originea autentificată cheia
`coresome-app-upload-ids-v1`. Ea asociază numele, dimensiunea, data modificării
și tipul fișierului cu un identificator aleator pentru reluarea transferurilor
mari. Cheia se șterge după finalizare ori resetare. Clientul care nu dorește să
păstreze metadatele poate șterge stocarea site-ului după transfer.

## 5. Analiză și publicitate

La data verificării nu au fost identificate cookie-uri de analiză, publicitate,
social media, pixeli între site-uri, înregistrare a sesiunii, hărți de căldură,
fonturi ori scripturi terțe. Politica public observată permite sursa proprie
pentru scripturi, stiluri, imagini, fonturi și conexiuni.

Jurnalele serverului și ale proxy-ului pot conține metadate obișnuite de cerere
pentru securitate și fiabilitate, conform Politicii de confidențialitate; ele nu
sunt cookie-uri și nu formează profiluri publicitare.

## 6. Control

Clientul poate șterge cookie-urile și datele site-ului din browser. Ștergerea
totală închide sesiunea și elimină preferințele și identificatorii de reluare.
Ștergerea unui cookie limitat la implementare închide numai sesiunea
instrumentului și nu anulează Instanța ori facturarea; pentru acestea se folosesc
Stop sau Terminare. Blocarea stocării poate face indisponibil accesul, CSRF,
File Manager, tema ori instrumentele browserului. Coresome nu ocolește
controalele de confidențialitate ale browserului.

## 7. Modificări

Orice cookie, stocare locală, analiză, publicitate ori serviciu terț nou este
clasificat și documentat înainte de activare. O versiune nouă înregistrează data
verificării și schimbarea materială.
