# Sécurité

## Signaler une vulnérabilité
Écrire à l'adresse de sécurité du projet (à définir par le porteur ; `contact@coqoriko.example` est
un exemple). Ne pas ouvrir de ticket public. Accusé de réception visé sous 72 h.

## Mesures en place (V1.0) — module *Shield*

| Menace | Mesure | Test |
|---|---|---|
| Injection SQL | Requêtes paramétrées partout ; aucun SQL construit à partir d'entrées utilisateur (les clauses `IN` sont générées avec des placeholders) | revue + tests API |
| XSS | Aucun HTML produit côté serveur pour les extraits (segments `{t, h}` rendus par Vue) ; CSP stricte `default-src 'self'` ; pas de `v-html` | test API |
| CSRF | Cookie de session `HttpOnly; SameSite=Strict` (+ `Secure` en prod) **et** jeton CSRF en en-tête pour toute écriture | test API |
| SSRF (robot) | Seuls http/https et ports autorisés ; résolution DNS contrôlée (`GuardedResolver`) refusant les adresses privées, locales, de lien local, multicast, réservées — y compris après redirection (anti DNS rebinding) ; les URL refusées n'entrent jamais en file | tests unitaires + pipeline |
| Force brute | scrypt (n=2¹⁵), verrouillage 15 min après 5 échecs, MFA TOTP (RFC 6238) obligatoire par défaut | tests |
| Abus de l'API | Limitation de débit par IP (clé HMAC, IP jamais stockée), Nginx `limit_req` en complément | test |
| Élévation de privilèges | Rôles `viewer` < `operator` < `admin` vérifiés côté serveur sur chaque route | test |
| Injection de prompt (AI) | Les pages sont des données non fiables : motifs d'instructions neutralisés, consignes système fixes, citations vérifiées (une citation inexistante est retirée) | test |
| Traçabilité | Journal d'audit de toutes les actions d'administration | test |
| Secrets | Aucun secret dans le dépôt ; `COQORIKO_SECRET_KEY` obligatoire en prod ; `COQORIKO_ALLOW_PRIVATE_HOSTS` refusé en prod | test |
| En-têtes | CSP, `X-Content-Type-Options`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, `Permissions-Policy`, HSTS (Nginx) | test API |

## Limites connues
- La limitation de débit est en mémoire (un seul processus) ; un déploiement multi-processus
  nécessitera Valkey (prévu, non implémenté).
- Pas encore d'audit de sécurité externe ni de test d'intrusion.
- Les dépendances doivent être surveillées (`pip-audit`, `npm audit`) — non automatisé en V1.
