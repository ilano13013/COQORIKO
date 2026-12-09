# Déploiement

> Aucun serveur, nom de domaine ou abonnement n'a été acheté. Les scénarios chiffrés ci-dessous
> sont des **ordres de grandeur indicatifs** à vérifier sur les grilles tarifaires en vigueur ;
> toute dépense nécessite l'accord du porteur du projet.

## 1. Installation sur un serveur Linux (Debian 12 / Ubuntu 24.04)

```bash
sudo apt install python3 python3-venv nodejs npm postgresql nginx certbot python3-certbot-nginx
sudo useradd -r -m -d /opt/coqoriko coqoriko
sudo -u coqoriko git clone <dépôt> /opt/coqoriko && cd /opt/coqoriko
sudo -u coqoriko scripts/install.sh

# Base PostgreSQL
sudo -u postgres createuser coqoriko && sudo -u postgres createdb -O coqoriko coqoriko

# Configuration (hors dépôt, lisible par coqoriko uniquement)
sudo install -d -m 750 -o root -g coqoriko /etc/coqoriko
sudo install -m 640 -o root -g coqoriko .env.example /etc/coqoriko/coqoriko.env
#   → COQORIKO_ENV=prod, COQORIKO_DB_URL=postgresql:///coqoriko, COQORIKO_SECRET_KEY=<64 hex>,
#     COQORIKO_PUBLIC_BASE_URL=https://<domaine>, COQORIKO_DATA_DIR=/var/lib/coqoriko
sudo install -d -o coqoriko /var/lib/coqoriko
sudo -u coqoriko env $(cat /etc/coqoriko/coqoriko.env | xargs) .venv/bin/coqoriko migrate
sudo -u coqoriko env $(cat /etc/coqoriko/coqoriko.env | xargs) .venv/bin/coqoriko admin-create <nom> --role admin

# Services
sudo cp deploy/systemd/* /etc/systemd/system/
sudo systemctl enable --now coqoriko-api coqoriko-crawler coqoriko-rank.timer

# Nginx + TLS
sudo cp deploy/nginx/coqoriko.conf /etc/nginx/sites-available/ && sudo ln -s ../sites-available/coqoriko.conf /etc/nginx/sites-enabled/
sudo certbot --nginx -d <domaine>
```

Graines initiales : console → *Robot* → *Graines*, ou `coqoriko crawl --seeds https://… --max-pages 0`.

### Avec Podman
```bash
cd deploy/podman
printf '%s' "$(openssl rand -hex 24)" > pg_password.txt
cp ../../.env.example coqoriko.env   # COQORIKO_ENV=prod, DB_URL=postgresql://coqoriko:<mot de passe>@db/coqoriko …
podman-compose up -d
podman-compose exec app coqoriko migrate
```
Dans ce mode, ajouter l'adresse de la passerelle Podman à `COQORIKO_TRUSTED_PROXIES` pour que la
limitation de débit voie l'IP transmise par Nginx. *(Fichiers fournis, non exécutés dans
l'environnement de développement — à valider lors du premier déploiement.)*

## 2. Sauvegarde et restauration

```bash
deploy/backup.sh                                   # pg_dump -Fc, rétention 14 jours (cron/systemd quotidien)
pg_restore --clean --if-exists -d coqoriko /var/backups/coqoriko/coqoriko-AAAAMMJJ-HHMM.dump
```
Procédure testée : sauvegarde puis restauration dans une base vierge, nombre de documents identique.
Avec SQLite : `coqoriko backup` (API de sauvegarde à chaud de SQLite) ou console → *Admin* → *Sauvegarde*.
Conserver une copie hors du serveur (second hébergeur français, chiffrée).

## 3. Mise à jour
```bash
cd /opt/coqoriko && sudo -u coqoriko git pull && sudo -u coqoriko scripts/install.sh
sudo systemctl restart coqoriko-api coqoriko-crawler
```
Les migrations sont idempotentes et appliquées par `migrate`.

## 4. Scénarios d'hébergement

Hébergeurs français ou européens envisageables : OVHcloud (Roubaix), Scaleway (Paris),
Clever Cloud (Nantes), Infomaniak (Suisse), Hetzner (Allemagne). Les capacités sont estimées à
partir des mesures de [BENCHMARK.md](BENCHMARK.md) — voir §« Projection » — et doivent être
confirmées par un test réel.

| Budget / mois | Matériel type | Capacité d'index estimée | Usage visé |
|---|---|---|---|
| **0 €** | Poste personnel / serveur existant ; SQLite, index natif | ≤ 50 000 pages (**mesuré** : P95 205 ms sur corpus synthétique) | Développement, démonstration, corpus thématique |
| **≈ 20 €** | VPS 4 vCPU, 8 Go, 160 Go SSD ; PostgreSQL | ≈ 100 000–300 000 pages (≈ 22–65 Go) ; à confirmer pour la latence | Pilote public restreint |
| **≈ 50 €** | Serveur dédié d'entrée de gamme 8 cœurs, 32 Go, 2×500 Go NVMe | ≈ 1 M pages (≈ 200 Go mesurés/extrapolés ; ≈ 100 Go après optimisation des liens) **avec moteur d'index dédié** | Premier service ouvert, robot continu |
| **≈ 100 €** | Dédié 8–16 cœurs, 64 Go, 2×1 To NVMe | 2–5 M pages | Service régional / thématique |
| **≈ 500 €** | 3 à 5 serveurs : base, index, robots, IA (GPU d'entrée de gamme) | 10–30 M pages | Moteur national spécialisé |
| **≈ 1 000 €** | 8 à 10 serveurs, réplication, GPU pour l'IA générative | 50–100 M pages | Moteur généraliste francophone de première génération |

Mesures disponibles : 50 000 documents synthétiques (latence) et 1 088 pages réelles (≈ 129 Ko par page
indexée, P95 ≈ 250–350 ms selon la charge de la machine). Les lignes suivantes sont des extrapolations à confirmer.

Pour mémoire, un moteur généraliste mondial indexe des centaines de milliards de pages ; COQORIKO
doit d'abord viser l'excellence sur le web francophone utile.

## 5. Check-list de production
- [ ] `COQORIKO_ENV=prod`, `COQORIKO_SECRET_KEY` aléatoire, `.env` non versionné, permissions 640.
- [ ] HTTPS seul (HSTS), `COOKIE_SECURE` actif (automatique en prod).
- [ ] MFA activé pour tous les comptes ; compte `admin` nominatif.
- [ ] Journaux Nginx sans IP ni requêtes (format `coqoriko_noip`).
- [ ] Sauvegardes quotidiennes testées par une restauration.
- [ ] Pages légales complétées et validées (éditeur, hébergeur, DPO/contact).
- [ ] Page `/robot` accessible ; adresse de contact pour les webmasters fonctionnelle.
