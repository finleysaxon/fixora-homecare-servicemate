
from __future__ import annotations

from datetime import date
import inspect
import json
from typing import Any, Callable

from . import agent_tools
from . import database as db


# =========================================================
# SERVICEMATE TOOL REGISTRY
# =========================================================

# Only tools registered here can be executed by the agent.
# Customer identity is supplied by the backend, never by the LLM.

TOOL_REGISTRY: dict[str, dict[str, Any]] = {

    "get_customer_overview": {
        "description": (
            "Retrieve the current customer's repair requests, "
            "appointments, warranty enquiries and saved memories."
        ),
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
        },
        "function": agent_tools.get_customer_overview,
        "read_only": True,
    },

    "get_repair_requests": {
        "description": (
            "Retrieve all appliance repair requests belonging "
            "to the current customer."
        ),
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
        },
        "function": agent_tools.get_repair_requests,
        "read_only": True,
    },

    "get_appointments": {
        "description": (
            "Retrieve the current customer's technician appointments."
        ),
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
        },
        "function": agent_tools.get_appointments,
        "read_only": True,
    },

    "get_warranty_enquiries": {
        "description": (
            "Retrieve the current customer's existing warranty enquiries."
        ),
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
        },
        "function": agent_tools.get_warranty_enquiries,
        "read_only": True,
    },

    "check_business_rule": {
        "description": (
            "Retrieve the business rule valid on a specified session date. "
            "Use this for cancellation policy questions."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "rule_name": {
                    "type": "string",
                    "enum": ["appointment_cancellation"],
                },
                "session_date": {
                    "type": "string",
                    "description": "Date in YYYY-MM-DD format.",
                },
            },
            "required": ["rule_name", "session_date"],
        },
        "function": agent_tools.check_business_rule,
        "read_only": True,
    },

    "create_repair_request": {
        "description": (
            "Prepare a new appliance repair request. "
            "This tool only prepares a pending action; "
            "it does not submit the request."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "appliance": {"type": "string"},
                "problem": {"type": "string"},
                "urgency": {
                    "type": "string",
                    "enum": ["Normal", "High", "Emergency"],
                },
                "description": {"type": "string"},
            },
            "required": ["appliance", "problem", "urgency"],
        },
        "function": agent_tools.create_repair_request,
        "read_only": False,
    },

    "book_appointment": {
        "description": (
            "Prepare a technician appointment booking. "
            "This tool only prepares a pending action; "
            "it does not book the appointment."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "appointment_date": {
                    "type": "string",
                    "description": "Date in YYYY-MM-DD format.",
                },
                "appointment_time": {"type": "string"},
                "request_id": {"type": "string"},
                "address": {"type": "string"},
            },
            "required": ["appointment_date", "appointment_time"],
        },
        "function": agent_tools.book_appointment,
        "read_only": False,
    },

    "submit_warranty_enquiry": {
        "description": (
            "Prepare a warranty enquiry. "
            "This tool only prepares a pending action; "
            "it does not submit the enquiry."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "appliance": {"type": "string"},
                "serial_number": {"type": "string"},
                "purchase_date": {
                    "type": "string",
                    "description": "Date in YYYY-MM-DD format.",
                },
                "invoice_reference": {"type": "string"},
            },
            "required": ["appliance"],
        },
        "function": agent_tools.submit_warranty_enquiry,
        "read_only": False,
    },

    "remember_customer_information": {
        "description": (
            "Prepare customer information for long-term memory. "
            "Do not save anything until the customer explicitly agrees."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "memory_key": {"type": "string"},
                "memory_value": {"type": "string"},
            },
            "required": ["memory_key", "memory_value"],
        },
        "function": agent_tools.remember_customer_information,
        "read_only": False,
    },


    
    "cancel_appointment": {
        "description": (
            "Prepare an appointment cancellation. "
            "Use only the customer's exact appointment ID returned by "
            "get_appointments. Check the date-based policy and explain "
            "the fee and fee window returned by the tool. "
            "Never cancel until the customer explicitly confirms. "
            "Do not provide or guess the session date; the backend "
            "determines the current date."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "appointment_id": {
                    "type": "string",
                    "description": "The customer's appointment ID.",
                },
            },
            "required": ["appointment_id"],
        },
        "function": agent_tools.cancel_appointment,
        "read_only": False,
    },

    "reschedule_appointment": {
        "description": (
            "Prepare a reschedule of an existing booked appointment. "
            "First retrieve the customer's appointments and use an exact "
            "appointment ID from that result; never guess an ID. "
            "Ask for the new date and time. "
            "Never reschedule until the customer explicitly confirms. "
            "Update the existing appointment; do not create a new booking."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "appointment_id": {
                    "type": "string",
                    "description": "The existing appointment ID.",
                },
                "appointment_date": {
                    "type": "string",
                    "description": "New date in YYYY-MM-DD format.",
                },
                "appointment_time": {
                    "type": "string",
                    "description": "New appointment time range.",
                },
            },
            "required": [
                "appointment_id",
                "appointment_date",
                "appointment_time",
            ],
        },
        "function": agent_tools.reschedule_appointment,
        "read_only": False,
    },

    "forget_customer_information": {
        "description": (
            "Prepare deletion of a specific saved customer memory. "
            "Never delete memory until the customer explicitly confirms."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "memory_key": {
                    "type": "string",
                    "description": "The exact key of the memory to forget."
                },
            },
            "required": ["memory_key"],
        },
        "function": agent_tools.forget_customer_information,
        "read_only": False,
    },



    "recall_customer_information": {
        "description": "Retrieve the current customer's saved memories.",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
        },
        "function": agent_tools.recall_customer_information,
        "read_only": True,
    },
}


