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


def series_operands(program: Program) -> Optional[List[List[ProgramStep]]]:
    """Lookups per operand when the final step aggregates one company over several years.

    Each operand must read one fiscal year and the years must differ (P4.2). A composite
    item of one year (two lines added) or a comparison of companies is not a series: None.
    """
    final = program.step(program.final_step_id)
    if final.op not in SERIES_OPERATIONS or len(final.operands) < 2:
        return None
    groups = [operand_lookups(program, operand) for operand in final.operands]
    if len({lookup.ticker for group in groups for lookup in group}) != 1:
        return None
    years = [{lookup.year for lookup in group} for group in groups]
    if any(len(group_years) != 1 for group_years in years):
        return None
    if len({next(iter(group_years)) for group_years in years}) != len(groups):
        return None
    return groups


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
