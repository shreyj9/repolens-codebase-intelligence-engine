from app.services.users import create_user


def test_create_user() -> None:
    assert create_user(" Ada ")["name"] == "Ada"
