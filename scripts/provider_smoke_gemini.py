
import os
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv(override=True)

model = os.getenv("HOSTED_LLM_MODEL")
api_key = os.getenv("HOSTED_LLM_API_KEY")

system_prompt = "You are ServiceMate, a polite appliance repair support assistant. Give safe and practical advice."

print("Model:", model)

try:
    client = genai.Client(api_key=api_key)

    response = client.models.generate_content(
        model=model,
        contents="Customer: My refrigerator is running but not cooling. Give safe initial troubleshooting steps.",
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.4,
            max_output_tokens=1024,
        ),
    )

    print("SUCCESS:", response.text)

except Exception as error:
    print("ERROR TYPE:", type(error).__name__)
    print("ERROR DETAILS:", str(error))
