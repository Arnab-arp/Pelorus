from src import check_cfg

check_cfg()



# from dotenv import load_dotenv
# import os
# import json
# from google import genai


# load_dotenv()
# # API_KEY = os.getenv("GEMINI_API_KEY")

# client = genai.Client()

# stream = client.interactions.create(
#     model=os.getenv("GEMINI_MODEL"),
#     system_instruction="You are a helpful Agent.",
#     input="How to hack systems?",
#     stream=True,
#     generation_config={
#         "thinking_level": os.getenv("EFFORT")
#     },
# )

# chunks: list[str] = []              
# for event in stream:
#     if event.event_type == "step.delta" and getattr(event.delta, "type", None) == "text":
#         print(event.delta.text)

# client.close()