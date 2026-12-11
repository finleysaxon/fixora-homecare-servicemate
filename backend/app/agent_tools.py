
from __future__ import annotations

from datetime import date, datetime, time, timedelta
import sqlite3
from typing import Any

from . import database as db

def _current_datetime() -> datetime:
    """Return the current local time for cancellation checks."""
    return datetime.now().replace(microsecond=0)


def _get_appointment_start_datetime(
    appointment_date: str,
    appointment_time: str,
) -> datetime:
    """Parse the appointment date and its starting time."""

    normalized_time = appointment_time.strip()

    for separator in (" to ", " – ", " — ", " - ", "-"):
        if separator in normalized_time:
            start_time = normalized_time.split(separator, 1)[0].strip()
            break
    else:
        start_time = normalized_time.strip()

    time_formats = (
        "%I:%M %p",
        "%I %p",
    )

    parsed_time = None

    for time_format in time_formats:
        try:
            parsed_time = datetime.strptime(
                start_time,
                time_format
            ).time()
            break
        except ValueError:
            continue

    if parsed_time is None:
        raise ValueError(
            f"Unsupported appointment time format: {appointment_time}"
        )

    parsed_date = date.fromisoformat(appointment_date)

    return datetime.combine(parsed_date, parsed_time)


# =========================================================
# CUSTOMER TOOLS
# =========================================================

def lookup_customer(customer_id: str) -> dict[str, Any]:
    """Retrieve the current customer's profile."""

    customer = db.get_customer(customer_id)

    if not customer:
        return {
            "success": False,
            "message": "Customer not found."
        }

    return {
        "success": True,
        "customer": customer
    }


def get_customer_overview(customer_id: str) -> dict[str, Any]:
    """Retrieve the current customer's repairs, appointments and warranty enquiries."""

    customer = db.get_customer(customer_id)

    if not customer:
        return {
            "success": False,
            "message": "Customer not found."
        }

    return {
        "success": True,
        "customer": customer,
        "repair_requests": db.get_customer_repairs(customer_id),
        "appointments": db.get_customer_appointments(customer_id),
        "warranty_enquiries": db.get_customer_warranty_enquiries(
            customer_id
        ),
        "memories": db.get_customer_memory(customer_id)
    }


# =========================================================
# APPLIANCE REPAIR TOOLS
# =========================================================

