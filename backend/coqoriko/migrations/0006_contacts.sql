-- Demandes de contact de la page commerciale « COQORIKO pour votre site » (prospection B2B).
-- Conservées au plus 3 ans (purge automatique), supprimables à la demande depuis la Console.
CREATE TABLE demandes_contact (
    id {pk},
    created_at {float} NOT NULL,
    nom TEXT NOT NULL,
    organisation TEXT NOT NULL,
    email TEXT NOT NULL,
    telephone TEXT NOT NULL DEFAULT '',
    site TEXT NOT NULL DEFAULT '',
    formule TEXT NOT NULL DEFAULT '',
    message TEXT NOT NULL DEFAULT '',
    statut TEXT NOT NULL DEFAULT 'nouvelle'
);
CREATE INDEX idx_demandes_contact_statut ON demandes_contact(statut, created_at);
