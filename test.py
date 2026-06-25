import os
from openai import OpenAI

# 1. Configuration
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.yescale.io/v1")
MODEL_NAME = "deepseek-r1"


def test_api():
    print(f"🔄 Connecting to API: {OPENAI_BASE_URL}...")

    try:
        # 2. Initialize the client
        client = OpenAI(
            api_key=OPENAI_API_KEY,
            base_url=OPENAI_BASE_URL
        )

        # 3. Send a test request
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": "You are a helpful assistant."},
                {"role": "user", "content": "Hello! Are you working properly? Please reply briefly in one sentence."}
            ],
            max_tokens=150,
            temperature=0.5
        )

        # 4. Print the result
        print("\n✅ Connection successful! Here is the response from the model:\n")
        print("=" * 60)

        # DeepSeek-R1 often returns its reasoning process in <think> tags.
        # This will print the raw output including any tags.
        print(response.choices[0].message.content)

        print("=" * 60)

    except Exception as e:
        print(f"\n❌ Error calling API: {e}")


if __name__ == "__main__":
    test_api()