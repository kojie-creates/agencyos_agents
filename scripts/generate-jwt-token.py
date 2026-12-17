#!/usr/bin/env python3
import jwt, datetime
from dotenv import load_dotenv

load_dotenv()

def create_agent_token(username, role="approver"):
    now = datetime.datetime.utcnow()
    expiry = now + datetime.timedelta(minutes=15)
    payload = {
        "exp": int(expiry.timestamp()),
        "iat": int(now.timestamp()),
        "iss": "agencyos",
        "sub": username,
        "username": username,
        "role": role,
        "department": "AI Infrastructure"
    }
    JWT_SECRET = "$$JWT_SECRET$$".replace("$$JWT_SECRET$$", "")
    token = jwt.encode(payload, JWT_SECRET, algorithm="HS256")
    return token

agents = [
    ("pi.gemma", "approver"),
    ("hobo.omni", "approver"),
    ("bio.qwen-byte", "approver"),
    ("bio.qwen-bit", "approver")
]

print("\n🔑 Generated JWT Tokens:")
for username, role in agents:
    token = create_agent_token(username, role)
    print(f"   {username} ({role}):")
    print(f"   Token: {token[:100]}... (use this for API requests)")

print("\n💡 Add 'Authorization: Bearer <token>' header to requests")
