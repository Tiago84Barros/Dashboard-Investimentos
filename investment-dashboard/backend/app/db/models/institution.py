from sqlalchemy import Column, Integer, String
from app.db.base import Base


class Institution(Base):
    __tablename__ = "institutions"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    code = Column(String, unique=True, nullable=False)
    country = Column(String, nullable=False)
    base_currency = Column(String, nullable=False)