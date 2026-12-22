"""The stress test file: what holds the part, what pushes on it, and what counts as a pass."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

Vec = tuple[float, float, float]


class Region(BaseModel):
    """A face of the part, or a round patch of it. Millimetres."""

    model_config = ConfigDict(extra="forbid")
    name: str
    at: Vec = Field(description="A point on the face, e.g. one listed by build_model")
    radius: float | None = Field(None, gt=0, description="Use only the area within this radius, e.g. a screw head's")
    center: Vec | None = Field(None, description="Centre for radius (default: at). For a screw, the hole centre")


class Support(Region):
    hold: Annotated[str, Field(pattern="^x?y?z?$", min_length=1)] = Field(
        "xyz", description="Directions held still"
    )


class Load(Region):
    force: Vec = Field(description="Total force in newtons, spread evenly over the area")


class Material(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    youngs_modulus: float = Field(gt=0, description="MPa")
    poisson: float = Field(gt=-1, lt=0.5)
    strength: float = Field(gt=0, description="Yield strength, MPa")


class StressTest(BaseModel):
    """Decide safety_factor and max_deflection before solving, and do not loosen them afterwards."""

    model_config = ConfigDict(extra="forbid")
    part: str = Field(description="Label of the part to test")
    fixed: list[Support] = Field(min_length=1)
    loads: list[Load] = Field(min_length=1)
    safety_factor: float = Field(gt=0, description="Lowest acceptable strength / peak stress")
    max_deflection: float = Field(gt=0, description="Largest acceptable movement, mm")
    material: str | Material | None = Field(
        None, description="A bd_materials name, or explicit values. Default: the part's own material"
    )
    mesh_size: float | None = Field(None, gt=0, description="mm; default is chosen from the wall thickness")
    notes: str = ""
