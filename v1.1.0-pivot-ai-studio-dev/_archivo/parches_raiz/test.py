import os, asyncio
for k in ['http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY']:
    os.environ.pop(k, None)
from google import genai
from dotenv import load_dotenv
load_dotenv()
client = genai.Client(api_key=os.getenv('GEMINI_API_KEY'))

async def main():
    print(hasattr(client.aio, "files"))
    if hasattr(client.aio, "files"):
        print(hasattr(client.aio.files, "upload"))

asyncio.run(main())

