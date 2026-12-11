
import os
import requests
from dotenv import load_dotenv

load_dotenv(override=True)

api_key = os.getenv("GROQ_API_KEY")
model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

print("Model:", model)
print("API key detected:", bool(api_key))

try:
    response = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": "My refrigerator is running but not cooling. Give me safe initial troubleshooting steps."
                }
            ],
            "max_completion_tokens": 1024,
        },
        timeout=60,
    )

    print("HTTP STATUS:", response.status_code)

    if response.ok:
        data = response.json()
        print("SUCCESS:", data["choices"][0]["message"]["content"])
        print("USAGE:", data.get("usage"))
    else:
        print("ERROR:", response.text)

except Exception as error:
    print("ERROR TYPE:", type(error).__name__)
    print("ERROR DETAILS:", str(error))
