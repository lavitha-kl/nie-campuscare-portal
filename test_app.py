from app import app, init_db

def test_login_page():
    init_db()
    client = app.test_client()
    response = client.get('/')
    assert response.status_code == 200

def test_api_complaints():
    init_db()
    client = app.test_client()
    response = client.get('/api/complaints')
    assert response.status_code == 200