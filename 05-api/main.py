import logging
import math
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from routers import forecast, gameweek, players, optimize
from fastapi.middleware.cors import CORSMiddleware
from config import ALLOWED_ORIGINS

logger = logging.getLogger(__name__)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


# registered for this class only, so it runs inside the CORS middleware and the headers are kept
@app.exception_handler(SQLAlchemyError)
def database_error(request: Request, exc: SQLAlchemyError):
    logger.error("Database error on %s", request.url.path, exc_info=exc)
    return JSONResponse(status_code=503, content={"detail": "The database is unavailable."})


# FastAPI echoes the rejected value in a 422 body, and NaN or Infinity is not valid JSON
@app.exception_handler(RequestValidationError)
def validation_error(request: Request, exc: RequestValidationError):
    errors = jsonable_encoder(exc.errors(), custom_encoder={float: lambda v: v if math.isfinite(v) else str(v)})
    return JSONResponse(status_code=422, content={"detail": errors})


app.include_router(gameweek.router)

app.include_router(players.router)

app.include_router(forecast.router)

app.include_router(optimize.router)

@app.get("/")
def read_root():
    return {"message": "Hello, FastAPI"}

@app.get("/healthz")
def get_healtz():
    return {"status": "ok"}

#currently using cli no need. 
#if __name__ == "__main__":
    #uvicorn.run(app, host="HOST", port=PORT, reload=True)