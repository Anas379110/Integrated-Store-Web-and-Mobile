"""Create the tables. The catalog starts empty: staff add products through POST /api/products."""
from app.main import Base, engine

Base.metadata.create_all(engine)
