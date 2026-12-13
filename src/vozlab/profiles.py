from dataclasses import dataclass, field


@dataclass(frozen=True)
class ModelProfile:
    name: str
    directory: str
    username: str = "root"
    password: str = field(default="", repr=False)
    legacy_ssh: bool = False


PROFILES = {
    "gadnic-ac701": ModelProfile("Robot Serie AC701 (LiDAR + Base)", "/usr/local/voice", password="123"),
    "gadnic-z1300": ModelProfile("Robot Serie Z1300 (Smart Nav)", "/usr/default", password="Bv2018", legacy_ssh=True),
}
