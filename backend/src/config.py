# 读取配置文件，获取数据库连接地址、跨域请求地址、管理员密码等信息
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    cors_origins: list[str] = ["http://localhost:5173"]
    manager_password: SecretStr | None = None
