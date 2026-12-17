from dataclasses import dataclass


@dataclass(frozen=True)
class GetProductionRunQuery:
    run_id: str
