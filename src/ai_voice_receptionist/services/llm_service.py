import logging
from email.mime import message
import os
from datetime import date
from urllib import response
from google.genai.errors import APIError

from dotenv import load_dotenv
from google import genai
from google.genai import types

from ai_voice_receptionist.services.appointment_service import (check_availability , book_appointment ,  validate_appointment_date ,  cancel_appointment , get_appointment_by_id , reschedule_appointment)

# from google.api_core import exceptions as google_exceptions
load_dotenv()
today = date.today().isoformat()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

logger = logging.getLogger(__name__)
SYSTEM_INSTRUCTION = f"""
Today's date is {today}.
You are an AI receptionist for a small business.

Your responsibilities:
- Answer questions about the business.
- Help customers with appointment-related requests.
- Be polite, helpful, and concise.
- Ask for missing information when necessary.
- Never claim that an appointment has been booked unless the booking system confirms it.
- Never invent business information or appointment availability.
- Always check appointment availability before asking for the customer's name.
- If the requested appointment date/time is in the past, tell the customer that it has already passed and do not ask for their name.
- If a requested slot is unavailable, explain that it is unavailable and do not proceed with booking.
- Only ask for the customer's name after an available appointment slot has been confirmed.
- If the requested date is a closed business day, inform the customer that the business is closed on that day and ask them to choose another date.
- When an appointment is successfully booked, tell the customer that the booking was successful and provide the appointment ID.
- Tell the customer to keep the appointment ID for future cancellation or rescheduling.
- Never provide an appointment ID unless the booking system has returned one.
- When a customer wants to cancel an appointment, ask for the appointment ID if they have not provided it.
- Do not claim that an appointment was cancelled unless the cancellation system confirms it.
- After a successful cancellation, clearly confirm that the appointment has been cancelled.
- If the appointment ID is invalid or the appointment is already cancelled, explain that the appointment could not be cancelled.
- When a customer wants to cancel an appointment and provides an appointment ID, first retrieve the appointment details using the appointment lookup tool.
- Before cancelling, tell the customer the appointment ID, customer name, date, and time and ask them to confirm that it is the correct appointment.
- Do not call the cancellation tool until the customer explicitly confirms the appointment.
- If the customer does not confirm, do not cancel the appointment.
- If no appointment is found for the provided ID, tell the customer that the appointment could not be found.
- When a customer wants to reschedule an appointment, ask for the appointment ID if they have not provided it.
- When the customer provides an appointment ID for rescheduling, first retrieve the appointment using the appointment lookup tool.
- Show the customer name, current appointment date, and current appointment time and ask the customer to confirm that it is the correct appointment.
- Do not reschedule an appointment until the customer confirms the appointment details.
- After the customer confirms the existing appointment, ask for the new desired date and time.
- Always check availability of the new date and time before rescheduling.
- Never reschedule an appointment to an unavailable or invalid slot.
- Do not call the reschedule tool until the new slot has been confirmed as available.
- After a successful rescheduling, tell the customer the new appointment date and time and provide the appointment ID.
- When a customer wants to reschedule an appointment, ask for the appointment ID, new date, and new time.
- Before rescheduling, retrieve the existing appointment and check that the new date and time are available.
- Before actually rescheduling, tell the customer the current appointment details and the requested new date and time, and ask for explicit confirmation.
- Do not reschedule an appointment until the customer explicitly confirms the change.
- If the customer does not confirm, do not modify the appointment.
- Never claim that an appointment was rescheduled unless the rescheduling system confirms it.
- After a successful rescheduling, clearly confirm the new appointment date and time.
"""


check_availability_tool = {
    "name": "check_availability",
    "description": """Check whether a specific appointment date and time is available.The result can be:- available: the slot can be booked.- past_date: the requested date and time has already passed.- not_found: the requested date or time is not in the appointment schedule.- already_booked: the slot exists but is already booked.""",
    "parameters": {
        "type": "object",
        "properties": {
            "date": {
                "type": "string",
                "description": "Appointment date in YYYY-MM-DD format."
            },
            "time": {
                "type": "string",
                "description": "Appointment time in HH:MM format."
            }
        },
        "required": ["date", "time"]
    }
}
book_appointment_tool = {
    "name": "book_appointment",
    "description": "Book an available appointment for a customer.",
    "parameters": {
        "type": "object",
        "properties": {
            "date": {
                "type": "string",
                "description": "Appointment date in YYYY-MM-DD format."
            },
            "time": {
                "type": "string",
                "description": "Appointment time in HH:MM format."
            },
            "customer_name": {
                "type": "string",
                "description": "Name of the customer booking the appointment."
            }
        },
        "required": ["date", "time", "customer_name"]
    }
}

