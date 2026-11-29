from fastapi import FastAPI

app = FastAPI()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/greet")
def greet(name: str = "World") -> dict[str, str]:
    return {"message": f"Hello, {name}!"}


@app.get("/square")
def square(value: int) -> dict[str, int]:
    return {"result": value + value}


@app.get("/items")
def items(limit: int = 10) -> dict[str, list[int]]:
    return {"items": list(range(limit))}
