import models
from agent import ask

EXIT_WORDS = {"exit", "quit", "bye"}
CLEAR_WORDS = {"clear", "new"}
LIST_WORDS = {"models", "/models"}
MODEL_WORDS = {"model", "/model"}


def show_help():
    print("Commands:")
    print("  models        list available models")
    print("  model <name>  switch model, for example: model chatgpt")
    print("  clear / new   start a fresh conversation")
    print("  help          show this message")
    print("  exit / quit   leave the chat")


def show_models():
    print("Available models:")
    for name in models.names():
        marker = "*" if name == models.get() else " "
        print(f" {marker} {name:<8} {models.PRESETS[name]['about']}")
    print(f"Current: {models.describe()}\n")


def main():
    print("=" * 60)
    print("Simple Agent - multiple models, one chat")
    print("=" * 60)
    print(f"Current model: {models.describe()}")
    print("Type 'help' for commands.\n")

    history = []

    while True:
        question = input("You: ").strip()
        lowered = question.lower()

        if lowered in EXIT_WORDS:
            print("Goodbye!")
            break
        if lowered in {"help", "/help"}:
            show_help()
            continue
        if lowered in LIST_WORDS:
            show_models()
            continue
        if lowered.split(" ", 1)[0] in MODEL_WORDS:
            name = question.split(" ", 1)[1].strip() if " " in question else ""
            try:
                models.set_current(name)
                print(f"Now using: {models.describe()}\n")
            except ValueError as exc:
                print(f"Error: {exc}\n")
            continue
        if lowered in CLEAR_WORDS:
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
