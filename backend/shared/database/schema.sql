PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS projects (
    project_id TEXT PRIMARY KEY,
    prompt TEXT NOT NULL,
    selected_candidate_id TEXT,
    selected_idea TEXT,
    target_customer TEXT,
    budget_krw INTEGER CHECK (budget_krw IS NULL OR budget_krw >= 0),
    status TEXT NOT NULL CHECK (
        status IN (
            'discovering',
            'awaiting_confirmation',
            'queued',
            'running',
            'completed',
            'failed'
        )
    ),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    task_id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL REFERENCES projects(project_id),
    task_key TEXT NOT NULL CHECK (
        task_key IN ('discover', 'research', 'strategy', 'finance', 'marketing', 'report')
    ),
    status TEXT NOT NULL CHECK (
        status IN ('queued', 'running', 'completed', 'failed', 'skipped')
    ),
    message TEXT NOT NULL DEFAULT '',
    model_id TEXT,
    reasoning_effort TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT,
    updated_at TEXT NOT NULL,
    UNIQUE (project_id, task_key)
);

CREATE TABLE IF NOT EXISTS results (
    result_id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL UNIQUE REFERENCES tasks(task_id),
    summary TEXT NOT NULL,
    data_json TEXT NOT NULL CHECK (json_valid(data_json)),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS handoff_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL REFERENCES projects(project_id),
    event_type TEXT NOT NULL CHECK (
        event_type IN (
            'task_started',
            'result_saved',
            'handoff',
            'task_failed',
            'project_completed'
        )
    ),
    task_id INTEGER REFERENCES tasks(task_id),
    source_task_id INTEGER REFERENCES tasks(task_id),
    result_id INTEGER REFERENCES results(result_id),
    message TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS model_settings (
    project_id TEXT NOT NULL REFERENCES projects(project_id),
    role TEXT NOT NULL CHECK (role IN ('research', 'strategy', 'finance', 'marketing')),
    model_id TEXT NOT NULL,
    reasoning_effort TEXT,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (project_id, role)
);

CREATE TABLE IF NOT EXISTS usage_logs (
    call_id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL REFERENCES tasks(task_id),
    model_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('completed', 'failed')),
    call_count INTEGER NOT NULL DEFAULT 1 CHECK (call_count >= 1),
    input_tokens INTEGER CHECK (input_tokens IS NULL OR input_tokens >= 0),
    output_tokens INTEGER CHECK (output_tokens IS NULL OR output_tokens >= 0),
    estimated_cost_usd REAL CHECK (estimated_cost_usd IS NULL OR estimated_cost_usd >= 0),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS finance_reviews (
    project_id TEXT PRIMARY KEY REFERENCES projects(project_id),
    state_json TEXT NOT NULL CHECK (json_valid(state_json)),
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS finance_actuals (
    project_id TEXT NOT NULL REFERENCES projects(project_id),
    month TEXT NOT NULL CHECK (month GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]'),
    body_json TEXT NOT NULL CHECK (json_valid(body_json)),
    created_at TEXT NOT NULL,
    PRIMARY KEY (project_id, month)
);

CREATE INDEX IF NOT EXISTS idx_projects_status_created
    ON projects(status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_tasks_project_status
    ON tasks(project_id, status, task_id);
CREATE INDEX IF NOT EXISTS idx_events_project_event
    ON handoff_events(project_id, event_id);
CREATE INDEX IF NOT EXISTS idx_usage_task
    ON usage_logs(task_id);
CREATE INDEX IF NOT EXISTS idx_finance_actuals_project_month
    ON finance_actuals(project_id, month);

PRAGMA user_version = 3;

CREATE TABLE IF NOT EXISTS office_notes (
 project_id TEXT NOT NULL REFERENCES projects(project_id),
 kind TEXT NOT NULL, payload TEXT NOT NULL CHECK(json_valid(payload)),
 PRIMARY KEY(project_id,kind)
);

CREATE TABLE IF NOT EXISTS prototype_versions (
    project_id TEXT NOT NULL REFERENCES projects(project_id),
    version INTEGER NOT NULL,
    payload TEXT NOT NULL CHECK(json_valid(payload)),
    PRIMARY KEY(project_id,version)
);
