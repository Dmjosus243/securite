from backend.api.auth import password_hash
from backend.config import Settings
from backend.db.repository import Repository


def seed_demo_users(settings: Settings, repository: Repository) -> None:
    users = {
        "viewer": settings.demo_viewer_password,
        "analyst": settings.demo_analyst_password,
        "admin": settings.demo_admin_password,
    }
    missing = [f"DEMO_{name.upper()}_PASSWORD" for name, password in users.items() if not password]
    if missing:
        raise ValueError("Variables manquantes : " + ", ".join(missing))
    with repository.connection:
        for role, password in users.items():
            repository.save_user(role, role, password_hash(password))


def main() -> None:
    settings = Settings()
    repository = Repository(settings.db_path)
    try:
        seed_demo_users(settings, repository)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    finally:
        repository.close()


if __name__ == "__main__":
    main()
