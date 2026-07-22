-- Raw SQL schema for the sales prospecting agent.
-- Equivalent to running `python -c "from db.database import init_db; init_db()"`.

CREATE TABLE IF NOT EXISTS prospects (
    id                  SERIAL PRIMARY KEY,
    name                VARCHAR(255) NOT NULL,
    title               VARCHAR(255),
    company             VARCHAR(255) NOT NULL,
    company_website     VARCHAR(512),
    linkedin_url        VARCHAR(512),
    contact_email       VARCHAR(255),

    research_summary    TEXT,
    pain_points         JSONB DEFAULT '[]'::jsonb,
    talking_points      JSONB DEFAULT '[]'::jsonb,
    sources             JSONB DEFAULT '[]'::jsonb,

    status              VARCHAR(50) DEFAULT 'pending',
    error_message       TEXT,
    batch_job_id        VARCHAR(64),

    created_at          TIMESTAMP DEFAULT NOW(),
    updated_at          TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_prospects_batch_job_id ON prospects (batch_job_id);
CREATE INDEX IF NOT EXISTS idx_prospects_status ON prospects (status);

CREATE TABLE IF NOT EXISTS email_drafts (
    id              SERIAL PRIMARY KEY,
    prospect_id     INTEGER NOT NULL UNIQUE REFERENCES prospects(id) ON DELETE CASCADE,
    subject         VARCHAR(500),
    body            TEXT,
    created_at      TIMESTAMP DEFAULT NOW()
);