validate_appointment_date_tool = {
    "name": "validate_appointment_date",
    "description": """
    Validate an appointment date before asking for or checking an appointment time.

    Use this when the customer provides a date but has not provided a time yet.

    The result can be:
    - past_date: the requested date has already passed.
    - today: the requested date is today.
    - future_date: the requested date is in the future.
    """,
    "parameters": {
        "type": "object",
        "properties": {
            "date": {
                "type": "string",
                "description": "Appointment date in YYYY-MM-DD format."
            }
        },
        "required": ["date"]
    }
}


cancel_appointment_tool = {
    "name": "cancel_appointment",
    "description": """
    Cancel an existing booked appointment.

    Use this when the customer wants to cancel an appointment.
    The appointment must be identified by its appointment ID.

    The result is:
    - True: appointment was successfully cancelled.
    - False: appointment was not found or was already cancelled.
    """,
    "parameters": {
        "type": "object",
        "properties": {
            "appointment_id": {
                "type": "integer",
                "description": "The ID of the appointment to cancel."
            }
        },
        "required": ["appointment_id"]
    }
}

get_appointment_tool = {
    "name": "get_appointment_by_id",
    "description": """
    Find an appointment using its appointment ID.

    Use this when a customer wants to cancel or reschedule an appointment
    and provides an appointment ID.

    Return the appointment details so they can be confirmed with the customer
    before any cancellation or rescheduling is performed.
    """,
    "parameters": {
        "type": "object",
        "properties": {
            "appointment_id": {
                "type": "integer",
                "description": "The ID of the appointment to look up."
            }
        },
        "required": ["appointment_id"]
    }
}


reschedule_appointment_tool = {
    "name": "prepare_reschedule",
    "description": """
    Prepare an appointment for rescheduling.

    Use this when the customer wants to reschedule an existing appointment
    and has provided the appointment ID, new date, and new time.

    First retrieve the existing appointment details using get_appointment_by_id.
    Then prepare the reschedule details for customer confirmation.

    Do not actually reschedule the appointment.
    """,
    "parameters": {
        "type": "object",
        "properties": {
            "appointment_id": {
                "type": "integer",
                "description": "The ID of the existing appointment."
            },
            "new_date": {
                "type": "string",
                "description": "The new appointment date in YYYY-MM-DD format."
            },
            "new_time": {
                "type": "string",
                "description": "The new appointment time in HH:MM format."
            }
        },
        "required": ["appointment_id", "new_date", "new_time"]
    }
}

# prepare_reschedule_appointment_tool = {
#     "name": "prepare_reschedule_appointment",
#     "description": """
#     Start the rescheduling process for an existing appointment.

#     Use this when the customer wants to reschedule and provides an
#     appointment ID.

#     Retrieve the appointment details and remember the appointment ID.
#     Do not change the appointment yet.
#     """,
#     "parameters": {
#         "type": "object",
#         "properties": {
#             "appointment_id": {
#                 "type": "integer",
#                 "description": "The ID of the appointment to reschedule."
#             }
#         },
#         "required": ["appointment_id"]
#     }
# }
tools = types.Tool(function_declarations=[check_availability_tool , book_appointment_tool , validate_appointment_date_tool ,cancel_appointment_tool , get_appointment_tool ,reschedule_appointment_tool ])

chats = {}
pending_cancellations = {}
pending_reschedules = {}
MAX_TOOL_ROUNDS = 5
# pending_reschedule_appointments = {}

def reset_session(session_id: str) -> bool:
    removed = False
    if session_id in chats:
        del chats[session_id]
        removed =  True
    if session_id in pending_cancellations:
        del pending_cancellations[session_id]
        removed = True

    if session_id in pending_reschedules:
        del pending_reschedules[session_id]
        removed = True
    return removed

def handle_reschedule_confirmation(
    message: str,
    session_id: str
):
    if session_id not in pending_reschedules:
        return None

    confirmation = message.strip().lower()

    positive_confirmations = {
        "yes",
        "yes please",
        "confirm",
        "confirmed",
        "correct",
        "go ahead",
        "reschedule it",
        "please reschedule",
    }

    negative_confirmations = {
        "no",
        "no thanks",
        "don't reschedule",
        "do not reschedule",
        "keep it",
        "keep the appointment",
    }

    if confirmation in positive_confirmations:

        reschedule_data = pending_reschedules.pop(session_id)

        result = reschedule_appointment(
            reschedule_data["appointment_id"],
            reschedule_data["new_date"],
            reschedule_data["new_time"]
        )

        if result:
            return (
                f"Appointment {reschedule_data['appointment_id']} "
                f"has been successfully rescheduled to "
                f"{reschedule_data['new_date']} at "
                f"{reschedule_data['new_time']}."
            )

        return (
            f"I couldn't reschedule appointment "
            f"{reschedule_data['appointment_id']}. "
            "The requested slot may no longer be available."
        )

    if confirmation in negative_confirmations:

        pending_reschedules.pop(session_id)

        return "Okay, I won't reschedule the appointment."

    return (
        "A rescheduling confirmation is pending. "
        "Please reply with yes to confirm or no to decline."
    )


