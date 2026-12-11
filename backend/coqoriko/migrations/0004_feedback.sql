-- Avis du mode essai : jugements portés sur les résultats par la personne qui teste COQORIKO sur son ordinateur.
-- kind = 'result' (un résultat jugé bon, moyen ou KO) ou 'missing' (une page qui aurait dû sortir).
CREATE TABLE feedback (
    id {pk},
    created_at {float} NOT NULL,
    query TEXT NOT NULL,
    kind TEXT NOT NULL,
    url TEXT NOT NULL,
    rank INTEGER,
    grade INTEGER,
    comment TEXT
);
CREATE INDEX idx_feedback_query ON feedback(query);
