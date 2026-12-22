#POST /optimize — runs the FPL squad optimizer and returns the selected squad, transfers, and solve metadata
# Version: 1.1.0
import logging
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "04-optimizer"))

from main_runner import run_optimizer  # type: ignore
from errors import OptimizerInputError, PredictionsUnavailableError  # type: ignore
from fastapi import APIRouter, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from contracts.optimize import OptimizeRequest, OptimizeResponse

router = APIRouter()
logger = logging.getLogger(__name__)

SOLVER_FAILED = "The optimiser failed. Check the API log."


# a plain def: FastAPI runs it in its thread pool, so the solve does not block the event loop
@router.post("/optimize", response_model=OptimizeResponse)
def optimize(body: OptimizeRequest):
    try:
        response = run_optimizer(body.model_dump())
        if response["status"] == "optimal":
            return OptimizeResponse(**response)
    except OptimizerInputError as e:
        raise HTTPException(status_code=422, detail=str(e) or "The request cannot be solved.")
    except PredictionsUnavailableError as e:
        raise HTTPException(status_code=503, detail=str(e) or "Predictions are unavailable.")
    except SQLAlchemyError:
        raise  # main.py answers 503
    except Exception:
        logger.exception("The optimiser raised an unexpected error")
        raise HTTPException(status_code=500, detail=SOLVER_FAILED)

    if response["status"] == "infeasible":
        raise HTTPException(status_code=422, detail=response.get("error_message") or "No legal squad fits this request.")

    logger.error("The optimiser returned status %s: %s", response["status"], response.get("error_message"))
    raise HTTPException(status_code=500, detail=SOLVER_FAILED)