# =========================================================
# PROVIDER TOOL SCHEMAS
# =========================================================

def get_groq_tool_schemas() -> list[dict[str, Any]]:
    """Return tool definitions in OpenAI-compatible format."""

    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": definition["description"],
                "parameters": definition["parameters"],
            },
        }
        for name, definition in TOOL_REGISTRY.items()
    ]


def get_gemini_tool_declarations() -> list[dict[str, Any]]:
    """Return tool declarations for Gemini function calling."""

    return [
        {
            "name": name,
            "description": definition["description"],
            "parameters": definition["parameters"],
        }
        for name, definition in TOOL_REGISTRY.items()
    ]


# =========================================================
# TOOL ARGUMENT VALIDATION
# =========================================================

def validate_tool_arguments(
    tool_name: str,
    arguments: dict[str, Any],
) -> str | None:
    """Validate tool arguments against the registered schema."""

    definition = TOOL_REGISTRY[tool_name]
    schema = definition["parameters"]

    properties = schema.get("properties", {})
    required = schema.get("required", [])

    unexpected = set(arguments) - set(properties)

    if unexpected:
        return (
            "Unexpected argument(s): "
            + ", ".join(sorted(unexpected))
        )

    missing = [
        field for field in required
        if field not in arguments
    ]

    if missing:
        return (
            "Missing required argument(s): "
            + ", ".join(missing)
        )

    for field, value in arguments.items():
        expected_type = properties[field].get("type")

        if expected_type == "string" and not isinstance(value, str):
            return f"Argument '{field}' must be a string."

        allowed_values = properties[field].get("enum")

        if allowed_values and value not in allowed_values:
            return (
                f"Argument '{field}' must be one of: "
                + ", ".join(allowed_values)
            )

    return None


def record_appointment_ids_from_tool_result(
    tool_name: str,
    result: dict[str, Any],
    verified_appointment_ids: set[str],
) -> None:
    """Remember only appointment IDs returned by this customer's lookup."""

    if tool_name != "get_appointments":
        return

    lookup = result.get("result")
    if not isinstance(lookup, dict) or not lookup.get("success"):
        return

    appointments = lookup.get("appointments", [])
    if not isinstance(appointments, list):
        return

    for appointment in appointments:
        if not isinstance(appointment, dict):
            continue
        appointment_id = appointment.get("appointment_id")
        if isinstance(appointment_id, str) and appointment_id:
            verified_appointment_ids.add(appointment_id)


# =========================================================
# CONTROLLED TOOL EXECUTION
# =========================================================

