import jwt

token = input("Paste your access token: ").strip()
payload = jwt.decode(token, options={"verify_signature": False})
print(payload)