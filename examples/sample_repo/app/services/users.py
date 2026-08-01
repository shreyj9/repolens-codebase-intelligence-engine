from app.storage.users import save_user


def create_user(name: str) -> dict:
    normalized = name.strip()
    return save_user(normalized)
