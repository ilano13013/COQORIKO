-- COQORIKO — schéma initial (compatible SQLite et PostgreSQL)
-- Les dates sont stockées en secondes depuis l'époque Unix (UTC).

CREATE TABLE documents (
    id {pk},
    url TEXT NOT NULL UNIQUE,
    canonical_url TEXT,
    domain TEXT NOT NULL,
    title TEXT,
    description TEXT,
    content TEXT,
    lang TEXT,
    country TEXT,
    published_at {float},
    modified_at {float},
    crawled_at {float},
    indexed_at {float},
    content_type TEXT,
    category TEXT,
    keywords TEXT,
    headings TEXT,
    images TEXT,
    videos TEXT,
    structured TEXT,
    outlinks_count INTEGER DEFAULT 0,
    inlinks_count INTEGER DEFAULT 0,
    content_hash TEXT,
    simhash {bigint},
    authority {float} DEFAULT 0,
    quality {float} DEFAULT 0.5,
    spam_score {float} DEFAULT 0,
    len_title INTEGER DEFAULT 0,
    len_desc INTEGER DEFAULT 0,
    len_body INTEGER DEFAULT 0,
    len_url INTEGER DEFAULT 0,
    len_anchor INTEGER DEFAULT 0,
    nosnippet INTEGER DEFAULT 0,
    http_status INTEGER,
    etag TEXT,
    last_modified TEXT,
    word_count INTEGER DEFAULT 0
);
CREATE INDEX idx_documents_domain ON documents(domain);
CREATE INDEX idx_documents_hash ON documents(content_hash);
CREATE INDEX idx_documents_canonical ON documents(canonical_url);
CREATE INDEX idx_documents_published ON documents(published_at);

-- Listes inversées : un enregistrement par (terme, document) avec fréquences par champ.
-- "impact" est un score statique précalculé permettant de lire les listes par impact décroissant.
CREATE TABLE postings (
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
);
CREATE INDEX idx_postings_term_impact ON postings(term, impact DESC);
CREATE INDEX idx_postings_doc ON postings(doc_id);

CREATE TABLE terms (
    term TEXT PRIMARY KEY,
    df INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE index_stats (
    key TEXT PRIMARY KEY,
    value {float} NOT NULL DEFAULT 0
);

-- Empreintes simhash découpées en 4 bandes de 16 bits pour la détection de quasi-doublons.
CREATE TABLE simhash_bands (
    band INTEGER NOT NULL,
    value INTEGER NOT NULL,
    doc_id {bigint} NOT NULL,
    PRIMARY KEY (band, value, doc_id)
);
CREATE INDEX idx_simhash_doc ON simhash_bands(doc_id);

CREATE TABLE links (
    src_doc_id {bigint} NOT NULL,
    dst_url TEXT NOT NULL,
    anchor TEXT,
    nofollow INTEGER DEFAULT 0,
    internal INTEGER DEFAULT 0,
    PRIMARY KEY (src_doc_id, dst_url)
);
CREATE INDEX idx_links_dst ON links(dst_url);

CREATE TABLE images (
    id {pk},
    doc_id {bigint} NOT NULL,
    url TEXT NOT NULL,
    alt TEXT,
    width INTEGER,
    height INTEGER,
    UNIQUE (doc_id, url)
);
CREATE INDEX idx_images_doc ON images(doc_id);

-- File d'attente persistante du robot (frontière d'exploration)
CREATE TABLE frontier (
    url TEXT PRIMARY KEY,
    domain TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'page',
    status TEXT NOT NULL DEFAULT 'pending',
    priority {float} NOT NULL DEFAULT 0.5,
    depth INTEGER NOT NULL DEFAULT 0,
    next_fetch_at {float} NOT NULL DEFAULT 0,
    attempts INTEGER NOT NULL DEFAULT 0,
    last_status INTEGER,
    last_error TEXT,
    last_fetched_at {float},
    discovered_at {float},
    source TEXT,
    change_count INTEGER NOT NULL DEFAULT 0,
    fetch_count INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX idx_frontier_sched ON frontier(status, next_fetch_at, priority);
CREATE INDEX idx_frontier_domain ON frontier(domain);

CREATE TABLE domains (
    domain TEXT PRIMARY KEY,
    robots_txt TEXT,
    robots_status INTEGER,
    robots_fetched_at {float},
    crawl_delay {float},
    excluded INTEGER NOT NULL DEFAULT 0,
    priority {float} NOT NULL DEFAULT 0.5,
    favicon {blob},
    favicon_type TEXT,
    favicon_fetched_at {float},
    host_rank {float} DEFAULT 0,
    created_at {float}
);

CREATE TABLE crawl_log (
    id {pk},
    ts {float} NOT NULL,
    url TEXT NOT NULL,
    status INTEGER,
    outcome TEXT,
    bytes INTEGER DEFAULT 0,
    ms INTEGER DEFAULT 0,
    error TEXT
);
CREATE INDEX idx_crawl_log_ts ON crawl_log(ts);

-- Statistiques de recherche agrégées par heure (aucune requête brute n'est conservée)
CREATE TABLE search_stats (
    hour {bigint} PRIMARY KEY,
    searches INTEGER NOT NULL DEFAULT 0,
    zero_results INTEGER NOT NULL DEFAULT 0,
    total_ms {float} NOT NULL DEFAULT 0,
    histogram TEXT
);

CREATE TABLE reports (
    id {pk},
    created_at {float} NOT NULL,
    url TEXT NOT NULL,
    reason TEXT NOT NULL,
    comment TEXT,
    status TEXT NOT NULL DEFAULT 'open'
);

CREATE TABLE removal_requests (
    id {pk},
    created_at {float} NOT NULL,
    url TEXT NOT NULL,
    requester_email TEXT,
    legal_basis TEXT,
    details TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    resolved_at {float},
    resolution TEXT
);

CREATE TABLE url_blocklist (
    url TEXT PRIMARY KEY,
    reason TEXT,
    created_at {float}
);

CREATE TABLE admin_users (
    id {pk},
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    totp_secret TEXT,
    role TEXT NOT NULL DEFAULT 'admin',
    created_at {float},
    failed_logins INTEGER NOT NULL DEFAULT 0,
    locked_until {float} DEFAULT 0,
    last_login_at {float}
);

CREATE TABLE sessions (
    token_hash TEXT PRIMARY KEY,
    user_id {bigint} NOT NULL,
    csrf_token TEXT NOT NULL,
    created_at {float} NOT NULL,
    expires_at {float} NOT NULL
);

CREATE TABLE audit_log (
    id {pk},
    ts {float} NOT NULL,
    username TEXT,
    action TEXT NOT NULL,
    detail TEXT
);
CREATE INDEX idx_audit_ts ON audit_log(ts);

CREATE TABLE settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at {float}
);
