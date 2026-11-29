"""Positive syntax policy for the three frozen demo tasks, not arbitrary Python."""

import ast
import difflib

from agentforge.model import ModelError


def validate_source(source: str, baseline: str) -> None:
    def deny() -> None:
        raise ModelError("model_patch_denied")

    changes = [
        line
        for line in difflib.ndiff(baseline.splitlines(), source.splitlines())
        if line.startswith(("+ ", "- "))
    ]
    if len(changes) > 300 or len(source.encode()) > 65536:
        deny()
    try:
        tree, original = ast.parse(source), ast.parse(baseline)
    except SyntaxError:
        raise ModelError("model_patch_denied") from None
    if len(tree.body) != len(original.body):
        deny()
    for current, old in zip(tree.body, original.body, strict=True):
        if isinstance(old, ast.ImportFrom):
            if (
                not isinstance(current, ast.ImportFrom)
                or current.module != "fastapi"
                or current.level
                or any(a.asname or a.name not in {"FastAPI", "Query"} for a in current.names)
            ):
                deny()
            continue
        if not isinstance(old, ast.FunctionDef):
            if ast.dump(current) != ast.dump(old):
                deny()
            continue
        if not isinstance(current, ast.FunctionDef):
            deny()
            return
        # No decorators, annotations, argument names, or endpoint registration changes.
        signature = ast.FunctionDef(
            name=current.name,
            args=current.args,
            body=old.body,
            decorator_list=current.decorator_list,
            returns=current.returns,
            type_comment=current.type_comment,
            type_params=current.type_params,
        )
        if current.name == "items":
            defaults = signature.args.defaults
            if len(defaults) != 1:
                deny()
            if isinstance(defaults[0], ast.Call):
                call = defaults[0]
                if (
                    not isinstance(call.func, ast.Name)
                    or call.func.id != "Query"
                    or len(call.args) != 1
                    or ast.dump(call.args[0]) != ast.dump(ast.Constant(10))
                    or len(call.keywords) != 2
                    or {k.arg: ast.dump(k.value) for k in call.keywords}
                    != {"ge": ast.dump(ast.Constant(1)), "le": ast.dump(ast.Constant(100))}
                ):
                    deny()
                signature.args.defaults = old.args.defaults
        if ast.dump(signature) != ast.dump(old):
            deny()
        # Pure return expressions only. No reflection, imports, file IO or framework mutation.
        parameters = {a.arg for a in current.args.args}
        if not 1 <= len(current.body) <= 4 or not isinstance(current.body[-1], ast.Return):
            deny()
        for statement in current.body[:-1]:
            if (
                not isinstance(statement, ast.Assign)
                or len(statement.targets) != 1
                or not isinstance(statement.targets[0], ast.Name)
                or statement.targets[0].id not in parameters
            ):
                deny()
        allowed = (
            ast.Module,
            ast.Return,
            ast.Assign,
            ast.Store,
            ast.Dict,
            ast.List,
            ast.Tuple,
            ast.Constant,
            ast.Name,
            ast.Load,
            ast.BinOp,
            ast.Add,
            ast.Sub,
            ast.Mult,
            ast.Div,
            ast.FloorDiv,
            ast.Mod,
            ast.Pow,
            ast.UnaryOp,
            ast.USub,
            ast.JoinedStr,
            ast.FormattedValue,
            ast.Call,
            ast.Attribute,
        )
        parameters = {a.arg for a in current.args.args}
        for node in ast.walk(ast.Module(body=current.body, type_ignores=[])):
            if not isinstance(node, allowed):
                deny()
            if isinstance(node, ast.Name) and node.id not in parameters | {"list", "range"}:
                deny()
            if isinstance(node, ast.Attribute) and not (
                node.attr == "strip"
                and isinstance(node.value, ast.Name)
                and node.value.id == "name"
            ):
                deny()
            if isinstance(node, ast.Call) and (
                node.keywords
                or not (
                    (isinstance(node.func, ast.Name) and node.func.id in {"list", "range"})
                    or (isinstance(node.func, ast.Attribute) and not node.args)
                )
            ):
                deny()
