import pathlib

import pandas as pd
import pytest
from pytest import fixture

from asic.files.definitions.cliq import CLIQ, CONCEPTOS
from asic.files.file import pattern_to_template

from .conftest import ALL_FILES, TESTFILES

N_AGENTES = 106


@fixture
def cliq_remote_path():
    return pathlib.PureWindowsPath(ALL_FILES["cliq"]["path"])


@fixture
def cliq_file(cliq_remote_path):
    return CLIQ.from_remote_path(cliq_remote_path)


@fixture
def local_cliq_file(cliq_file: CLIQ, datafiles: pathlib.Path) -> pathlib.Path:
    relative_path = cliq_file.path.relative_to(cliq_file.path.anchor)
    local_file = datafiles / relative_path
    assert local_file.is_file()
    return local_file


def test_cliq_metadata(cliq_file: CLIQ):
    assert cliq_file.year == 2023
    assert cliq_file.month == 10
    assert cliq_file.day == 1
    assert cliq_file.version == "001"
    assert cliq_file.agent is None


@TESTFILES
def test_cliq_read(cliq_file: CLIQ, local_cliq_file):
    data = cliq_file.read(local_cliq_file)
    assert len(data) == N_AGENTES
    assert list(data.columns) == ["AGENTE", "TIPO AGENTE", *CONCEPTOS]


@TESTFILES
def test_cliq_validate_raw(cliq_file: CLIQ, local_cliq_file):
    assert cliq_file.validate_raw(local_cliq_file.read_bytes())


@TESTFILES
def test_cliq_preprocess(cliq_file: CLIQ, local_cliq_file):
    data = cliq_file.preprocess(local_cliq_file)
    assert list(data.columns) == ["FECHA", "AGENTE", "TIPO AGENTE", "CONCEPTO", "VALOR"]
    assert len(data) == N_AGENTES * len(CONCEPTOS)
    assert set(data["CONCEPTO"]) == set(CONCEPTOS)
    assert data["AGENTE"].nunique() == N_AGENTES
    assert not data.duplicated(["AGENTE", "CONCEPTO"]).any()
    assert (data["TIPO AGENTE"] == "C").all()
    assert (data["FECHA"] == pd.Timestamp("2023-10-01")).all()
    assert pd.api.types.is_float_dtype(data["VALOR"])


@TESTFILES
def test_cliq_preprocess_values(cliq_file: CLIQ, local_cliq_file):
    data = cliq_file.preprocess(local_cliq_file).set_index(["AGENTE", "CONCEPTO"])["VALOR"]
    assert data[("ADCC", "VENTAS BOLSA kwh")] == pytest.approx(95762)
    assert data[("ADCC", "VENTAS BOLSA $")] == pytest.approx(101994629.39)
    assert data[("CASC", "VENTAS DESVIACION $")] == pytest.approx(10685791.24)
    assert data[("CASC", "COMPRAS BOLSA $")] == pytest.approx(198777930.42)
    assert data[("CASC", "COMPRAS BOLSA CON SALDO NETO TIE M\u00c9RITO ($)")] == pytest.approx(0)


@pytest.mark.parametrize(
    "remote_path, year, month, day, version",
    [
        ("/RUTA/PUBLICA/DEL/FTP/2026-10/cliq1001.tx2", 2026, 10, 1, "001"),
        ("/RUTA/PUBLICA/DEL/FTP/2026-10/CLIQ1031.TX1", 2026, 10, 31, "000"),
        ("/RUTA/PUBLICA/DEL/FTP/2025-01/cliq0115.TxR", 2025, 1, 15, "002"),
        ("/RUTA/PUBLICA/DEL/FTP/2024-12/cliq1231.TxF", 2024, 12, 31, "003"),
        ("/RUTA/PUBLICA/DEL/FTP/2026-02/cliq0228.txa", 2026, 2, 28, "-001"),
        ("/RUTA/PUBLICA/DEL/FTP/2026-03/cliq0301.tx3", 2026, 3, 1, "004"),
        ("/RUTA/PUBLICA/DEL/FTP/2026-03/cliq0301.tx12", 2026, 3, 1, "013"),
    ],
)
def test_cliq_any_month_and_version(remote_path, year, month, day, version):
    file = CLIQ.from_remote_path(pathlib.PureWindowsPath(remote_path))
    assert (file.year, file.month, file.day, file.version) == (year, month, day, version)
    assert file.agent is None


def test_cliq_location_template():
    template = pattern_to_template(CLIQ.location_pattern)
    assert template.format(location_year=2026, location_month=10) == "/RUTA/PUBLICA/DEL/FTP/2026-10/"
