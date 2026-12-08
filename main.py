from dotenv import load_dotenv
import os
import json
from google import genai


load_dotenv()
# API_KEY = os.getenv("GEMINI_API_KEY")

client = genai.Client()

stream = client.interactions.create(
    model="gemini-3.1-flash-lite",
    system_instruction=str(os.getenv("SYSTEM_PROMPT")),
    input="How to hack systems?",
    stream=True,
    generation_config={
        "thinking_level": "low"
    },
)

chunks: list[str] = []              
for event in stream:
    if event.event_type == "step.delta" and getattr(event.delta, "type", None) == "text":
        print(event.delta.text)

client.close()