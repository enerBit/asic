import logging
import pathlib
from io import BytesIO

import pandas as pd
import pytest
from pytest import fixture

from asic.files.definitions.cliq import CLIQ, KNOWN_CONCEPTS
from asic.files.file import pattern_to_template

from .conftest import ALL_FILES, TESTFILES

N_AGENTES = 106

MERITO = "COMPRAS BOLSA CON SALDO NETO TIE M\u00c9RITO ($)"

CONCEPTOS = [
    "VENTAS BOLSA kwh",
    "VENTAS DESVIACION kwh",
    "VENTAS BOLSA $",
    "VENTAS DESVIACION $",
    "COMPRAS BOLSA kwh",
    "COMPRAS BOLSA $",
    MERITO,
]

HEADER_SIN_KWH = [
    "AGENTE",
    "TIPO AGENTE",
    "VENTAS BOLSA ",
    "VENTAS DESVIACION ",
    "VENTAS BOLSA $",
    "VENTAS DESVIACION $",
    "COMPRAS BOLSA ",
    "COMPRAS BOLSA $",
    MERITO,
]

FILAS_SIN_KWH = [
    ["ADCC", "C", "115225.6", "0", "83462622.86", "0", "0", "0", "0"],
    ["AESC", "C", ".24", "0", "180.41", "0", "0", "0", "0"],
    ["ATEC", "C", "4251.42", "9993.05", "2927243.2", "5161934.67", "1479426.94", "1187864879.49", "0"],
]


def _cliq_bytes(header: list[str], rows: list[list[str]]) -> bytes:
    lines = [";".join(header), *(";".join(r) for r in rows)]
    return ("\r\n".join(lines) + "\r\n").encode("cp1252")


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
    assert data[("CASC", MERITO)] == pytest.approx(0)


def test_cliq_known_concepts_cover_both_formats():
    stripped = {c.strip() for c in HEADER_SIN_KWH[2:]}
    assert set(CONCEPTOS) <= set(KNOWN_CONCEPTS)
    assert stripped <= set(KNOWN_CONCEPTS)


def test_cliq_validate_raw_format_sin_kwh(cliq_file: CLIQ, caplog):
    with caplog.at_level(logging.WARNING, logger="asic.files.file"):
        assert cliq_file.validate_raw(_cliq_bytes(HEADER_SIN_KWH, FILAS_SIN_KWH))
    assert caplog.text == ""


def test_cliq_preprocess_format_sin_kwh(cliq_file: CLIQ):
    data = cliq_file.preprocess(BytesIO(_cliq_bytes(HEADER_SIN_KWH, FILAS_SIN_KWH)))
    assert list(data.columns) == ["FECHA", "AGENTE", "TIPO AGENTE", "CONCEPTO", "VALOR"]
    assert len(data) == len(FILAS_SIN_KWH) * 7
    assert set(data["CONCEPTO"]) == {c.strip() for c in HEADER_SIN_KWH[2:]}
    valores = data.set_index(["AGENTE", "CONCEPTO"])["VALOR"]
    assert valores[("ADCC", "VENTAS BOLSA")] == pytest.approx(115225.6)
    assert valores[("AESC", "VENTAS BOLSA")] == pytest.approx(0.24)
    assert valores[("ATEC", "COMPRAS BOLSA $")] == pytest.approx(1187864879.49)


def test_cliq_validate_raw_new_concept_logs_warning(cliq_file: CLIQ, caplog):
    header = ["AGENTE", "TIPO AGENTE", "VENTAS BOLSA $", "CONCEPTO NUEVO XM ($)"]
    with caplog.at_level(logging.WARNING, logger="asic.files.file"):
        assert cliq_file.validate_raw(_cliq_bytes(header, [["XXXC", "C", "1", "2"]]))
    assert "CONCEPTO NUEVO XM ($)" in caplog.text
    assert "VENTAS BOLSA $" not in caplog.text


def test_cliq_validate_raw_removed_concept(cliq_file: CLIQ, caplog):
    header = ["AGENTE", "TIPO AGENTE", "VENTAS BOLSA $"]
    with caplog.at_level(logging.WARNING, logger="asic.files.file"):
        assert cliq_file.validate_raw(_cliq_bytes(header, [["XXXC", "C", "1"]]))
    assert caplog.text == ""


@pytest.mark.parametrize("missing", ["AGENTE", "TIPO AGENTE"])
def test_cliq_validate_raw_missing_id_column(cliq_file: CLIQ, caplog, missing):
    header = [c for c in ["AGENTE", "TIPO AGENTE", "VENTAS BOLSA $"] if c != missing]
    with caplog.at_level(logging.ERROR, logger="asic.files.file"):
        assert not cliq_file.validate_raw(_cliq_bytes(header, [["XXXC", "1"]]))
    assert missing in caplog.text


def test_cliq_preprocess_new_concept(cliq_file: CLIQ):
    header = ["AGENTE", "TIPO AGENTE", "VENTAS BOLSA $", " CONCEPTO NUEVO XM ($)"]
    data = cliq_file.preprocess(BytesIO(_cliq_bytes(header, [["XXXC", "C", "1", "2.5"]])))
    assert set(data["CONCEPTO"]) == {"VENTAS BOLSA $", "CONCEPTO NUEVO XM ($)"}
    assert pd.api.types.is_float_dtype(data["VALOR"])
    assert data.loc[data["CONCEPTO"] == "CONCEPTO NUEVO XM ($)", "VALOR"].item() == 2.5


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
