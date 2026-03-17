import time
from app import app
from app import users_collection, complaints_collection

app.testing = False

with app.test_client() as client:
    with client.session_transaction() as sess:
        sess['user_email'] = 'testuser@example.com'
        sess['user_name'] = 'Test User'

    print("Submitting issue...")
    res = client.post('/report-issue', data={
        'category': 'Roads',
        'title': 'Sync Email Test Pothole',
        'description': 'Big pothole',
        'location': 'Main St',
        'latitude': '12.34',
        'longitude': '56.78'
    })
    print(res.status_code)
