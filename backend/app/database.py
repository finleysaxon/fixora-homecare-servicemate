from __future__ import annotations

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .audit_log import pseudonymize, redact_payload


PROCESSING_RECOVERY_GRACE_SECONDS = 30


# ---------------------------------------------------------
# DATABASE LOCATION
# ---------------------------------------------------------

# Project root: fixora-homecare-servicemate/
PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_PATH = Path(
    os.getenv("SERVICEMATE_DATABASE_PATH", str(DATA_DIR / "fixora.db"))
)


# ---------------------------------------------------------
# CONNECTION
# ---------------------------------------------------------

class _ClosingConnection(sqlite3.Connection):
    """Make each ``with get_connection()`` block close its handle."""

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()

def get_connection() -> sqlite3.Connection:
    """Create a database connection with foreign-key support."""
    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=10,
        factory=_ClosingConnection,
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def connection_scope(connection: sqlite3.Connection | None = None):
    """Use a caller-owned transaction, or open/commit an owned connection."""

    if connection is not None:
        yield connection
        return
    with get_connection() as owned:
        yield owned


def current_timestamp() -> str:
    """Return a timezone-aware UTC timestamp."""
    test_now = os.getenv("SERVICEMATE_TEST_NOW")
    if os.getenv("APP_ENV", "").lower() == "test" and test_now:
        parsed = datetime.fromisoformat(test_now)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).isoformat()
    return datetime.now(timezone.utc).isoformat()


def generate_id(prefix: str) -> str:
    """Generate a unique ID for a database record."""
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


# ---------------------------------------------------------
# DATABASE INITIALIZATION
# ---------------------------------------------------------

