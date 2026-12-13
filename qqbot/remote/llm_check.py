import os

from openai import OpenAI

client = OpenAI(api_key=os.environ["API_KEY"], base_url=os.environ.get("BASE_URL"))
model = os.environ.get("MODEL", "deepseek-flash")
print(f"using model={model} base_url={os.environ.get('BASE_URL')}")
r = client.chat.completions.create(
    model=model,
    messages=[{"role": "user", "content": "只回复两个字：pong"}],
    max_tokens=16,
)
print("SDK_OK:", r.choices[0].message.content)