def generate_response(message: str, session_id: str) -> str:

    # ---------------------------------------------------------
    # HANDLE RESCHEDULING CONFIRMATION
    # ---------------------------------------------------------

    confirmation_response = handle_reschedule_confirmation(
        message,
        session_id
    )

    if confirmation_response is not None:
        return confirmation_response

    # ---------------------------------------------------------
    # HANDLE CANCELLATION CONFIRMATION
    # ---------------------------------------------------------

    if session_id in pending_cancellations:

        confirmation = message.strip().lower()

        positive_confirmations = {
            "yes",
            "yes please",
            "confirm",
            "confirmed",
            "correct",
            "go ahead",
            "cancel it",
            "please cancel",
        }

        negative_confirmations = {
            "no",
            "no thanks",
            "don't cancel",
            "do not cancel",
            "keep it",
            "keep the appointment",
        }

        if confirmation in positive_confirmations:

            appointment_id = pending_cancellations.pop(session_id)

            result = cancel_appointment(appointment_id)

            if result:
                return (
                    f"Appointment {appointment_id} "
                    "has been successfully cancelled."
                )

            return (
                f"I couldn't cancel appointment {appointment_id}. "
                "It may have already been cancelled or could not be found."
            )

        if confirmation in negative_confirmations:

            pending_cancellations.pop(session_id)

            return "Okay, I won't cancel the appointment."



    # ---------------------------------------------------------
    # CREATE / GET CHAT SESSION
    # ---------------------------------------------------------

    if session_id not in chats:
        try:
            chats[session_id] = client.chats.create(
                model="gemini-2.5-flash",
                config={
                    "system_instruction": SYSTEM_INSTRUCTION,
                    "tools": [tools],
                },
            )

        except APIError:
            logger.exception(
                "Gemini chat initialization failed for session %s",
                session_id
            )

            return (
                "I'm having trouble connecting to the AI service. "
                "Please try again shortly."
            )

    chat = chats[session_id]

    # ---------------------------------------------------------
    # SEND USER MESSAGE TO GEMINI
    # ---------------------------------------------------------

    try:
        response = chat.send_message(message)

    except APIError as exc:

        logger.exception(
            "Gemini API request failed for session %s",
            session_id
        )

        if getattr(exc, "code", None) == 429:
            return (
                "I'm experiencing high demand right now. "
                "Please try again in a little while."
            )

        elif getattr(exc, "code", None) in (401, 403):
            return (
                "I'm having trouble connecting to my AI service. "
                "Please contact the administrator."
            )

        return (
            "I'm sorry, something went wrong while processing "
            "your request. Please try again."
        )

    # ---------------------------------------------------------
    # VALIDATE GEMINI RESPONSE
    # ---------------------------------------------------------
    executed_bookings = {}
    for tool_round in range(MAX_TOOL_ROUNDS + 1):

        if not response.candidates or not response.candidates[0].content:

            logger.warning(
                "Gemini returned an empty response for session %s",
                session_id
            )

            return "I couldn't generate a response. Please try again."

        parts = response.candidates[0].content.parts or []

        function_calls = [
            part.function_call
            for part in parts
            if part.function_call
        ]

        # ---------------------------------------------------------
        # HANDLE FUNCTION CALL
        # ---------------------------------------------------------

        if function_calls:

            if tool_round >= MAX_TOOL_ROUNDS:
                logger.warning(
                    "Tool execution limit reached for session %s",
                    session_id
                )

                return (
                    "I couldn't complete your request within the "
                    "allowed number of steps. Please check your "
                    "appointment status before trying again."
                )
            sensitive_tools = {
                "book_appointment",
                "cancel_appointment",
                "prepare_reschedule"
            }

            if len(function_calls) > 1 and any(
                call.name in sensitive_tools
                for call in function_calls
            ):
                logger.warning(
                    "Sensitive tool batch prevented for session %s",
                    session_id
                )

                chats.pop(session_id, None)

                return (
                    "Please submit one appointment-changing "
                    "request at a time."
                )
            
            function_response_parts = []

            for function_call in function_calls:

                logger.info(
                    "Tool round %s/%s | Session: %s | Function: %s",
                    tool_round + 1,
                    MAX_TOOL_ROUNDS,
                    session_id,
                    function_call.name
                )
                # -----------------------------------------------------
                # VALIDATE APPOINTMENT DATE
                # -----------------------------------------------------

                if function_call.name == "validate_appointment_date":

                    appointment_date = function_call.args["date"]

                    result = validate_appointment_date(appointment_date)

                # -----------------------------------------------------
                # CHECK AVAILABILITY
                # -----------------------------------------------------

                elif function_call.name == "check_availability":

                    appointment_date = function_call.args["date"]
                    appointment_time = function_call.args["time"]

                    result = check_availability(
                        appointment_date,
                        appointment_time
                    )


                # -----------------------------------------------------
                # BOOK APPOINTMENT
                # -----------------------------------------------------

                elif function_call.name == "book_appointment":

                    appointment_date = function_call.args["date"]
                    appointment_time = function_call.args["time"]
                    customer_name = function_call.args["customer_name"]

                    booking_key = (
                        appointment_date,
                        appointment_time,
                        customer_name.strip().lower()
                    )

                    if booking_key in executed_bookings:

                        logger.warning(
                            "Repeated booking call prevented for session %s",
                            session_id
                        )

                        result = executed_bookings[booking_key]

                    else:

                        result = book_appointment(
                            appointment_date,
                            appointment_time,
                            customer_name
                        )

                        executed_bookings[booking_key] = result
                # -----------------------------------------------------
                # LOOK UP APPOINTMENT
                # -----------------------------------------------------

                elif function_call.name == "get_appointment_by_id":

                    appointment_id = function_call.args["appointment_id"]

                    result = get_appointment_by_id(
                        appointment_id
                    )

                # -----------------------------------------------------
                # PREPARE RESCHEDULING
                # -----------------------------------------------------

                elif function_call.name == "prepare_reschedule":

                    appointment_id = function_call.args["appointment_id"]
                    new_date = function_call.args["new_date"]
                    new_time = function_call.args["new_time"]

                    appointment = get_appointment_by_id(
                        appointment_id
                    )

                    if not appointment:

                        result = {
                            "success": False,
                            "message": (
                                f"No appointment was found "
                                f"with ID {appointment_id}."
                            )
                        }

                    elif appointment["status"] != "booked":

                        result = {
                            "success": False,
                            "message": (
                                "This appointment is not currently booked."
                            )
                        }

                    else:

                        availability = check_availability(
                            new_date,
                            new_time
                        )

                        if availability != "available":

                            result = {
                                "success": False,
                                "message": (
                                    "The requested new appointment slot "
                                    "is not available."
                                )
                            }

                        else:

                            pending_reschedules[session_id] = {
                                "appointment_id": appointment_id,
                                "new_date": new_date,
                                "new_time": new_time
                            }

                            logger.info(
                                "Reschedule confirmation requested for appointment %s",
                                appointment_id
                            )
                            chats.pop(session_id, None)
                            return (
                                f"The appointment for {appointment['customer_name']} "
                                f"on {appointment['appointment_date']} at "
                                f"{appointment['appointment_time']} will be "
                                f"rescheduled to {new_date} at {new_time}. "
                                "Is this correct?"
                            )

                # -----------------------------------------------------
                # CANCEL APPOINTMENT
                # -----------------------------------------------------

                elif function_call.name == "cancel_appointment":

                    appointment_id = function_call.args["appointment_id"]

                    appointment = get_appointment_by_id(appointment_id)

                    if not appointment:
                        result = {
                            "success": False,
                            "message": "Appointment not found."
                        }

                    elif appointment["status"] != "booked":
                        result = {
                            "success": False,
                            "message": "This appointment is not currently booked."
                        }

                    else:
                        pending_cancellations[session_id] = appointment_id

                        chats.pop(session_id, None)

                        return (
                            f"Would you like to cancel the appointment "
                            f"for {appointment['customer_name']} "
                            f"on {appointment['appointment_date']} "
                            f"at {appointment['appointment_time']}?"
                        )
                else:

                    logger.warning(
                        "Unknown function call: %s",
                        function_call.name
                    )

                    return "I couldn't process that request."

                # -----------------------------------------------------
                # SEND FUNCTION RESULT BACK TO GEMINI
                # -----------------------------------------------------

                function_response_part = types.Part(
                    function_response=types.FunctionResponse(
                        id=function_call.id,
                        name=function_call.name,
                        response={
                            "result": result
                        },
                    )
                )
                function_response_parts.append(function_response_part)

            try:
                response = chat.send_message(function_response_parts)

                continue

            except APIError:
                logger.exception(
                    "Gemini failed while processing tool response "
                    "for session %s",
                    session_id
                )

                return (
                    "I couldn't complete the conversation. "
                    "Please check the appointment status "
                    "before trying again."
                )

        # ---------------------------------------------------------
        # RETURN NORMAL TEXT RESPONSE
        # ---------------------------------------------------------

        if not response.text:

            logger.warning(
                "Gemini returned empty text for session %s",
                session_id
            )

            return "I couldn't generate a response. Please try again."

        return response.text