def initialize_database() -> None:
    """Create all ServiceMate tables and seed synthetic V10 rules."""

    with get_connection() as connection:

        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS customers (
                customer_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT,
                phone TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS repair_requests (
                request_id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                appliance TEXT NOT NULL,
                problem TEXT NOT NULL,
                urgency TEXT NOT NULL,
                description TEXT,
                status TEXT NOT NULL DEFAULT 'Submitted',
                created_at TEXT NOT NULL,
                FOREIGN KEY (customer_id)
                    REFERENCES customers(customer_id)
            );

            CREATE TABLE IF NOT EXISTS appointments (
                appointment_id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                request_id TEXT,
                appointment_date TEXT NOT NULL,
                appointment_time TEXT NOT NULL,
                address TEXT,
                status TEXT NOT NULL DEFAULT 'Booked',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (customer_id)
                    REFERENCES customers(customer_id),
                FOREIGN KEY (request_id)
                    REFERENCES repair_requests(request_id)
            );

            CREATE TABLE IF NOT EXISTS warranty_enquiries (
                enquiry_id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                appliance TEXT NOT NULL,
                serial_number TEXT,
                purchase_date TEXT,
                invoice_reference TEXT,
                status TEXT NOT NULL DEFAULT 'Pending verification',
                result TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (customer_id)
                    REFERENCES customers(customer_id)
            );

            CREATE TABLE IF NOT EXISTS customer_memory (
                memory_id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                memory_key TEXT NOT NULL,
                memory_value TEXT NOT NULL,
                memory_type TEXT NOT NULL DEFAULT 'semantic',
                updated_at TEXT NOT NULL,
                UNIQUE(customer_id, memory_key),
                FOREIGN KEY (customer_id)
                    REFERENCES customers(customer_id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS business_rules (
                rule_id TEXT PRIMARY KEY,
                rule_name TEXT NOT NULL,
                rule_description TEXT NOT NULL,
                rule_value TEXT NOT NULL,
                effective_from TEXT NOT NULL,
                effective_until TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tool_logs (
                log_id TEXT PRIMARY KEY,
                customer_id TEXT,
                tool_name TEXT NOT NULL,
                input_data TEXT,
                output_data TEXT,
                status TEXT NOT NULL,
                error_message TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS idempotency_records (
                idempotency_key TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                operation TEXT NOT NULL,
                result_record_id TEXT,
                created_at TEXT NOT NULL,
                result_json TEXT,
                FOREIGN KEY (customer_id)
                    REFERENCES customers(customer_id)
            );

            CREATE TABLE IF NOT EXISTS pending_actions (
                pending_action_id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                action_type TEXT NOT NULL,
                arguments_json TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                result_json TEXT,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                completed_at TEXT,
                processing_started_at TEXT,
                processing_owner TEXT,
                execution_version INTEGER,
                FOREIGN KEY (customer_id)
                    REFERENCES customers(customer_id)
            );

            CREATE INDEX IF NOT EXISTS idx_pending_actions_customer
                ON pending_actions(customer_id);

            CREATE INDEX IF NOT EXISTS idx_pending_actions_status
                ON pending_actions(status);

            CREATE INDEX IF NOT EXISTS idx_repairs_customer
                ON repair_requests(customer_id);

            CREATE INDEX IF NOT EXISTS idx_appointments_customer
                ON appointments(customer_id);

            CREATE INDEX IF NOT EXISTS idx_warranty_customer
                ON warranty_enquiries(customer_id);

            CREATE INDEX IF NOT EXISTS idx_memory_customer
                ON customer_memory(customer_id);

            CREATE INDEX IF NOT EXISTS idx_rules_dates
                ON business_rules(effective_from, effective_until);
            """
        )

        # Additive migrations keep earlier local SQLite databases readable.
        _ensure_column(connection, "idempotency_records", "result_json", "TEXT")
        _ensure_column(connection, "pending_actions", "processing_started_at", "TEXT")
        _ensure_column(connection, "pending_actions", "processing_owner", "TEXT")
        _ensure_column(connection, "pending_actions", "execution_version", "INTEGER")

        # These are SYNTHETIC demonstration policies for the V10
        # changing-rules challenge. They are not real company policies.
        connection.executemany(
            """
            INSERT OR IGNORE INTO business_rules (
                rule_id,
                rule_name,
                rule_description,
                rule_value,
                effective_from,
                effective_until,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    "RULE-CANCEL-OLD",
                    "appointment_cancellation",
                    "Synthetic old cancellation policy: no cancellation fee.",
                    json.dumps({
                        "fee_inr": 0,
                        "notice_hours": 0
                    }),
                    "2026-01-01",
                    "2026-11-30",
                    current_timestamp(),
                ),
                (
                    "RULE-CANCEL-NEW",
                    "appointment_cancellation",
                    "Synthetic updated cancellation policy: "
                    "a fee applies when cancelling within 24 hours.",
                    json.dumps({
                        "fee_inr": 250,
                        "notice_hours": 24
                    }),
                    "2026-12-01",
                    None,
                    current_timestamp(),
                ),
            ],
        )


def _ensure_column(
    connection: sqlite3.Connection,
    table_name: str,
    column_name: str,
    column_type: str,
) -> None:
    columns = {
        row["name"]
        for row in connection.execute(f"PRAGMA table_info({table_name})")
    }
    if column_name not in columns:
        connection.execute(
            f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}"
        )


# ---------------------------------------------------------
# CUSTOMER RECORDS
# ---------------------------------------------------------

def create_customer(
    name: str,
    email: str | None = None,
    phone: str | None = None,
    customer_id: str | None = None,
) -> str:
    """Create a synthetic customer record and return its ID."""

    if not name.strip():
        raise ValueError("Customer name cannot be empty.")

    customer_id = customer_id or generate_id("CUS")

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO customers (
                customer_id, name, email, phone, created_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (customer_id, name.strip(), email, phone, current_timestamp()),
        )

    return customer_id


def get_customer(customer_id: str) -> dict[str, Any] | None:
    """Retrieve a customer by their ID."""

    with get_connection() as connection:
        row = connection.execute(
            "SELECT * FROM customers WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()

    return dict(row) if row else None


# ---------------------------------------------------------
# REPAIR REQUESTS
# ---------------------------------------------------------

def create_repair_request(
    customer_id: str,
    appliance: str,
    problem: str,
    urgency: str = "Normal",
    description: str | None = None,
    connection: sqlite3.Connection | None = None,
) -> str:
    """Create a repair request for an existing customer."""
    if not appliance.strip() or not problem.strip():
        raise ValueError("Appliance and problem are required.")

    if urgency not in {"Normal", "High", "Emergency"}:
        raise ValueError("Invalid urgency value.")

    request_id = generate_id("REP")

    with connection_scope(connection) as conn:
        customer = conn.execute(
            "SELECT customer_id FROM customers WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()
        if not customer:
            raise ValueError("Customer does not exist.")

        conn.execute(
            """
            INSERT INTO repair_requests (
                request_id, customer_id, appliance, problem,
                urgency, description, status, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, 'Submitted', ?)
            """,
            (
                request_id,
                customer_id,
                appliance.strip(),
                problem.strip(),
                urgency,
                description,
                current_timestamp(),
            ),
        )

    return request_id


def get_customer_repairs(customer_id: str) -> list[dict[str, Any]]:
    """Return repair requests belonging only to this customer."""

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT * FROM repair_requests
            WHERE customer_id = ?
            ORDER BY created_at DESC
            """,
            (customer_id,),
        ).fetchall()

    return [dict(row) for row in rows]


# ---------------------------------------------------------
# APPOINTMENTS
# ---------------------------------------------------------

def create_appointment(
    customer_id: str,
    appointment_date: str,
    appointment_time: str,
    request_id: str | None = None,
    address: str | None = None,
    connection: sqlite3.Connection | None = None,
) -> str:
    """Create an appointment after validating customer ownership."""
    # Validate date format.
    date.fromisoformat(appointment_date)

    appointment_id = generate_id("APT")
    timestamp = current_timestamp()

    with connection_scope(connection) as conn:
        customer = conn.execute(
            "SELECT customer_id FROM customers WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()
        if not customer:
            raise ValueError("Customer does not exist.")

        if request_id:
            request = conn.execute(
                """
                SELECT request_id FROM repair_requests
                WHERE request_id = ? AND customer_id = ?
                """,
                (request_id, customer_id),
            ).fetchone()
            if not request:
                raise ValueError(
                    "Repair request does not belong to this customer."
                )

        conn.execute(
            """
            INSERT INTO appointments (
                appointment_id, customer_id, request_id,
                appointment_date, appointment_time, address,
                status, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, 'Booked', ?, ?)
            """,
            (
                appointment_id,
                customer_id,
                request_id,
                appointment_date,
                appointment_time,
                address,
                timestamp,
                timestamp,
            ),
        )

    return appointment_id


def get_customer_appointments(
    customer_id: str,
) -> list[dict[str, Any]]:
    """Return appointments belonging only to this customer."""

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT * FROM appointments
            WHERE customer_id = ?
            ORDER BY appointment_date, appointment_time
            """,
            (customer_id,),
        ).fetchall()

    return [dict(row) for row in rows]


def reschedule_appointment(
    customer_id: str,
    appointment_id: str,
    appointment_date: str,
    appointment_time: str,
    connection: sqlite3.Connection | None = None,
) -> bool:
    """Update an existing booked appointment belonging to the customer."""

    date.fromisoformat(appointment_date)

    if not appointment_time.strip():
        raise ValueError("Appointment time is required.")

    with connection_scope(connection) as conn:
        cursor = conn.execute(
            """
            UPDATE appointments
            SET appointment_date = ?,
                appointment_time = ?,
                updated_at = ?
            WHERE appointment_id = ?
              AND customer_id = ?
              AND status = 'Booked'
            """,
            (
                appointment_date,
                appointment_time.strip(),
                current_timestamp(),
                appointment_id,
                customer_id,
            ),
        )

    if cursor.rowcount == 0:
        raise ValueError(
            "Appointment not found, not owned by this customer, "
            "or no longer available for rescheduling."
        )

    return True


# ---------------------------------------------------------
# WARRANTY ENQUIRIES
# ---------------------------------------------------------

def create_warranty_enquiry(
    customer_id: str,
    appliance: str,
    serial_number: str | None = None,
    purchase_date: str | None = None,
    invoice_reference: str | None = None,
    connection: sqlite3.Connection | None = None,
) -> str:
    """Record a warranty enquiry for an existing customer."""

    if not appliance.strip():
        raise ValueError("Appliance is required.")

    if purchase_date:
        date.fromisoformat(purchase_date)

    enquiry_id = generate_id("WAR")

    with connection_scope(connection) as conn:
        customer = conn.execute(
            "SELECT customer_id FROM customers WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()
        if not customer:
            raise ValueError("Customer does not exist.")

        conn.execute(
            """
            INSERT INTO warranty_enquiries (
                enquiry_id, customer_id, appliance,
                serial_number, purchase_date, invoice_reference,
                status, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, 'Pending verification', ?)
            """,
            (
                enquiry_id,
                customer_id,
                appliance.strip(),
                serial_number,
                purchase_date,
                invoice_reference,
                current_timestamp(),
            ),
        )

    return enquiry_id


def get_customer_warranty_enquiries(
    customer_id: str,
) -> list[dict[str, Any]]:
    """Return warranty enquiries belonging only to this customer."""

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT * FROM warranty_enquiries
            WHERE customer_id = ?
            ORDER BY created_at DESC
            """,
            (customer_id,),
        ).fetchall()

    return [dict(row) for row in rows]


# ---------------------------------------------------------
# LONG-TERM CUSTOMER MEMORY
# ---------------------------------------------------------

def save_customer_memory(
    customer_id: str,
    memory_key: str,
    memory_value: str,
    memory_type: str = "semantic",
    connection: sqlite3.Connection | None = None,
) -> None:
    """Save or update a customer memory without creating duplicates."""

    with connection_scope(connection) as conn:
        customer = conn.execute(
            "SELECT customer_id FROM customers WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()
        if not customer:
            raise ValueError("Customer does not exist.")

        conn.execute(
            """
            INSERT INTO customer_memory (
                memory_id, customer_id, memory_key,
                memory_value, memory_type, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(customer_id, memory_key)
            DO UPDATE SET
                memory_value = excluded.memory_value,
                memory_type = excluded.memory_type,
                updated_at = excluded.updated_at
            """,
            (
                generate_id("MEM"),
                customer_id,
                memory_key,
                memory_value,
                memory_type,
                current_timestamp(),
            ),
        )


def get_customer_memory(customer_id: str) -> list[dict[str, Any]]:
    """Retrieve all stored memories for a customer."""

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT memory_key, memory_value, memory_type, updated_at
            FROM customer_memory
            WHERE customer_id = ?
            ORDER BY updated_at DESC
            """,
            (customer_id,),
        ).fetchall()

    return [dict(row) for row in rows]


def forget_customer_memory(
    customer_id: str,
    memory_key: str,
    connection: sqlite3.Connection | None = None,
) -> bool:
    """Delete a specific memory belonging to this customer."""

    with connection_scope(connection) as conn:
        cursor = conn.execute(
            """
            DELETE FROM customer_memory
            WHERE customer_id = ? AND memory_key = ?
            """,
            (customer_id, memory_key),
        )

    return cursor.rowcount > 0


# ---------------------------------------------------------
# V10: DATE-BASED BUSINESS RULES
# ---------------------------------------------------------

def get_active_business_rule(
    rule_name: str,
    session_date: str,
    connection: sqlite3.Connection | None = None,
) -> dict[str, Any] | None:
    """
    Return the rule version valid on the supplied session date.
    The date is supplied explicitly so historical sessions can
    be reproduced during evaluation.
    """

    date.fromisoformat(session_date)

    with connection_scope(connection) as conn:
        row = conn.execute(
            """
            SELECT * FROM business_rules
            WHERE rule_name = ?
              AND effective_from <= ?
              AND (
                  effective_until IS NULL
                  OR effective_until >= ?
              )
            ORDER BY effective_from DESC
            LIMIT 1
            """,
            (rule_name, session_date, session_date),
        ).fetchone()

    if not row:
        return None

    result = dict(row)
    result["rule_value"] = json.loads(result["rule_value"])
    return result


# ---------------------------------------------------------
# TOOL EXECUTION LOGGING
# ---------------------------------------------------------

def log_tool_call(
    tool_name: str,
    status: str,
    customer_id: str | None = None,
    input_data: dict[str, Any] | None = None,
    output_data: dict[str, Any] | None = None,
    error_message: str | None = None,
) -> str:
    """Persist privacy-filtered tool inputs, outputs and execution status."""

    log_id = generate_id("LOG")

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO tool_logs (
                log_id, customer_id, tool_name,
                input_data, output_data, status,
                error_message, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                log_id,
                pseudonymize(customer_id),
                tool_name,
                json.dumps(redact_payload(input_data or {})),
                json.dumps(redact_payload(output_data or {})),
                status,
                "Operation failed" if error_message else None,
                current_timestamp(),
            ),
        )

    return log_id


# ---------------------------------------------------------
# PENDING ACTIONS: EXPLICIT CUSTOMER CONFIRMATION
# ---------------------------------------------------------

def create_pending_action(
    customer_id: str,
    action_type: str,
    arguments: dict[str, Any],
    expiry_minutes: int = 15,
) -> str:
    """Store a proposed action until the customer confirms it."""

    if expiry_minutes <= 0:
        raise ValueError("Expiry duration must be positive.")

    pending_action_id = generate_id("PEND")

    now = datetime.now(timezone.utc)
    expires_at = (
        now + timedelta(minutes=expiry_minutes)
    ).isoformat()

    with get_connection() as connection:
        customer = connection.execute(
            "SELECT customer_id FROM customers WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()

        if not customer:
            raise ValueError("Customer does not exist.")

        connection.execute(
            """
            INSERT INTO pending_actions (
                pending_action_id,
                customer_id,
                action_type,
                arguments_json,
                status,
                created_at,
                expires_at
            )
            VALUES (?, ?, ?, ?, 'pending', ?, ?)
            """,
            (
                pending_action_id,
                customer_id,
                action_type,
                json.dumps(arguments),
                now.isoformat(),
                expires_at,
            ),
        )

    return pending_action_id


def get_pending_action(
    pending_action_id: str,
    customer_id: str,
) -> dict[str, Any] | None:
    """Retrieve a pending action belonging to the specified customer."""

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT * FROM pending_actions
            WHERE pending_action_id = ?
              AND customer_id = ?
            """,
            (pending_action_id, customer_id),
        ).fetchone()

    if not row:
        return None

    result = dict(row)
    result["arguments"] = json.loads(result.pop("arguments_json"))

    if result["result_json"]:
        result["result"] = json.loads(result["result_json"])

    return result


def get_active_pending_actions(customer_id: str) -> list[dict[str, Any]]:
    """Recover safe interrupted actions, then return this customer's active queue."""

    with get_connection() as connection:
        processing_ids = [
            row["pending_action_id"]
            for row in connection.execute(
                """
                SELECT pending_action_id FROM pending_actions
                WHERE customer_id = ? AND status = 'processing'
                """,
                (customer_id,),
            ).fetchall()
        ]

    processing_states = {
        pending_action_id: recover_processing_pending_action(
            pending_action_id, customer_id
        )["status"]
        for pending_action_id in processing_ids
    }

    now = current_timestamp()
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT pending_action_id, action_type, arguments_json,
                   status, created_at, expires_at
            FROM pending_actions
            WHERE customer_id = ?
              AND status IN ('pending', 'processing')
              AND (status = 'processing' OR expires_at > ?)
            ORDER BY created_at
            """,
            (customer_id, now),
        ).fetchall()

    active_actions = [
        {
            "pending_action_id": row["pending_action_id"],
            "action_type": row["action_type"],
            "arguments": json.loads(row["arguments_json"]),
            "status": row["status"],
            "created_at": row["created_at"],
            "expires_at": row["expires_at"],
        }
        for row in rows
    ]
    for action in active_actions:
        if processing_states.get(action["pending_action_id"]) == "manual_review":
            action["status"] = "manual_review"
    return active_actions


def reject_pending_action(
    pending_action_id: str,
    customer_id: str,
) -> bool:
    """Atomically reject an action that is still pending."""

    now = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE pending_actions
            SET status = 'cancelled',
                result_json = ?,
                completed_at = ?
            WHERE pending_action_id = ?
              AND customer_id = ?
              AND status = 'pending'
            """,
            (
                json.dumps({
                    "message": "Customer declined the proposed action."
                }),
                now,
                pending_action_id,
                customer_id,
            ),
        )

    return cursor.rowcount == 1



def claim_pending_action(
    pending_action_id: str,
    customer_id: str,
    processing_owner: str | None = None,
) -> bool:
    """Atomically claim an action under the current transactional protocol."""

    now = current_timestamp()
    processing_owner = processing_owner or uuid.uuid4().hex

    with get_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE pending_actions
            SET status = 'processing',
                processing_started_at = ?,
                processing_owner = ?,
                execution_version = 1
            WHERE pending_action_id = ?
              AND customer_id = ?
              AND status = 'pending'
              AND expires_at > ?
            """,
            (
                now,
                processing_owner,
                pending_action_id,
                customer_id,
                now,
            ),
        )

    return cursor.rowcount == 1


def get_action_receipt(
    connection: sqlite3.Connection,
    pending_action_id: str,
) -> dict[str, Any] | None:
    """Read the idempotency receipt associated with one pending action."""

    row = connection.execute(
        """
        SELECT idempotency_key, customer_id, operation,
               result_record_id, result_json, created_at
        FROM idempotency_records
        WHERE idempotency_key = ?
        """,
        (f"pending-action:{pending_action_id}",),
    ).fetchone()
    if not row:
        return None

    receipt = dict(row)
    receipt["result"] = json.loads(receipt["result_json"] or "{}")
    return receipt


def finalize_confirmed_pending_action(
    connection: sqlite3.Connection,
    pending_action_id: str,
    customer_id: str,
    action_type: str,
    processing_owner: str,
    result: dict[str, Any],
) -> bool:
    """Atomically record the operation receipt and confirmed action result."""

    row = connection.execute(
        """
        SELECT status, action_type, execution_version, processing_owner
        FROM pending_actions
        WHERE pending_action_id = ? AND customer_id = ?
        """,
        (pending_action_id, customer_id),
    ).fetchone()
    if (
        not row
        or row["status"] != "processing"
        or row["action_type"] != action_type
        or row["execution_version"] != 1
        or row["processing_owner"] != processing_owner
    ):
        return False

    existing = get_action_receipt(connection, pending_action_id)
    if existing:
        return (
            existing["customer_id"] == customer_id
            and existing["operation"] == action_type
            and existing["result"] == result
        )

    record_id = next(
        (
            result[key]
            for key in ("request_id", "appointment_id", "enquiry_id")
            if isinstance(result.get(key), str)
        ),
        None,
    )
    connection.execute(
        """
        INSERT INTO idempotency_records (
            idempotency_key, customer_id, operation,
            result_record_id, created_at, result_json
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            f"pending-action:{pending_action_id}",
            customer_id,
            action_type,
            record_id,
            current_timestamp(),
            json.dumps(result),
        ),
    )
    cursor = connection.execute(
        """
        UPDATE pending_actions
        SET status = 'confirmed', result_json = ?, completed_at = ?
        WHERE pending_action_id = ?
          AND customer_id = ?
          AND status = 'processing'
          AND processing_owner = ?
          AND execution_version = 1
        """,
        (
            json.dumps(result),
            current_timestamp(),
            pending_action_id,
            customer_id,
            processing_owner,
        ),
    )
    return cursor.rowcount == 1


def recover_processing_pending_action(
    pending_action_id: str,
    customer_id: str,
) -> dict[str, Any]:
    """Reconcile a receipt or safely release a v1 claim after restart.

    Version 1 operations mutate business rows, write their receipt, and mark
    the action confirmed in one SQLite transaction. A processing row without
    a receipt is therefore retryable only when that protocol marker exists.
    Older or malformed processing rows remain locked for manual review.
    """

    with get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            """
            SELECT * FROM pending_actions
            WHERE pending_action_id = ? AND customer_id = ?
            """,
            (pending_action_id, customer_id),
        ).fetchone()
        if not row:
            return {"status": "not_found"}
        if row["status"] != "processing":
            result = json.loads(row["result_json"] or "{}")
            return {"status": row["status"], "result": result}

        receipt = get_action_receipt(connection, pending_action_id)
        if receipt:
            if (
                receipt["customer_id"] != customer_id
                or receipt["operation"] != row["action_type"]
            ):
                return {"status": "manual_review"}
            result_json = json.dumps(receipt["result"])
            connection.execute(
                """
                UPDATE pending_actions
                SET status = 'confirmed', result_json = ?, completed_at = ?
                WHERE pending_action_id = ? AND customer_id = ?
                  AND status = 'processing'
                """,
                (
                    result_json,
                    current_timestamp(),
                    pending_action_id,
                    customer_id,
                ),
            )
            return {"status": "confirmed", "result": receipt["result"]}

        if row["execution_version"] != 1 or not row["processing_owner"]:
            return {"status": "manual_review"}

        try:
            started_at = datetime.fromisoformat(row["processing_started_at"])
            if started_at.tzinfo is None:
                started_at = started_at.replace(tzinfo=timezone.utc)
            now_datetime = datetime.fromisoformat(current_timestamp())
            if now_datetime.tzinfo is None:
                now_datetime = now_datetime.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            return {"status": "manual_review"}

        age_seconds = (now_datetime - started_at).total_seconds()
        if age_seconds < PROCESSING_RECOVERY_GRACE_SECONDS:
            return {"status": "in_progress"}

        now = now_datetime.astimezone(timezone.utc).isoformat()
        expired = row["expires_at"] <= now
        new_status = "expired" if expired else "pending"
        connection.execute(
            """
            UPDATE pending_actions
            SET status = ?, processing_started_at = NULL,
                processing_owner = NULL, execution_version = NULL,
                completed_at = CASE WHEN ? = 'expired' THEN ? ELSE NULL END
            WHERE pending_action_id = ? AND customer_id = ?
              AND status = 'processing' AND execution_version = 1
            """,
            (
                new_status,
                new_status,
                now,
                pending_action_id,
                customer_id,
            ),
        )
        return {"status": "expired" if expired else "retryable"}




def update_pending_action_status(
    pending_action_id: str,
    customer_id: str,
    status: str,
    result: dict[str, Any] | None = None,
    processing_owner: str | None = None,
) -> bool:
    """Finalize an action that has been claimed for execution."""

    allowed_statuses = {
        "confirmed",
        "cancelled",
        "expired",
        "failed",
    }

    if status not in allowed_statuses:
        raise ValueError("Invalid pending-action status.")

    now = datetime.now(timezone.utc).isoformat()

    sql = """
        UPDATE pending_actions
        SET status = ?, result_json = ?, completed_at = ?
        WHERE pending_action_id = ? AND customer_id = ?
          AND status = 'processing'
    """
    values: tuple[Any, ...] = (
        status,
        json.dumps(result) if result is not None else None,
        now,
        pending_action_id,
        customer_id,
    )
    if processing_owner is not None:
        sql += " AND processing_owner = ?"
        values += (processing_owner,)

    with get_connection() as connection:
        cursor = connection.execute(sql, values)

    return cursor.rowcount == 1



# ---------------------------------------------------------
# INITIALIZE WHEN THIS MODULE IS IMPORTED
# ---------------------------------------------------------

initialize_database()
