from flask import Flask
from flask_mail import Mail, Message

app = Flask(__name__)
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 465
app.config['MAIL_USERNAME'] = 'civicadmin@gmail.com'
app.config['MAIL_PASSWORD'] = 'sfkqrlkbdnuxyvaj'
app.config['MAIL_DEFAULT_SENDER'] = 'civicadmin@gmail.com'
app.config['MAIL_USE_TLS'] = False
app.config['MAIL_USE_SSL'] = True
mail = Mail(app)

with app.app_context():
    try:
        msg = Message("Test Email", recipients=["civicadmin@gmail.com"])
        msg.body = "This is a test email."
        mail.send(msg)
        print("Success!")
    except Exception as e:
        print(f"Error: {e}")
