import ast
import json
import operator
from datetime import datetime
from pathlib import Path

ALLOWED_DIRECTORY = Path(__file__).resolve().parent
MAX_FILE_CHARS = 10000

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "calculator",
            "description": "Evaluate a basic arithmetic expression like '12 * (3 + 4)'.",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "The arithmetic expression to evaluate.",
                    }
                },
                "required": ["expression"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
            "description": "Get the current date and time.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a UTF-8 text file inside the allowed directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative file path, for example 'notes.txt'.",
                    }
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List the files and folders in the project directory.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]

BINARY_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

UNARY_OPERATORS = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def evaluate_expression(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in BINARY_OPERATORS:
        left = evaluate_expression(node.left)
        right = evaluate_expression(node.right)
        return BINARY_OPERATORS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in UNARY_OPERATORS:
        return UNARY_OPERATORS[type(node.op)](evaluate_expression(node.operand))
    raise ValueError("Only basic arithmetic is supported")


def calculator(expression):
    try:
        tree = ast.parse(expression, mode="eval")
        result = evaluate_expression(tree.body)
        return f"{expression} = {result}"
    except Exception as exc:
        return f"Error: {exc}"


def get_current_time():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def read_file(path):
    try:
        target = (ALLOWED_DIRECTORY / path).resolve()
        if not target.is_relative_to(ALLOWED_DIRECTORY):
            return "Error: Access outside the allowed directory is blocked."
        text = target.read_text(encoding="utf-8")
        if len(text) > MAX_FILE_CHARS:
            return text[:MAX_FILE_CHARS] + "\n[truncated: file is too large]"
        return text
    except Exception as exc:
        return f"Error: {exc}"


def list_files():
    try:
        entries = sorted(
            entry.name + ("/" if entry.is_dir() else "")
            for entry in ALLOWED_DIRECTORY.iterdir()
            if not entry.name.startswith(".") and entry.name != "__pycache__"
        )
        return "\n".join(entries) if entries else "(empty directory)"
    except Exception as exc:
        return f"Error: {exc}"


FUNCTIONS = {
    "calculator": calculator,
    "get_current_time": get_current_time,
    "read_file": read_file,
    "list_files": list_files,
}


def run_tool(name, arguments):
    if name not in FUNCTIONS:
        return f"Error: unknown tool '{name}'"
    try:
        arguments = json.loads(arguments) if arguments else {}
        if not isinstance(arguments, dict):
            return "Error: tool arguments must be a JSON object"
        return str(FUNCTIONS[name](**arguments))
    except Exception as exc:
        return f"Error: {exc}"
