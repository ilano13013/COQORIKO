-- Compactage du graphe de liens et des listes inversées (mesuré sur l'index réel : 43 % de la base
-- servait à stocker trois fois les URL de destination des liens).
-- * links : la destination est indexée par une empreinte 64 bits (dst_hash), l'URL n'est stockée qu'une fois.
-- * SQLite : tables WITHOUT ROWID (la clé primaire est la table : une copie de moins).
{create_urlhash_fn}

CREATE TABLE links_new (
    src_doc_id {bigint} NOT NULL,
    dst_hash {bigint} NOT NULL,
    dst_url TEXT NOT NULL,
    anchor TEXT,
    nofollow INTEGER DEFAULT 0,
    internal INTEGER DEFAULT 0,
    PRIMARY KEY (src_doc_id, dst_hash)
) {without_rowid};
INSERT INTO links_new(src_doc_id, dst_hash, dst_url, anchor, nofollow, internal)
    SELECT src_doc_id, coq_urlhash(dst_url), dst_url, anchor, nofollow, internal FROM links WHERE 1 = 1
    ON CONFLICT DO NOTHING;
DROP TABLE links;
ALTER TABLE links_new RENAME TO links;
CREATE INDEX idx_links_dst_hash ON links(dst_hash);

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
    PRIMARY KEY (term, doc_id)
) {without_rowid};
INSERT INTO postings_new SELECT term, doc_id, tf_title, tf_desc, tf_body, tf_url, tf_anchor, first_pos, impact FROM postings;
DROP TABLE postings;
ALTER TABLE postings_new RENAME TO postings;
CREATE INDEX idx_postings_term_impact ON postings(term, impact DESC);
CREATE INDEX idx_postings_doc ON postings(doc_id);
