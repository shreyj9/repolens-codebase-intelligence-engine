from fastapi import FastAPI

from app.services.users import create_user

app = FastAPI()


@app.post("/users")
def add_user(name: str) -> dict:
    return create_user(name)


@app.get("/users/{user_id}")
def get_user(user_id: int) -> dict:
    return {"id": user_id, "name": "Ada"}
