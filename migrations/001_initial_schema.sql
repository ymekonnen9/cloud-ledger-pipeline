-- Double-entry convention:
--   DEBIT  = negative amount_minor (source account outflow)
--   CREDIT = positive amount_minor (destination account inflow)
-- Every balanced transaction satisfies SUM(amount_minor) = 0.

CREATE TABLE accounts (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    account_code TEXT NOT NULL UNIQUE,
    owner_name TEXT NOT NULL,
    account_type TEXT NOT NULL CHECK (account_type IN ('ASSET', 'LIABILITY', 'REVENUE', 'EXPENSE')),
    currency CHAR(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
    status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'FROZEN', 'CLOSED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (id, currency)
);

CREATE TABLE transactions (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    idempotency_key TEXT NOT NULL UNIQUE,
    payload_hash CHAR(64) NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('RECEIVED', 'POSTED', 'REJECTED', 'REVERSED')),
    currency CHAR(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
    description TEXT,
    rejection_reason TEXT,
    reversal_of_id UUID UNIQUE REFERENCES transactions(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_transactions_status_created_at
    ON transactions (status, created_at);

CREATE TABLE ledger_entries (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    transaction_id UUID NOT NULL REFERENCES transactions(id) ON DELETE RESTRICT,
    account_id UUID NOT NULL,
    currency CHAR(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
    amount_minor BIGINT NOT NULL CHECK (amount_minor <> 0),
    direction TEXT NOT NULL CHECK (direction IN ('DEBIT', 'CREDIT')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT fk_ledger_entries_account_currency
        FOREIGN KEY (account_id, currency)
        REFERENCES accounts (id, currency)
        ON DELETE RESTRICT,
    CONSTRAINT chk_ledger_entries_direction_sign
        CHECK (
            (direction = 'DEBIT' AND amount_minor < 0)
            OR (direction = 'CREDIT' AND amount_minor > 0)
        )
);

CREATE INDEX idx_ledger_entries_transaction_id
    ON ledger_entries (transaction_id);

CREATE INDEX idx_ledger_entries_account_created_at
    ON ledger_entries (account_id, created_at);