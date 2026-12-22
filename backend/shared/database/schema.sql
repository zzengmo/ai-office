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

CREATE TABLE IF NOT EXISTS shops (
    id TEXT PRIMARY KEY REFERENCES projects(project_id),
    name TEXT NOT NULL,
    headline TEXT NOT NULL,
    introduction TEXT NOT NULL,
    showcase INTEGER NOT NULL DEFAULT 0 CHECK (showcase IN (0,1))
);

CREATE TABLE IF NOT EXISTS shop_products (
    id TEXT PRIMARY KEY,
    shop_id TEXT NOT NULL REFERENCES shops(id),
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    price INTEGER NOT NULL CHECK (price >= 0),
    description TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('active','hidden','archived')),
    revision INTEGER NOT NULL DEFAULT 1,
    seed_image TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS shop_products_shop ON shop_products(shop_id, state);

CREATE TABLE IF NOT EXISTS shop_variants (
    id TEXT PRIMARY KEY,
    product_id TEXT NOT NULL REFERENCES shop_products(id),
    color TEXT NOT NULL,
    size TEXT NOT NULL,
    stock INTEGER NOT NULL CHECK (stock >= 0),
    enabled INTEGER NOT NULL CHECK (enabled IN (0,1)),
    UNIQUE(product_id,color,size)
);

CREATE TABLE IF NOT EXISTS shop_images (
    id TEXT PRIMARY KEY,
    product_id TEXT NOT NULL REFERENCES shop_products(id),
    image BLOB NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS shop_images_product ON shop_images(product_id, created_at);

CREATE TABLE IF NOT EXISTS shop_members (
    id TEXT PRIMARY KEY,
    shop_id TEXT NOT NULL REFERENCES shops(id),
    email TEXT,
    name TEXT NOT NULL,
    salt BLOB,
    password_hash BLOB,
    state TEXT NOT NULL CHECK (state IN ('active','suspended','deleted')),
    created_at TEXT NOT NULL,
    UNIQUE(shop_id,email)
);

CREATE TABLE IF NOT EXISTS shop_sessions (
    token_hash TEXT PRIMARY KEY,
    member_id TEXT NOT NULL REFERENCES shop_members(id) ON DELETE CASCADE,
    expires INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS shop_orders (
    id TEXT PRIMARY KEY,
    shop_id TEXT NOT NULL REFERENCES shops(id),
    member_id TEXT NOT NULL REFERENCES shop_members(id),
    request_id TEXT NOT NULL,
    total INTEGER NOT NULL CHECK (total >= 0),
    state TEXT NOT NULL CHECK (state IN ('received','confirmed','shipped','delivered','cancelled')),
    recipient TEXT NOT NULL,
    phone TEXT NOT NULL,
    address TEXT NOT NULL,
    tracking TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE(shop_id, member_id, request_id)
);
CREATE INDEX IF NOT EXISTS shop_orders_shop ON shop_orders(shop_id, created_at);

CREATE TABLE IF NOT EXISTS office_daily_checks (
    project_id TEXT NOT NULL REFERENCES projects(project_id),
    day TEXT NOT NULL,
    checked_at TEXT NOT NULL,
    snapshot TEXT NOT NULL,
    PRIMARY KEY(project_id, day)
);

CREATE TABLE IF NOT EXISTS shop_order_items (
    order_id TEXT NOT NULL REFERENCES shop_orders(id),
    variant_id TEXT NOT NULL REFERENCES shop_variants(id),
    product_name TEXT NOT NULL,
    color TEXT NOT NULL,
    size TEXT NOT NULL,
    unit_price INTEGER NOT NULL CHECK (unit_price >= 0),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    PRIMARY KEY(order_id, variant_id)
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
