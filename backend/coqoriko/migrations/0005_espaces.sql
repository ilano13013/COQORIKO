-- « Moteur pour votre site » : espaces clients. Chaque espace limite la recherche à ses domaines
-- et compte ses recherches par mois (facturation, quotas). Aucune donnée sur les visiteurs.
CREATE TABLE espaces (
    id {pk},
    cle TEXT NOT NULL UNIQUE,
    nom TEXT NOT NULL,
    domaines TEXT NOT NULL,
    origines TEXT NOT NULL DEFAULT '',
    couleur TEXT NOT NULL DEFAULT '#002395',
    quota_mensuel INTEGER,
    actif INTEGER NOT NULL DEFAULT 1,
    created_at {float} NOT NULL
);
CREATE TABLE espaces_usage (
    espace_id {bigint} NOT NULL REFERENCES espaces(id) ON DELETE CASCADE,
    mois TEXT NOT NULL,
    recherches {bigint} NOT NULL DEFAULT 0,
    PRIMARY KEY (espace_id, mois)
);
