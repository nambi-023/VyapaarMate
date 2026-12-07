import os
from dotenv import load_dotenv
from sie_sdk import SIEClient

load_dotenv()

client = SIEClient(
    api_key=os.environ["SIE_API_KEY"],
    base_url="https://api.superlinked.com",
)

result = client.encode(
    "BAAI/bge-m3",
    {"text": "Hello from VyapaarMate"}
)

print(len(result["dense"]), "dimensions")
