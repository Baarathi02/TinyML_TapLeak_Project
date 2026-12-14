
import os
from pathlib import Path
from dotenv import load_dotenv
from twilio.rest import Client

# Load credentials from .env
load_dotenv(Path(__file__).with_name(".env"))

account_sid = os.getenv("TWILIO_ACCOUNT_SID")
auth_token = os.getenv("TWILIO_AUTH_TOKEN")
twilio_phone = os.getenv("TWILIO_PHONE")
caretaker_phone = os.getenv("CARETAKER_PHONE")

# Verify configuration
if not all([
    account_sid,
    auth_token,
    twilio_phone,
    caretaker_phone
]):
    raise ValueError("Missing Twilio credentials in .env file")

client = Client(account_sid, auth_token)

try:
    print("Initiating TapLeak test call...")

    call = client.calls.create(
        to=caretaker_phone,
        from_=twilio_phone,
        twiml="""
        <Response>
            <Say>
                This is an automated alert from Tap Leak.
                The tap water is leaking.
                Please check the tap and prevent water wastage.
                Thank you.
            </Say>
        </Response>
        """
    )

    print("Call request submitted successfully!")
    print("Call SID:", call.sid)
    print("Call status:", call.status)

except Exception as e:
    print("Call failed:")
    print(e)
