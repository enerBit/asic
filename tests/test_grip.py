import pathlib

import pandas as pd
import pytest
from pytest import fixture

from asic.files.definitions.grip import GRIP
from asic.files.file import pattern_to_template

from .conftest import ALL_FILES, TESTFILES

TEXT_TIPOS = {
    "BDRE",
    "BARG",
    "BAPR",
    "BNAR",
    "BNPA",
    "INGS",
    "CASODES",
    "CASOMIN",
    "BANDES",
}


@fixture
def grip_remote_path():
    grip_path = ALL_FILES["grip"]["path"]
    path = pathlib.PureWindowsPath(grip_path)
    return path


@fixture
def grip_file(grip_remote_path):
    path = grip_remote_path
    file = GRIP.from_remote_path(path)
    return file


@fixture
def local_grip_file(grip_file: GRIP, datafiles: pathlib.Path) -> pathlib.Path:
    relative_path = grip_file.path.relative_to(grip_file.path.anchor)
    local_file = datafiles / relative_path
    assert local_file.is_file()
    return local_file


def test_grip_metadata(grip_file: GRIP):
    assert grip_file.year == 2026
    assert grip_file.month == 11
    assert grip_file.day == 1
    assert grip_file.version == "000"
    assert grip_file.agent is None


@TESTFILES
def test_grip_read(grip_file: GRIP, local_grip_file):
    data = grip_file.read(local_grip_file)
    assert len(data) == 81
    assert list(data.columns[:2]) == ["PLANTA", "TIPO"]


@TESTFILES
def test_grip_validate_raw(grip_file: GRIP, local_grip_file):
    assert grip_file.validate_raw(local_grip_file.read_bytes())


@TESTFILES
def test_grip_preprocess(grip_file: GRIP, local_grip_file):
    long_data = grip_file.preprocess(local_grip_file)
    # 1944 celdas (81 filas x 24 horas): 1479 con dato, 465 vacías o con
    # solo espacios (23 de ellas son BANDES con " "), que se descartan.
    assert len(long_data) == 1479
    assert list(long_data.columns) == [
        "FECHA_HORA",
        "PLANTA",
        "TIPO",
        "VALOR",
    ]
    assert not long_data.duplicated(["FECHA_HORA", "PLANTA", "TIPO"]).any()


@TESTFILES
def test_grip_preprocess_hours(grip_file: GRIP, local_grip_file):
    long_data = grip_file.preprocess(local_grip_file)
    assert long_data["FECHA_HORA"].min() == pd.Timestamp("2026-11-01 00:00")
    assert long_data["FECHA_HORA"].max() == pd.Timestamp("2026-11-01 23:00")

    dcom = long_data[(long_data["PLANTA"] == "2QBW") & (long_data["TIPO"] == "DCOM")]
    assert len(dcom) == 24
    first = dcom.iloc[0]
    last = dcom.iloc[-1]
    assert first["FECHA_HORA"] == pd.Timestamp("2026-11-01 00:00")
    assert float(first["VALOR"]) == 9782.47
    assert last["FECHA_HORA"] == pd.Timestamp("2026-11-01 23:00")
    assert float(last["VALOR"]) == 14465.39


@TESTFILES
def test_grip_preprocess_text_values(grip_file: GRIP, local_grip_file):
    long_data = grip_file.preprocess(local_grip_file)
    # VALOR conserva el dato tal como viene: números y letras juntos, como texto.
    assert long_data["VALOR"].notna().all()
    assert (long_data["VALOR"].str.strip() == long_data["VALOR"]).all()

    as_number = pd.to_numeric(long_data["VALOR"], errors="coerce")
    text_rows = long_data[as_number.isna()]
    numeric_rows = long_data[as_number.notna()]

    assert len(text_rows) == 200
    assert set(text_rows["TIPO"]) == TEXT_TIPOS
    assert not set(numeric_rows["TIPO"]) & TEXT_TIPOS
    assert {"Caso 0", "Caso 2", "Caso 2 B", "IN"} <= set(text_rows["VALOR"])


@pytest.mark.parametrize(
    "remote_path, year, month, day, version",
    [
        ("/RUTA/PUBLICA/DEL/FTP/2026-11/grip1101.tx1", 2026, 11, 1, "000"),
        ("/RUTA/PUBLICA/DEL/FTP/2026-11/GRIP1130.TX2", 2026, 11, 30, "001"),
        ("/RUTA/PUBLICA/DEL/FTP/2025-01/grip0115.TxR", 2025, 1, 15, "002"),
        ("/RUTA/PUBLICA/DEL/FTP/2024-12/grip1231.TxF", 2024, 12, 31, "003"),
        ("/RUTA/PUBLICA/DEL/FTP/2026-02/grip0228.txa", 2026, 2, 28, "-001"),
        ("/RUTA/PUBLICA/DEL/FTP/2026-03/grip0301.tx3", 2026, 3, 1, "004"),
        ("/RUTA/PUBLICA/DEL/FTP/2026-03/grip0301.tx12", 2026, 3, 1, "013"),
    ],
)
def test_grip_any_month_and_version(remote_path, year, month, day, version):
    """Se reconoce cualquier mes y versión (TX1, TX2, TXR, TXF, TXA, TXn)."""
    file = GRIP.from_remote_path(pathlib.PureWindowsPath(remote_path))
    assert (file.year, file.month, file.day, file.version) == (year, month, day, version)
    assert file.agent is None


def test_grip_location_template():
    """asic arma la carpeta del FTP a partir de la configuración."""
    template = pattern_to_template(GRIP.location_pattern)
    folder = template.format(location_year=2026, location_month=11)
    assert folder == "/RUTA/PUBLICA/DEL/FTP/2026-11/"
