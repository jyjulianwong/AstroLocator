from enum import StrEnum


class Body(StrEnum):
    """The ten bodies astrocartography conventionally uses."""

    SUN = "sun"
    MOON = "moon"
    MERCURY = "mercury"
    VENUS = "venus"
    MARS = "mars"
    JUPITER = "jupiter"
    SATURN = "saturn"
    URANUS = "uranus"
    NEPTUNE = "neptune"
    PLUTO = "pluto"


class Angle(StrEnum):
    AC = "AC"  # Ascendant: body rising
    DC = "DC"  # Descendant: body setting
    MC = "MC"  # Midheaven: upper culmination
    IC = "IC"  # Imum Coeli: lower culmination
