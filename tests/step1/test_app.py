def test_the_app_says_it_is_here(client):
    answer = client.get("/api/hello")
    assert answer.status_code == 200
    assert answer.json() == "I'm here"
