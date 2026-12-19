CREATE TABLE support_tickets (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    deployment_id TEXT REFERENCES deployments(id) ON DELETE SET NULL,
    subject TEXT NOT NULL,
    category TEXT NOT NULL CHECK (
        category IN (
            'technical_issue',
            'deployment_issue',
            'billing',
            'account_security',
            'general_inquiry'
        )
    ),
    description TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (
        status IN (
            'OPEN',
            'WAITING_FOR_SUPPORT',
            'WAITING_FOR_CUSTOMER',
            'RESOLVED',
            'CLOSED'
        )
    ),
    assigned_to_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    customer_unread INTEGER NOT NULL DEFAULT 0 CHECK (customer_unread >= 0),
    admin_unread INTEGER NOT NULL DEFAULT 1 CHECK (admin_unread >= 0),
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    last_customer_message_at REAL,
    last_support_message_at REAL,
    closed_at REAL
);

CREATE INDEX idx_support_tickets_user
ON support_tickets(user_id, updated_at DESC);

CREATE INDEX idx_support_tickets_status
ON support_tickets(status, updated_at DESC);

CREATE INDEX idx_support_tickets_assignment
ON support_tickets(assigned_to_user_id, status, updated_at DESC);

CREATE TABLE support_messages (
    id TEXT PRIMARY KEY,
    ticket_id TEXT NOT NULL REFERENCES support_tickets(id) ON DELETE CASCADE,
    author_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    author_role TEXT NOT NULL CHECK (
        author_role IN ('customer', 'admin', 'system')
    ),
    body TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE INDEX idx_support_messages_ticket
ON support_messages(ticket_id, created_at, id);

CREATE TABLE support_rate_limits (
    key TEXT PRIMARY KEY,
    attempts INTEGER NOT NULL,
    window_started_at REAL NOT NULL,
    blocked_until REAL
);
