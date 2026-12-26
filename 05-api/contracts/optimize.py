#Declaring a pydantic api contract
#optimize route
from pydantic import BaseModel, Field, field_validator, model_validator
from decimal import Decimal

class SquadRequest(BaseModel):
    opta_code: int = Field(gt=0)
    locked: bool

class ChipsRequest(BaseModel):
    wildcard: bool
    free_hit: bool
    bench_boost: bool
    triple_captain: bool

    @model_validator(mode="after")
    def one_chip_at_most(self):
        if sum([self.wildcard, self.free_hit, self.bench_boost, self.triple_captain]) > 1:
            raise ValueError("Play at most one chip.")
        return self

class OptimizeRequest(BaseModel):
    existing_squad: list[SquadRequest] | None
    chips: ChipsRequest
    bank: float = Field(ge=0, le=100, allow_inf_nan=False)
    free_transfers: int = Field(ge=0, le=5)  # 5 is the most FPL lets you store
    horizon: int = Field(ge=1, le=3)
    excluded_players: list[int] = []  # opta codes the solver must not pick
    # for a new squad only; None is the most the rules allow, which the optimiser also enforces
    budget: float | None = Field(default=None, gt=0, allow_inf_nan=False)

    @field_validator("existing_squad")
    @classmethod
    def full_squad_or_none(cls, squad):
        if not squad:
            return None
        if len(squad) != 15 or len({p.opta_code for p in squad}) != 15:
            raise ValueError("Send 15 different players, or none to build a new squad.")
        return squad

    @model_validator(mode="after")
    def budget_only_for_a_new_squad(self):
        if self.budget is not None and self.existing_squad:
            raise ValueError("Send a budget only for a new squad. The budget of your own is its value plus the bank.")
        return self

class PointsResponse(BaseModel):
    gw: int
    pts: Decimal

class SquadResponse(BaseModel):
    club: str
    name: str
    price: Decimal
    position: str
    opta_code: int
    is_captain: bool
    is_starter: bool
    expected_pts: list[PointsResponse]

class TransferResponse(BaseModel):
    club: str
    name: str
    price: Decimal
    position: str
    opta_code: int    

# Wrappers mirror the nested shape returned by package_squad() and package_transfers() - REQUIRED
class SquadWrapper(BaseModel):
    squad: list[SquadResponse]

class TransfersWrapper(BaseModel):
    transfers: list[TransferResponse]

class OptimizeResponse(BaseModel):
    status: str
    horizon: int
    solve_time_ms: int
    error_message: str | None
    squad: SquadWrapper
    transfers_in: TransfersWrapper | None
    transfers_out: TransfersWrapper | None