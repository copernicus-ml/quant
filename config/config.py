import os
import re
from dataclasses import dataclass

import yaml
from dotenv import load_dotenv

load_dotenv()
CONFIG_FILE_PATH = "config.yaml"


@dataclass
class ConfigEnv:
    access_key_id: str
    secret_access_key: str
    bucket_name: str
    bucket_endpoint: str
    runtime_env: str


@dataclass
class ConfigQlib:
    provider_uri: str


@dataclass
class ConfigTracking:
    uri: str
    experiment: str


@dataclass
class ConfigSegments:
    train: tuple[str, str]
    valid: tuple[str, str]
    test: tuple[str, str]

    def __getitem__(self, key: str):
        if key == "train":
            return self.train
        if key == "valid":
            return self.valid
        if key == "test":
            return self.test
        raise KeyError(f"invalid key: {key}")


@dataclass
class ConfigData:
    as_of: str
    instruments: str
    label: str
    label_end_offset: int
    segments: ConfigSegments
    freq: str


@dataclass
class ConfigBacktest:
    top_k: int
    entry_offset: int
    exit_offset: int


@dataclass
class ConfigModel:
    loss: str
    num_boost_round: int
    early_stopping_rounds: int
    learning_rate: float
    num_leaves: int
    max_depth: int
    min_data_in_leaf: int
    bagging_fraction: float
    bagging_freq: int
    feature_fraction: float
    seed: int
    num_threads: int
    verbosity: int


@dataclass
class Configs:
    env: ConfigEnv
    qlib: ConfigQlib
    tracking: ConfigTracking
    data: ConfigData
    backtest: ConfigBacktest
    model: ConfigModel


configs: Configs | None = None


def get_configs() -> Configs:
    global configs
    if configs != None:
        return configs
    with open(CONFIG_FILE_PATH) as config_file:
        content = config_file.read()
    pattern = re.compile(r"\$\{(\w+)\}")
    content = pattern.sub(lambda match: os.getenv(match.group(1), ""), content)
    data = yaml.safe_load(content)
    data_config = data["data"].copy()
    data_config["segments"] = ConfigSegments(**data_config["segments"])
    configs = Configs(
        env=ConfigEnv(**data["env"]),
        qlib=ConfigQlib(**data["qlib"]),
        tracking=ConfigTracking(**data["tracking"]),
        data=ConfigData(**data_config),
        model=ConfigModel(**data["model"]),
        backtest=ConfigBacktest(**data["backtest"]),
    )
    return configs
