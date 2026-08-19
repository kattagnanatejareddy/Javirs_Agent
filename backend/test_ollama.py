import requests

history = []

while True:
    user_input = input("You: ")
    if user_input.lower() in ["exit", "quit"]:
        break

    history.append({"role": "user", "content": user_input})

    response = requests.post(
        "http://localhost:11434/api/chat",
        json={
            "model": "llama3.2:3b",
            "messages": history,
            "stream": False
        }
    )

    reply = response.json()["message"]["content"]
    print("Agent:", reply)

    history.append({"role": "assistant", "content": reply})