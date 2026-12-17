import ast
from pathlib import Path

EXCLUDED_DIRS = {
    ".venv",
    ".git",
    "__pycache__",
    "build",
    "dist",
    ".pytest_cache",
    ".ruff_cache",
}


class DefinitionCounter(ast.NodeVisitor):
    """Walks an AST and tallies classes, functions, and methods."""

    def __init__(self):
        self.classes = 0
        self.functions = 0
        self.methods = 0
        self._parents = []

    def visit_ClassDef(self, node):
        self.classes += 1
        self._parents.append(node)
        self.generic_visit(node)
        self._parents.pop()

    def _visit_function(self, node):
        if self._parents and isinstance(self._parents[-1], ast.ClassDef):
            self.methods += 1
        else:
            self.functions += 1
        self._parents.append(node)
        self.generic_visit(node)
        self._parents.pop()

    visit_FunctionDef = _visit_function
    visit_AsyncFunctionDef = _visit_function


def fibonacci(n):
    """a playful Fibonacci Easter egg added to the test, because I love Fibonacci, and to make testing seem more fun.

    Args:
        n (int): the last fibonacci number of which to generate
    returns:
        str() of all the Fibonacci numbers up to n
    """
    if n < 0:
        raise ValueError("n must be greater than or equal to 0")

    fib_list = [0, 1]
    while len(fib_list) < n:
        fib_list.append(fib_list[-1] + fib_list[-2])

    return " ".join(str(x) for x in fib_list[:n])


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    project_root = Path(__file__).parent.parent

    total_lines = 0
    total_files = 0
    unparsable = 0
    counter = DefinitionCounter()

    for file in project_root.rglob("*.py"):
        relative_parts = file.relative_to(project_root).parts
        if EXCLUDED_DIRS.intersection(relative_parts):
            continue

        try:
            source = file.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        total_files += 1
        total_lines += len(source.splitlines())

        try:
            tree = ast.parse(source, filename=str(file))
        except SyntaxError:
            unparsable += 1
            continue

        counter.visit(tree)

    terminalreporter.write_sep("=", "PROJECT STATISTICS")
    terminalreporter.write_line(f"Python files: {total_files}")
    terminalreporter.write_line(f"Total lines: {total_lines}")
    terminalreporter.write_line(f"Classes: {counter.classes}")
    terminalreporter.write_line(f"Functions: {counter.functions}")
    terminalreporter.write_line(f"Methods: {counter.methods}")
    if unparsable:
        terminalreporter.write_line(f"Files with syntax errors (skipped): {unparsable}")
    terminalreporter.write_line(fibonacci(30))
