import os


class DevelopmentConfig:
	DEBUG = True
	JWT_SECRET = os.environ.get("JWT_SECRET")
	JWT_ACCESS_TOKEN_LIFETIME_SECONDS = int(
		os.environ.get("JWT_ACCESS_TOKEN_LIFETIME_SECONDS", "900")
	)
	SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///dev.db")
	ENV_NAME = "dev"


class TestingConfig:
	TESTING = True
	JWT_SECRET = os.environ.get("JWT_SECRET")
	JWT_ACCESS_TOKEN_LIFETIME_SECONDS = int(
		os.environ.get("JWT_ACCESS_TOKEN_LIFETIME_SECONDS", "900")
	)
	SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
	ENV_NAME = "test"


class ProductionConfig:
	DEBUG = False
	JWT_SECRET = os.environ.get("JWT_SECRET")
	JWT_ACCESS_TOKEN_LIFETIME_SECONDS = (
		int(os.environ["JWT_ACCESS_TOKEN_LIFETIME_SECONDS"])
		if os.environ.get("JWT_ACCESS_TOKEN_LIFETIME_SECONDS") else None
	)
	SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL")
	ENV_NAME = "prod"


config_by_name = {
	"development": DevelopmentConfig,
	"testing": TestingConfig,
	"production": ProductionConfig,
}