def create_repair_request(
    customer_id: str,
    appliance: str,
    problem: str,
    urgency: str = "Normal",
    description: str | None = None,
    customer_confirmed: bool = False,
    _connection: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """
    Create a repair request only after explicit customer confirmation.
    """

    if not customer_confirmed:
        return {
            "success": False,
            "confirmation_required": True,
            "message": (
                "Please obtain the customer's confirmation "
                "before submitting this repair request."
            ),
            "proposed_action": {
                "appliance": appliance,
                "problem": problem,
                "urgency": urgency,
                "description": description
            }
        }

    try:
        request_id = db.create_repair_request(
            customer_id=customer_id,
            appliance=appliance,
            problem=problem,
            urgency=urgency,
            description=description,
            connection=_connection,
        )

        result = {
            "success": True,
            "request_id": request_id,
            "status": "Submitted",
            "message": "Repair request successfully created."
        }

        if _connection is None:
            db.log_tool_call(
                tool_name="create_repair_request",
                customer_id=customer_id,
                status="success",
                input_data={
                    "appliance": appliance,
                    "problem": problem,
                    "urgency": urgency,
                },
                output_data=result,
            )

        return result

    except Exception as error:
        if _connection is None:
            db.log_tool_call(
                tool_name="create_repair_request",
                customer_id=customer_id,
                status="failed",
                input_data={
                    "appliance": appliance,
                    "problem": problem,
                },
                error_message=type(error).__name__
            )

        return {
            "success": False,
            "message": "The repair request could not be created."
        }


def get_repair_requests(customer_id: str) -> dict[str, Any]:
    """Retrieve repair requests belonging to the current customer."""

    customer = db.get_customer(customer_id)

    if not customer:
        return {
            "success": False,
            "message": "Customer not found."
        }

    return {
        "success": True,
        "repair_requests": db.get_customer_repairs(customer_id)
    }


# =========================================================
# APPOINTMENT TOOLS
# =========================================================

def get_appointments(customer_id: str) -> dict[str, Any]:
    """Retrieve appointments belonging to the current customer."""

    customer = db.get_customer(customer_id)

    if not customer:
        return {
            "success": False,
            "message": "Customer not found."
        }

    return {
        "success": True,
        "appointments": db.get_customer_appointments(customer_id)
    }


def book_appointment(
    customer_id: str,
    appointment_date: str,
    appointment_time: str,
    request_id: str | None = None,
    address: str | None = None,
    customer_confirmed: bool = False,
    _connection: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Book an appointment only after customer confirmation."""

    proposed_appointment = {
        "appointment_date": appointment_date,
        "appointment_time": appointment_time,
        "request_id": request_id,
        "address": address
    }

    if not customer_confirmed:
        return {
            "success": False,
            "confirmation_required": True,
            "message": "Customer confirmation is required before booking.",
            "proposed_action": proposed_appointment
        }

    try:
        appointment_id = db.create_appointment(
            customer_id=customer_id,
            appointment_date=appointment_date,
            appointment_time=appointment_time,
            request_id=request_id,
            address=address,
            connection=_connection,
        )

        result = {
            "success": True,
            "appointment_id": appointment_id,
            "status": "Booked",
            "message": "Appointment successfully booked."
        }

        if _connection is None:
            db.log_tool_call(
                tool_name="book_appointment",
                customer_id=customer_id,
                status="success",
                input_data=proposed_appointment,
                output_data=result,
            )

        return result

    except Exception as error:
        if _connection is None:
            db.log_tool_call(
                tool_name="book_appointment",
                customer_id=customer_id,
                status="failed",
                input_data=proposed_appointment,
                error_message=type(error).__name__
            )

        return {
            "success": False,
            "message": "The appointment could not be booked."
        }



def cancel_appointment(
    customer_id: str,
    appointment_id: str,
    session_date: str,
    customer_confirmed: bool = False,
    _connection: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """
    Apply the cancellation policy effective on session_date.
    Enforce the required notice period before cancellation.
    Cancellation requires explicit customer confirmation.
    """

    try:
        policy_date = date.fromisoformat(session_date)

        with db.connection_scope(_connection) as connection:
            appointment = connection.execute(
                """
                SELECT * FROM appointments
                WHERE appointment_id = ?
                  AND customer_id = ?
                """,
                (appointment_id, customer_id)
            ).fetchone()

            if not appointment:
                return {
                    "success": False,
                    "message": "Appointment not found."
                }

            if appointment["status"] == "Cancelled":
                return {
                    "success": False,
                    "message": "Appointment is already cancelled."
                }

            rule = db.get_active_business_rule(
                "appointment_cancellation",
                policy_date.isoformat(),
                connection=connection,
            )

            if not rule:
                return {
                    "success": False,
                    "message": (
                        "No active cancellation policy was found "
                        "for this date."
                    )
                }

            policy_fee = rule["rule_value"]["fee_inr"]
            fee_window_hours = rule["rule_value"]["notice_hours"]

            appointment_datetime = _get_appointment_start_datetime(
                appointment["appointment_date"],
                appointment["appointment_time"]
            )

            current_datetime = _current_datetime()
            hours_remaining = (
                appointment_datetime - current_datetime
            ).total_seconds() / 3600

            if hours_remaining <= 0:
                return {
                    "success": False,
                    "message": "This appointment has already started or passed."
                }

            # The active policy's notice window is inclusive: at exactly
            # 24 hours the fee applies; with more notice, the fee is zero.
            fee = (
                policy_fee
                if 0 < hours_remaining <= fee_window_hours
                else 0
            )

            proposal = {
                "appointment_id": appointment_id,
                "appointment_date": appointment["appointment_date"],
                "appointment_time": appointment["appointment_time"],
                "session_date": session_date,
                "cancellation_fee_inr": fee,
                "fee_window_hours": fee_window_hours,
                "hours_remaining": round(hours_remaining, 2),
                "rule_id": rule["rule_id"]
            }

            if not customer_confirmed:
                return {
                    "success": False,
                    "confirmation_required": True,
                    "message": (
                        "Please explain the applicable cancellation "
                        "fee and policy, then obtain customer confirmation."
                    ),
                    "proposed_action": proposal
                }

            connection.execute(
                """
                UPDATE appointments
                SET status = 'Cancelled',
                    updated_at = ?
                WHERE appointment_id = ?
                  AND customer_id = ?
                """,
                (
                    db.current_timestamp(),
                    appointment_id,
                    customer_id
                )
            )

        result = {
            "success": True,
            "message": "Appointment cancelled successfully.",
            "cancellation_fee_inr": fee,
            "fee_window_hours": fee_window_hours,
            "hours_remaining": round(hours_remaining, 2),
            "rule_id": rule["rule_id"]
        }

        if _connection is None:
            db.log_tool_call(
                tool_name="cancel_appointment",
                customer_id=customer_id,
                status="success",
                input_data=proposal,
                output_data=result,
            )

        return result

    except Exception as error:
        if _connection is None:
            db.log_tool_call(
                tool_name="cancel_appointment",
                customer_id=customer_id,
                status="failed",
                input_data={
                    "appointment_id": appointment_id,
                    "session_date": session_date,
                },
                error_message=type(error).__name__
            )

        return {
            "success": False,
            "message": "The appointment could not be cancelled."
        }



def reschedule_appointment(
    customer_id: str,
    appointment_id: str,
    appointment_date: str,
    appointment_time: str,
    customer_confirmed: bool = False,
    _connection: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Reschedule an existing appointment after customer confirmation."""

    # Validate the requested date before creating a confirmation proposal.
    try:
        from datetime import date
        date.fromisoformat(appointment_date)
    except (ValueError, TypeError):
        return {
            "success": False,
            "confirmation_required": False,
            "message": "Invalid appointment date. Please provide a valid date in YYYY-MM-DD format.",
        }

    if not appointment_time or not appointment_time.strip():
        return {
            "success": False,
            "confirmation_required": False,
            "message": "Appointment time is required.",
        }

    appointments = db.get_customer_appointments(customer_id)


    appointment = next(
        (
            item for item in appointments
            if item["appointment_id"] == appointment_id
        ),
        None,
    )

    if not appointment:
        return {
            "success": False,
            "message": "Appointment not found for this customer.",
        }

    if appointment["status"] != "Booked":
        return {
            "success": False,
            "message": "Only booked appointments can be rescheduled.",
        }

    proposed_action = {
        "appointment_id": appointment_id,
        "current_date": appointment["appointment_date"],
        "current_time": appointment["appointment_time"],
        "new_date": appointment_date,
        "new_time": appointment_time,
        "address": appointment["address"],
    }

    if not customer_confirmed:
        return {
            "success": False,
            "confirmation_required": True,
            "message": (
                "Customer confirmation is required before rescheduling."
            ),
            "proposed_action": proposed_action,
        }

    try:
        db.reschedule_appointment(
            customer_id=customer_id,
            appointment_id=appointment_id,
            appointment_date=appointment_date,
            appointment_time=appointment_time,
            connection=_connection,
        )

        result = {
            "success": True,
            "appointment_id": appointment_id,
            "appointment_date": appointment_date,
            "appointment_time": appointment_time,
            "status": "Booked",
            "message": "Appointment successfully rescheduled.",
        }

        if _connection is None:
            db.log_tool_call(
                tool_name="reschedule_appointment",
                customer_id=customer_id,
                status="success",
                input_data=proposed_action,
                output_data=result,
            )

        return result

    except Exception as error:
        if _connection is None:
            db.log_tool_call(
                tool_name="reschedule_appointment",
                customer_id=customer_id,
                status="failed",
                input_data=proposed_action,
                error_message=type(error).__name__,
            )

        return {
            "success": False,
            "message": "The appointment could not be rescheduled.",
        }


# =========================================================
# WARRANTY TOOLS
# =========================================================

def submit_warranty_enquiry(
    customer_id: str,
    appliance: str,
    serial_number: str | None = None,
    purchase_date: str | None = None,
    invoice_reference: str | None = None,
    customer_confirmed: bool = False,
    _connection: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Submit a warranty enquiry after customer confirmation."""

    if not customer_confirmed:
        return {
            "success": False,
            "confirmation_required": True,
            "message": "Please confirm before submitting the enquiry.",
            "proposed_action": {
                "appliance": appliance,
                "serial_number": serial_number,
                "purchase_date": purchase_date,
                "invoice_reference": invoice_reference
            }
        }

    try:
        enquiry_id = db.create_warranty_enquiry(
            customer_id=customer_id,
            appliance=appliance,
            serial_number=serial_number,
            purchase_date=purchase_date,
            invoice_reference=invoice_reference,
            connection=_connection,
        )

        result = {
            "success": True,
            "enquiry_id": enquiry_id,
            "status": "Pending verification",
            "message": "Warranty enquiry submitted."
        }

        if _connection is None:
            db.log_tool_call(
                tool_name="submit_warranty_enquiry",
                customer_id=customer_id,
                status="success",
                input_data={
                    "appliance": appliance,
                    "serial_number": serial_number,
                },
                output_data=result,
            )

        return result

    except Exception as error:
        if _connection is None:
            db.log_tool_call(
                tool_name="submit_warranty_enquiry",
                customer_id=customer_id,
                status="failed",
                error_message=type(error).__name__
            )

        return {
            "success": False,
            "message": "The warranty enquiry could not be submitted."
        }


def get_warranty_enquiries(customer_id: str) -> dict[str, Any]:
    """Retrieve the current customer's warranty enquiries."""

    customer = db.get_customer(customer_id)

    if not customer:
        return {
            "success": False,
            "message": "Customer not found."
        }

    return {
        "success": True,
        "warranty_enquiries": (
            db.get_customer_warranty_enquiries(customer_id)
        )
    }


# =========================================================
# CUSTOMER MEMORY TOOLS
# =========================================================

def remember_customer_information(
    customer_id: str,
    memory_key: str,
    memory_value: str,
    _connection: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Persist a customer-approved memory."""

    try:
        db.save_customer_memory(
            customer_id=customer_id,
            memory_key=memory_key,
            memory_value=memory_value,
            connection=_connection,
        )

        return {
            "success": True,
            "message": "Customer memory saved."
        }

    except Exception:
        return {
            "success": False,
            "message": "The customer information could not be saved."
        }


def recall_customer_information(
    customer_id: str,
) -> dict[str, Any]:
    """Retrieve persistent memories for the current customer."""

    if not db.get_customer(customer_id):
        return {
            "success": False,
            "message": "Customer not found."
        }

    return {
        "success": True,
        "memories": db.get_customer_memory(customer_id)
    }



def forget_customer_information(
    customer_id: str,
    memory_key: str,
    _connection: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Delete a specific customer memory."""

    try:
        if not db.get_customer(customer_id):
            return {
                "success": False,
                "deleted": False,
                "message": "Customer not found."
            }

        deleted = db.forget_customer_memory(
            customer_id,
            memory_key,
            connection=_connection,
        )

        return {
            "success": deleted,
            "deleted": deleted,
            "message": (
                "Memory deleted successfully."
                if deleted
                else "No matching memory was found."
            )
        }

    except Exception:
        return {
            "success": False,
            "deleted": False,
            "message": "The customer information could not be deleted."
        }



# =========================================================
# CHANGING BUSINESS RULES
# =========================================================

def check_business_rule(
    rule_name: str,
    session_date: str,
) -> dict[str, Any]:
    """Retrieve the business rule valid on the session date."""

    try:
        rule = db.get_active_business_rule(
            rule_name,
            session_date
        )

        if not rule:
            return {
                "success": False,
                "message": "No active rule found for this date."
            }

        return {
            "success": True,
            "rule": rule
        }

    except ValueError as error:
        return {
            "success": False,
            "message": str(error)
        }
