from agent import ask

EXIT_WORDS = {"exit", "quit", "bye"}
CLEAR_WORDS = {"clear", "new"}


def show_help():
    print("Commands:")
    print("  clear / new   start a fresh conversation")
    print("  help          show this message")
    print("  exit / quit   leave the chat")


def main():
    print("=" * 60)
    print("Simple Agent - ChatGPT-style terminal chat")
    print("=" * 60)
    print("Type 'help' for commands.\n")

    history = []

    while True:
        question = input("You: ").strip()

        if question.lower() in EXIT_WORDS:
            print("Goodbye!")
            break
        if question.lower() == "help":
            show_help()
            continue
        if question.lower() in CLEAR_WORDS:
            history = []
            print("Conversation cleared.\n")
            continue
        if not question:
            continue

        try:
            answer, history = ask(question, history)
            print(f"Agent: {answer}\n")
        except Exception as exc:
            print(f"Error: {exc}\n")


if __name__ == "__main__":
    main()
