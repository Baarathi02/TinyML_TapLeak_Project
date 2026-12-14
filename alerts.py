import os, smtplib, ssl, subprocess, tempfile
from email.message import EmailMessage
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()
MESSAGE='TapLeak alert. Possible tap water leakage or wastage detected. Please check the tap.'
def notify():
    results=[]
    if os.getenv('ALERT_EMAIL'):
        try:
            with tempfile.TemporaryDirectory() as d:
                p=Path(d)/'warning.wav'
                env=dict(os.environ,TAPLEAK_WAV=str(p))
                subprocess.run(['powershell','-NoProfile','-Command',"Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.SetOutputToWaveFile($env:TAPLEAK_WAV); $s.Speak('"+MESSAGE+"'); $s.Dispose()"],env=env,check=True,timeout=20)
                m=EmailMessage(); m['Subject']='TapLeak water alert'; m['From']=os.environ['SMTP_USER']; m['To']=os.environ['ALERT_EMAIL']; m.set_content(MESSAGE); m.add_attachment(p.read_bytes(),maintype='audio',subtype='wav',filename='TapLeak_warning.wav')
                with smtplib.SMTP_SSL('smtp.gmail.com',465,context=ssl.create_default_context(),timeout=15) as s:
                    s.login(os.environ['SMTP_USER'],os.environ['SMTP_APP_PASSWORD']); s.send_message(m)
                results.append('Email accepted by SMTP server (voice WAV attached).')
        except Exception as e: results.append('Email failed: '+type(e).__name__)
    if os.getenv('CARETAKER_PHONE'):
        try:
            from twilio.rest import Client
            c=Client(os.environ['TWILIO_ACCOUNT_SID'],os.environ['TWILIO_AUTH_TOKEN'])
            call=c.calls.create(to=os.environ['CARETAKER_PHONE'],from_=os.environ['TWILIO_PHONE'],twiml='<Response><Say>'+MESSAGE+'</Say></Response>')
            results.append('Twilio call requested: '+call.sid+' (not proof of answer).')
        except Exception as e: results.append('Call failed: '+type(e).__name__)
    return results or ['Simulation only: no external alert configured.']
