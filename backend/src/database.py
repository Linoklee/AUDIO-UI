# 创建数据库连接引擎和会话工厂， 让代码能够连接postgresql
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


def make_engine(url: str):
    return create_engine(url)


def make_session_factory(engine):
    # 提交保存后，接口仍然可以读取对象里的字段。
    return sessionmaker(bind=engine, expire_on_commit=False)
