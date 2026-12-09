-- Listes inversées rangées par (terme, impact) : la lecture « meilleurs documents d'un terme » devient un
-- parcours de la clé primaire, et l'index (term, impact) disparaît (une copie de moins des postings).
-- Les postings ne sont jamais lus par (terme, document) ; l'unicité est garantie par la mise à jour
-- (suppression des postings d'un document avant réinsertion).
CREATE TABLE postings_new (
    term TEXT NOT NULL,
    doc_id {bigint} NOT NULL,
    tf_title INTEGER DEFAULT 0,
    tf_desc INTEGER DEFAULT 0,
    tf_body INTEGER DEFAULT 0,
    tf_url INTEGER DEFAULT 0,
    tf_anchor INTEGER DEFAULT 0,
    first_pos INTEGER DEFAULT 0,
    impact {float} DEFAULT 0,
    PRIMARY KEY (term, impact, doc_id)
) {without_rowid};
INSERT INTO postings_new SELECT term, doc_id, tf_title, tf_desc, tf_body, tf_url, tf_anchor, first_pos, impact FROM postings;
DROP TABLE postings;
ALTER TABLE postings_new RENAME TO postings;
CREATE INDEX idx_postings_doc ON postings(doc_id);
