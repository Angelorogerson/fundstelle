"""T-I-15: the domain uses the standard library only. Other layers: .importlinter."""

import ast
import sys
from pathlib import Path

DOMAIN = Path(__file__).parents[2] / "src" / "fundstelle" / "domain"


def imported_modules(path: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            modules |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.add(node.module)
    return modules


def test_domain_imports_standard_library_only() -> None:
    files = sorted(DOMAIN.rglob("*.py"))
    assert files
    foreign = {
        (file.name, module)
        for file in files
        for module in imported_modules(file)
        if module.split(".")[0] not in sys.stdlib_module_names
        and module != "fundstelle.domain"
        and not module.startswith("fundstelle.domain.")
    }
    assert foreign == set()
