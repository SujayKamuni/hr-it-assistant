-- Synthetic records for an empty demo database. Run once as the owner.
CREATE SCHEMA hr;
CREATE TABLE hr.leave_balances (
    employee_id text PRIMARY KEY CHECK (employee_id ~ '^E[0-9]{3,}$'),
    remaining_days integer NOT NULL CHECK (remaining_days >= 0),
    as_of date NOT NULL
);
INSERT INTO hr.leave_balances VALUES
    ('E101', 0, DATE '2026-12-01'),
    ('E102', 8, DATE '2026-12-01'),
    ('E103', 3, DATE '2026-12-01');

ALTER TABLE hr.leave_balances ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_balance ON hr.leave_balances FOR SELECT
    USING (current_user = 'hr_' || lower(employee_id));

CREATE ROLE hr_e102 LOGIN;
GRANT USAGE ON SCHEMA hr TO hr_e102;
GRANT SELECT ON hr.leave_balances TO hr_e102;