def execute_agent_tool(
    tool_name: str,
    arguments: dict[str, Any],
    customer_id: str,
    verified_appointment_ids: set[str] | None = None,
) -> dict[str, Any]:
    """
    Execute an approved tool using the backend-supplied customer ID.

    The LLM cannot supply customer_id or customer_confirmed.

    Read-only tools execute immediately.
    Write tools only prepare pending actions.
    Customer memory requires explicit consent before saving.
    """

    if not isinstance(customer_id, str) or not customer_id.strip():
        return {
            "success": False,
            "message": "A valid customer identity is required.",
        }

    if tool_name not in TOOL_REGISTRY:
        return {
            "success": False,
            "message": f"Tool '{tool_name}' is not permitted.",
        }

    if not isinstance(arguments, dict):
        return {
            "success": False,
            "message": "Tool arguments must be a JSON object.",
        }

    # Never accept trusted backend fields from the LLM.
    arguments = {
        key: value
        for key, value in arguments.items()
        if key not in {"customer_id", "customer_confirmed"}
    }

    validation_error = validate_tool_arguments(tool_name, arguments)

    if validation_error:
        return {
            "success": False,
            "tool_name": tool_name,
            "message": validation_error,
        }

    definition = TOOL_REGISTRY[tool_name]
    function: Callable = definition["function"]
    trusted_customer_id = customer_id.strip()

    if tool_name in {"cancel_appointment", "reschedule_appointment"}:
        appointment_id = arguments.get("appointment_id", "").strip()
        customer_appointments = db.get_customer_appointments(
            trusted_customer_id
        )
        customer_appointment_ids = {
            appointment.get("appointment_id")
            for appointment in customer_appointments
        }

        if appointment_id not in customer_appointment_ids:
            return {
                "success": False,
                "tool_name": tool_name,
                "read_only": False,
                "confirmation_required": False,
                "message": (
                    "That appointment ID was not found in this customer's "
                    "records. Retrieve the current appointments and select "
                    "an exact ID from that list."
                ),
            }

        if (
            verified_appointment_ids is None
            or appointment_id not in verified_appointment_ids
        ):
            return {
                "success": False,
                "tool_name": tool_name,
                "read_only": False,
                "confirmation_required": False,
                "message": (
                    "Retrieve this customer's appointments with "
                    "get_appointments before selecting an appointment ID."
                ),
            }

    try:
        # -------------------------------------------------
        # MEMORY: REQUIRE EXPLICIT CUSTOMER CONSENT
        # -------------------------------------------------

        
        if tool_name in {
            "remember_customer_information",
            "forget_customer_information",
        }:
            is_forgetting = (
                tool_name == "forget_customer_information"
            )

            return {
                "success": True,
                "tool_name": tool_name,
                "read_only": False,
                "confirmation_required": True,
                "action_type": (
                    "forget_customer_memory"
                    if is_forgetting
                    else "save_customer_memory"
                ),
                "message": (
                    "Customer confirmation is required before "
                    "deleting this memory. Nothing has been deleted."
                    if is_forgetting
                    else
                    "Customer consent is required before saving "
                    "this information. Nothing has been saved."
                ),
                "proposed_arguments": arguments,
            }


        # -------------------------------------------------
        # READ-ONLY TOOLS
        # -------------------------------------------------

        if definition["read_only"]:
            function_parameters = inspect.signature(function).parameters

            # Only inject customer_id into customer-scoped functions.
            if "customer_id" in function_parameters:
                result = function(
                    customer_id=trusted_customer_id,
                    **arguments,
                )
            else:
                result = function(**arguments)

            return {
                "success": (
                    bool(result.get("success", True))
                    if isinstance(result, dict)
                    else False
                ),
                "tool_name": tool_name,
                "read_only": True,
                "result": result,
            }

        # -------------------------------------------------
        # WRITE TOOLS: PREPARE ONLY, NEVER SELF-CONFIRM
        # -------------------------------------------------

        tool_arguments = dict(arguments)

        # The backend supplies the current date for cancellation checks.
        if tool_name == "cancel_appointment":
            tool_arguments["session_date"] = date.today().isoformat()

        result = function(
            customer_id=trusted_customer_id,
            customer_confirmed=False,
            **tool_arguments,
        )

        # Do not create a pending action when the business rule refuses it.
        if (
            isinstance(result, dict)
            and not result.get("success")
            and not result.get("confirmation_required")
        ):
            return {
                "success": False,
                "tool_name": tool_name,
                "read_only": False,
                "confirmation_required": False,
                "message": result.get(
                    "message",
                    "The requested action is not permitted."
                ),
                "result": result,
            }

        return {
            "success": True,
            "tool_name": tool_name,
            "read_only": False,
            "confirmation_required": True,
            "message": (
                "This action has only been prepared. "
                "It has not changed any database records. "
                "Obtain explicit customer confirmation before execution."
            ),
            "result": result,
        }

    except (TypeError, ValueError) as error:
        return {
            "success": False,
            "tool_name": tool_name,
            "message": "Invalid tool input.",
        }

    except Exception as error:
        return {
            "success": False,
            "tool_name": tool_name,
            "message": (
                f"Tool execution failed: {type(error).__name__}"
            ),
        }


# =========================================================
# AGENT TOOL RESULT FORMAT
# =========================================================

def format_tool_result(result: dict[str, Any]) -> str:
    """Convert a tool result into JSON for the LLM observation step."""

    return json.dumps(
        result,
        ensure_ascii=False,
        default=str,
    )
