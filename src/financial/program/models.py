"""Constrained program model. Programs are data, never executed as code."""

from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

COMPUTE_OPERATIONS = {"ratio", "diff", "pct_change", "sum", "avg", "max", "min", "argmax", "argmin"}
ALLOWED_OPERATIONS = COMPUTE_OPERATIONS | {"lookup"}
BINARY_OPERATIONS = {"ratio", "diff", "pct_change"}
SELECTION_OPERATIONS = {"argmax", "argmin"}
# Aggregates that can run over one company's values at several years (P4.2).
SERIES_OPERATIONS = {"sum", "avg", "max", "min", "argmax", "argmin"}


class ProgramStep(BaseModel):
    """One allowlisted operation: a fact lookup or a computation on earlier steps."""

    model_config = ConfigDict(frozen=True)

    step_id: str = Field(..., description="Format '#0', '#1', ...")
    op: str = Field(..., description="Operation from the allowlist")
    item: Optional[str] = Field(default=None, description="Registry metric name for a lookup")
    ticker: Optional[str] = None
    year: Optional[int] = Field(default=None, description="Fiscal year of the fact to read")
    report_year: Optional[int] = Field(
        default=None, description="Read only this report, for a period named in the question"
    )
    statement_scope: str = "consolidated"
    operands: List[str] = Field(default_factory=list, description="Earlier step IDs")
    labels: List[str] = Field(default_factory=list, description="Answer label per operand")

    @field_validator("op")
    @classmethod
    def op_is_allowlisted(cls, value: str) -> str:
        if value not in ALLOWED_OPERATIONS:
            raise ValueError(f"Operation not allowed: {value}")
        return value


class Program(BaseModel):
    """Ordered steps whose final step gives the answer."""

    model_config = ConfigDict(frozen=True)

    steps: List[ProgramStep]
    final_step_id: str
    name: str = Field(..., description="Vietnamese description shown to the user")
    unit: str = Field(..., description="'VND' or 'ratio'")
    assumptions: List[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def steps_form_a_valid_order(self) -> "Program":
        seen = set()
        for step in self.steps:
            missing = [operand for operand in step.operands if operand not in seen]
            if missing:
                raise ValueError(f"Step {step.step_id} uses later or unknown steps: {missing}")
            seen.add(step.step_id)
        if self.final_step_id not in seen:
            raise ValueError(f"Final step not found: {self.final_step_id}")
        return self

    def step(self, step_id: str) -> ProgramStep:
        return next(step for step in self.steps if step.step_id == step_id)


def operand_lookups(program: Program, step_id: str) -> List[ProgramStep]:
    """The lookup steps a step reads, directly or through earlier computations."""
    step = program.step(step_id)
    if step.op == "lookup":
        return [step]
    return [lookup for operand in step.operands for lookup in operand_lookups(program, operand)]


def _operand_shape(program: Program, step_id: str) -> tuple:
    """The items and operations under an operand, without its company or years."""
    step = program.step(step_id)
    if step.op == "lookup":
        return (step.item,)
    return (step.op, *(_operand_shape(program, operand) for operand in step.operands))


def series_operands(program: Program) -> Optional[List[List[ProgramStep]]]:
    """Lookups per operand when the final step aggregates one company at several periods (P4.2).

    The operands read the same item, or more than one fiscal year between them. A composite
    item of one year (different lines added) or a comparison of companies is not a series:
    None. A malformed series is still returned, for example "cuối năm 2021" and "đầu năm 2022",
    which read the same balance, so the executor and the verifier refuse it (series_problem)
    instead of skipping their series guards (P4.2 review).
    """
    final = program.step(program.final_step_id)
    if final.op not in SERIES_OPERATIONS or len(final.operands) < 2:
        return None
    groups = [operand_lookups(program, operand) for operand in final.operands]
    if len({lookup.ticker for group in groups for lookup in group}) != 1:
        return None
    same_item = len({_operand_shape(program, operand) for operand in final.operands}) == 1
    several_years = len({lookup.year for group in groups for lookup in group}) > 1
    return groups if same_item or several_years else None


def series_problem(program: Program, groups: List[List[ProgramStep]]) -> Optional[str]:
    """Why a series cannot be computed, or None when each operand reads the item at its own year.

    "items": the operands read different items; "years": an operand reads several fiscal
    years; "repeated": two operands read the same fiscal year, so one balance would count
    twice (an opening balance is the prior year's closing balance).
    """
    final = program.step(program.final_step_id)
    if len({_operand_shape(program, operand) for operand in final.operands}) != 1:
        return "items"
    years = [{lookup.year for lookup in group} for group in groups]
    if any(len(group_years) != 1 for group_years in years):
        return "years"
    if len({next(iter(group_years)) for group_years in years}) != len(groups):
        return "repeated"
    return None


class PlanPeriod(BaseModel):
    """A period as the question names it: a fiscal year, at its end or (balance sheet) its start."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    year: int
    point: Literal["end", "start"]


class LLMPlan(BaseModel):
    """What the layer-3 LLM may choose: one operation, catalog items, companies and periods.

    It holds no number other than years, and no free text: the program's name, unit,
    labels and assumptions are derived from it by deterministic code.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    operation: str
    items: List[str]
    companies: List[str]
    periods: List[PlanPeriod]


class LLMRefusal(BaseModel):
    """The LLM's refusal. Its reason is model text: kept in the trace, never shown as an answer."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    reason: str
